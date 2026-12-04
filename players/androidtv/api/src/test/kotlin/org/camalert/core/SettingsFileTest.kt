// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
package org.camalert.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.nio.file.Files

/** #134: settings export, import and undo give the same answers as camalert_core.settingsfile. */
@Suppress("UNCHECKED_CAST")
class SettingsFileTest {
    private val ref = Exported.core["settings_file"] as Map<String, Any?>
    private fun same(what: String, want: Any?, got: Any?) =
        assertEquals(what, Json.write(want, sortKeys = true), Json.write(got, sortKeys = true))

    @Test
    fun exportIsTheCore() {
        for (c in ref["export"] as List<Map<String, Any?>>) {
            val got = SettingsFile.export(c["values"] as Map<String, Any?>, c["secrets"] as Boolean, c["player"] as String?, 1795000000.0)
            val want = c["out"] as Map<String, Any?>
            same("export(${c["secrets"]})", want - "created", got - "created")  // created: local time zone
            assertTrue(Regex("""\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d""").matches(got["created"] as String))
        }
    }

    @Test
    fun readIsTheCore() {
        val current = ref["current"] as Map<String, Any?>
        for (c in ref["read"] as List<Map<String, Any?>>) {
            val text = c["text"] as String
            if ("error" in c) {
                try {
                    SettingsFile.read(text, current)
                    fail("no error for $text")
                } catch (e: SettingsFile.BadFile) {
                    assertEquals(text, c["error"], e.message)
                }
                continue
            }
            val (new, report) = SettingsFile.read(text, current)
            same("read($text)", c["new"], new)
            same("report($text)", c["report"], report.asMap())
        }
    }

    @Test
    fun migrateIsTheCore() {
        for (c in ref["migrate"] as List<Map<String, Any?>>) {
            same("migrate(${c["values"]})", c["out"], SettingsFile.migrate(c["values"] as Map<String, Any?>))
        }
    }

    @Test
    fun roundTripWithoutAndWithSecrets() {
        val values = Schema.validate(mapOf("server" to "http://192.168.1.10:1984", "camera" to "garden", "duration" to 45,
            "token" to "tok3n", "mqtt_password" to "secret1", "wizard_done" to true)).first
        val other = Schema.validate(mapOf("token" to "mine", "mqtt_password" to "mine too")).first
        val plain = SettingsFile.dumps(SettingsFile.export(values, secrets = false))
        assertFalse(plain.contains("tok3n") || plain.contains("secret1") || plain.contains("wizard_done"))
        val (new, report) = SettingsFile.read(plain, other)
        assertEquals("http://192.168.1.10:1984", new["server"])
        assertEquals(45, new["duration"])
        assertEquals("mine", new["token"])  // not in the file: this player's own token stays
        assertEquals("mine too", new["mqtt_password"])
        assertFalse(report.secrets)
        assertEquals(listOf("camera", "duration", "server"), report.changed)
        val (withSecrets, r2) = SettingsFile.read(SettingsFile.dumps(SettingsFile.export(values, secrets = true)), other)
        assertEquals("tok3n", withSecrets["token"])
        assertEquals("secret1", withSecrets["mqtt_password"])
        assertTrue(r2.secrets)
        assertEquals(values.filterKeys { it != "wizard_done" }, withSecrets.filterKeys { it != "wizard_done" })
    }

    @Test
    fun aFileOfANewerCamAlertIsRefused() {
        val doc = SettingsFile.export(Schema.validate(emptyMap()).first).toMutableMap()
        doc["schema_version"] = CoreData.load().schemaVersion + 1
        try {
            SettingsFile.read(SettingsFile.dumps(doc), emptyMap())
            fail("newer file imported")
        } catch (e: SettingsFile.BadFile) {
            assertEquals("made by a newer CamAlert", e.message)
        }
    }

    @Test
    fun prettyJsonIsWhatPythonReads() {
        val text = Json.pretty(mapOf("b" to listOf(1, "x"), "a" to emptyMap<String, Any?>(), "c" to emptyList<Any?>()))
        assertEquals("{\n  \"a\": {},\n  \"b\": [\n    1,\n    \"x\"\n  ],\n  \"c\": []\n}", text)
    }

    @Test
    fun backupsAndUndo() {
        val dir = Files.createTempDirectory("camalert-backups").toFile()
        var now = 1795000000.0
        val backups = SettingsFile.Backups(dir, keep = 3, clock = { now })
        assertNull(backups.latest())
        assertNull(backups.rollback(emptyMap()))
        val before = Schema.validate(mapOf("camera" to "garden", "token" to "tok3n")).first
        backups.save(before, "import")
        val imported = before + ("camera" to "front_door")
        now += 1
        val (back, report, used) = backups.rollback(imported)!!
        assertEquals("import", used.reason)
        assertEquals("garden", back["camera"])
        assertEquals("tok3n", back["token"])  // a backup always holds the secrets
        assertEquals(listOf("camera"), report.changed)
        assertEquals("rollback", backups.latest()!!.reason)  // the undo itself can be undone
        repeat(5) { now += 0; backups.save(before, "import") }  // same second: -2, -3, ... names
        assertEquals(3, backups.list().size)
        java.io.File(dir, "settings-backup-broken.json").writeText("{")
        assertEquals(3, backups.list().size)
        dir.deleteRecursively()
    }

    /** #147: the HTTP routes use the same file, backups and apply as the menu; the body is never logged. */
    @Test
    fun throughTheHttpApi() {
        val dir = Files.createTempDirectory("camalert-api").toFile()
        val stored = LinkedHashMap(Schema.validate(emptyMap()).first).apply { put("token", "tok"); put("mqtt_password", "pw") }
        val logged = ArrayList<String>()
        val b = object : Backend by HttpContractTest.TestBackend(emptyMap(), RecordingController(), null, dir) {
            override fun settings() = stored
            override fun settingsValues() = LinkedHashMap(stored)
            override fun applySettings(values: Map<String, Any?>): List<String> {
                val changed = values.keys.filter { values[it] != stored[it] }.sorted()
                stored.putAll(values)
                return changed
            }
            override fun settingsBackups() = SettingsFile.Backups(dir)
            override fun log(message: String, level: String) { logged.add(message) }
        }
        val api = Api()
        fun call(method: String, path: String, body: String = "", query: Map<String, String> = emptyMap()) =
            api.handle(b, Request(method, path, query, "192.168.1.5", "tok", "", body.toByteArray(), "application/json"))
        val export = call("GET", "/camalert/settings_export").body as Map<String, Any?>
        assertFalse("token" in (export["settings"] as Map<String, Any?>))
        val withSecrets = call("GET", "/camalert/settings_export", query = mapOf("secrets" to "1")).body as Map<String, Any?>
        assertEquals("pw", (withSecrets["settings"] as Map<String, Any?>)["mqtt_password"])
        val file = LinkedHashMap(export).apply { put("settings", LinkedHashMap(export["settings"] as Map<String, Any?>).apply { put("duration", 45) }) }
        val imported = call("POST", "/camalert/settings_import", Json.write(file))
        assertEquals(200, imported.code)
        assertEquals(listOf("duration"), (imported.body as Map<String, Any?>)["changed"])
        assertEquals(45, stored["duration"])
        assertEquals("tok", stored["token"])  // not in the file: kept
        assertEquals(listOf("import"), SettingsFile.Backups(dir).list().map { it.reason })
        assertTrue(logged.any { it.startsWith("settings imported by 192.168.1.5: 1 changed") })
        assertFalse(logged.any { "45" in it })  // the body (the file) is never logged
        val undone = call("POST", "/camalert/settings_undo")
        assertEquals(listOf("duration"), (undone.body as Map<String, Any?>)["changed"])
        assertEquals(30, stored["duration"])
        dir.deleteRecursively()
    }
}
