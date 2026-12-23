// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
package org.camalert.core

import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Settings as one file (#134), the port of camalert_core.settingsfile: the same camalert-settings.json as Enigma2
 * and Kodi (#7, #13). Export leaves the passwords and the access token out unless asked; import validates against
 * the schema, migrates a file of an older schema version, refuses a file of a newer CamAlert and keeps what the
 * file does not hold. Backups (always with secrets) make the last import undoable. Constants come from core.json
 * ("settings_file"); CoreReferenceTest checks the answers against the Python core.
 */
@Suppress("UNCHECKED_CAST")
object SettingsFile {
    class BadFile(reason: String) : IllegalArgumentException(reason)

    /** What an import changed: ids that changed, had a broken value, belong to another player, are unknown. */
    data class Report(val changed: List<String>, val problems: List<String>, val skipped: List<String>,
                      val unknown: List<String>, val secrets: Boolean) {
        fun asMap(): Map<String, Any?> = mapOf("changed" to changed, "problems" to problems, "skipped" to skipped,
            "unknown" to unknown, "secrets" to secrets)
    }

    private fun meta(data: CoreData) = data.raw["settings_file"] as Map<String, Any?>
    fun fileName(data: CoreData = CoreData.load()) = meta(data)["file_name"] as String
    fun secretIds(data: CoreData = CoreData.load()) = (meta(data)["secret_ids"] as List<String>).toSet()
    private fun addressIds(data: CoreData) = (meta(data)["address_ids"] as List<String>).toSet()

    /** A login (user:password@) or a token in an address (settingsfile.has_login): any @ in an address counts. */
    fun hasLogin(id: String, value: Any?, data: CoreData = CoreData.load()): Boolean =
        value is String && ("://" in value || id in addressIds(data)) && ("@" in value || Obs.redact(value) != value)

    /** The English reason texts (translated by the app through the catalogue). */
    fun texts(data: CoreData = CoreData.load()) = meta(data)["texts"] as Map<String, String>

    private fun exported(data: CoreData) = data.settings.filter { it.level != "internal" }

    /** created: seconds since 1970; local time like Python's time.localtime. */
    fun created(seconds: Double): String =
        SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.ROOT).format(Date((Math.floor(seconds) * 1000).toLong()))

    /** values: {id: value} of this player. Settings it lacks get their default; secrets only if asked. */
    fun export(values: Map<String, Any?>, secrets: Boolean = false, player: String? = null,
               created: Double = System.currentTimeMillis() / 1000.0, data: CoreData = CoreData.load()): Map<String, Any?> {
        val secret = secretIds(data)
        val out = LinkedHashMap<String, Any?>()
        for (s in exported(data)) {
            if (s.id in secret && !secrets) continue
            out[s.id] = try { s.coerce(if (s.id in values) values[s.id] else s.default) } catch (e: Exception) { s.default }
            // an address with user:password@ is a secret too; without it an import keeps the one of the player
            if (!secrets && hasLogin(s.id, out[s.id], data)) out.remove(s.id)
        }
        val m = meta(data)
        val doc = linkedMapOf<String, Any?>("format" to m["format"], "format_version" to m["format_version"],
            "schema_version" to data.schemaVersion, "platform" to "androidtv", "created" to created(created),
            "secrets" to secrets, "settings" to out)
        if (!player.isNullOrEmpty()) doc["player"] = player
        return doc
    }

    /** The file as JSON text, keys sorted and indented like the Python players write it. */
    fun dumps(doc: Map<String, Any?>): String = Json.pretty(doc)

    /** The settings file as a map, or BadFile. */
    fun parse(text: String, data: CoreData = CoreData.load()): Map<String, Any?> {
        val t = texts(data)
        val doc = try { Json.parse(text) } catch (e: Exception) { throw BadFile(t.getValue("not_a_file")) }
        if (doc !is Map<*, *> || doc["format"] != meta(data)["format"] || doc["settings"] !is Map<*, *>)
            throw BadFile(t.getValue("not_a_file"))
        val version = doc["schema_version"]
        if (version !is Long || version < 1) throw BadFile(t.getValue("not_a_file"))
        if (version > data.schemaVersion) throw BadFile(t.getValue("too_new"))
        return doc as Map<String, Any?>
    }

    private val TRUE = listOf("true", "1", "yes", "on")

    /** schema.migrate: a version-1 file -> version-2 meanings (renamed keys, yes/no chime, skip_media). */
    fun migrate(values: Map<String, Any?>, data: CoreData = CoreData.load()): Map<String, Any?> {
        val out = LinkedHashMap(values)
        for ((old, new) in meta(data)["renamed_v1"] as Map<String, String>) {
            if (old in out) {
                val v = out.remove(old)
                if (new !in out) out[new] = v
            }
        }
        if ("chime" in out) {
            val chime = out["chime"]
            val t = chime.toString().trim().lowercase()
            if (chime is Boolean || t in TRUE + listOf("false", "0", "no", ""))
                out["chime"] = if (chime == true || (chime !is Boolean && t in TRUE)) "high" else "off"
        }
        if ("skip_media" in out) {
            val media = out.remove("skip_media")
            if ("skip_playing" !in out)
                out["skip_playing"] = if (media == true || (media !is Boolean && media.toString().trim().lowercase() in TRUE)) "video" else "off"
        }
        return out
    }

    /** (new values, report) for an import: current with the file applied (settingsfile.read). */
    fun read(text: String, current: Map<String, Any?>, data: CoreData = CoreData.load()): Pair<Map<String, Any?>, Report> {
        val doc = parse(text, data)
        var values = doc["settings"] as Map<String, Any?>
        if ((doc["schema_version"] as Long) < data.schemaVersion) values = migrate(values, data)
        val known = (meta(data)["known_ids"] as List<String>).toSet()
        val mine = exported(data).associateBy { it.id }
        val new = LinkedHashMap(current)
        val changed = ArrayList<String>(); val problems = ArrayList<String>()
        val skipped = ArrayList<String>(); val unknown = ArrayList<String>()
        for (id in values.keys.sorted()) {
            if (id !in known) { unknown.add(id); continue }
            val s = mine[id]
            if (s == null) { skipped.add(id); continue }
            val value = try { s.coerce(values[id]) } catch (e: Exception) { problems.add(id); continue }
            val before = if (id in current) try { s.coerce(current[id]) } catch (e: Exception) { null } else null
            if (before != value) changed.add(id)
            new[id] = value
        }
        val secrets = when (val x = doc["secrets"]) {  // Python bool()
            null -> false
            is Boolean -> x
            is Number -> x.toDouble() != 0.0
            is String -> x.isNotEmpty()
            is Collection<*> -> x.isNotEmpty()
            is Map<*, *> -> x.isNotEmpty()
            else -> true
        }
        return Pair(new, Report(changed, problems, skipped, unknown, secrets))
    }

    /** Copies of the settings before an import or an undo, newest first; keep = how many stay (settingsfile.Backups). */
    class Backups(val folder: File, val keep: Int = 5, val clock: () -> Double = { System.currentTimeMillis() / 1000.0 },
                  val data: CoreData = CoreData.load()) {
        class Item(val file: File, val created: String, val reason: String)

        fun save(values: Map<String, Any?>, reason: String, player: String? = null): File {
            folder.mkdirs()
            val now = clock()
            val doc = LinkedHashMap(export(values, true, player, now, data))
            doc["reason"] = reason
            val base = "settings-backup-" + SimpleDateFormat("yyyyMMdd-HHmmss", Locale.ROOT).format(Date((now * 1000).toLong()))
            var f = File(folder, "$base.json")
            var n = 1
            while (f.exists()) { n += 1; f = File(folder, "$base-$n.json") }
            val tmp = File(folder, f.name + ".tmp")
            tmp.writeText(dumps(doc), Charsets.UTF_8)
            if (!tmp.renameTo(f)) throw java.io.IOException("cannot write ${f.name}")
            for (old in list().drop(keep)) old.file.delete()
            return f
        }

        fun list(): List<Item> {
            val files = folder.listFiles { f -> f.name.startsWith("settings-backup-") && f.name.endsWith(".json") } ?: return emptyList()
            return files.mapNotNull { f ->
                try {
                    val doc = parse(f.readText(Charsets.UTF_8), data)
                    Triple(f, doc, f.lastModified())
                } catch (e: Exception) { null }
            }.sortedWith(compareByDescending<Triple<File, Map<String, Any?>, Long>> { it.third }.thenByDescending { it.first.name })
                .map { Item(it.first, it.second["created"]?.toString() ?: "", it.second["reason"]?.toString() ?: "") }
        }

        fun latest(): Item? = list().firstOrNull()

        /** (new values, report, the backup used) from the newest backup, after saving the current settings as a
         *  backup (so an undo can be undone the same way); null without backups. */
        fun rollback(current: Map<String, Any?>, player: String? = null): Triple<Map<String, Any?>, Report, Item>? {
            val last = latest() ?: return null
            val (new, report) = read(last.file.readText(Charsets.UTF_8), current, data)
            save(current, "rollback", player)
            return Triple(new, report, last)
        }
    }
}
