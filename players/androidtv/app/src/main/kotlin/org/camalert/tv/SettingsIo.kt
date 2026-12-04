// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
package org.camalert.tv

import android.Manifest
import android.content.ContentValues
import android.content.Context
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import org.camalert.core.SettingsFile
import java.io.File

/**
 * Settings export, import and undo on Android TV (#134). The file format, validation, migration and backups are
 * SettingsFile (the port of camalert_core.settingsfile), so the file is the same camalert-settings.json as on
 * Enigma2 and Kodi. The file goes to the device's Download folder: as a plain file up to Android 10 (storage
 * permission, asked the first time), through MediaStore from Android 11. Backups (always with the passwords and
 * the token) stay in the app's private files; uninstalling the app removes them, the exported file stays.
 * Camera devices, the UniFi console and the direct camera list are not settings and are not in the file.
 */
object SettingsIo {
    val fileName: String get() = SettingsFile.fileName()

    /** Up to Android 10 the Download folder is a plain folder (with requestLegacyExternalStorage on Android 10). */
    fun legacy() = Build.VERSION.SDK_INT < 30

    fun needsPermission(ctx: Context) = legacy() &&
        ctx.checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED

    @Suppress("DEPRECATION")
    private fun downloads(): File = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS)

    private fun player(): String? = CamAlertService.instance?.nodeName()

    fun backups(ctx: Context) = SettingsFile.Backups(File(ctx.filesDir, "settings-backups"))

    /** Writes the file and returns where it is. */
    fun export(ctx: Context, secrets: Boolean): String {
        val text = SettingsFile.dumps(SettingsFile.export(Store(ctx).values(), secrets, player()))
        if (legacy()) {
            val dir = downloads().apply { mkdirs() }
            val f = File(dir, fileName)
            val tmp = File(dir, "$fileName.tmp")
            tmp.writeText(text, Charsets.UTF_8)
            if (!tmp.renameTo(f)) throw java.io.IOException(f.absolutePath)
            return f.absolutePath
        }
        val resolver = ctx.contentResolver
        val uri = find(ctx) ?: resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, fileName)
            put(MediaStore.MediaColumns.MIME_TYPE, "application/json")
            put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS)
        }) ?: throw java.io.IOException(Environment.DIRECTORY_DOWNLOADS)
        (resolver.openOutputStream(uri, "wt") ?: throw java.io.IOException(uri.toString())).use {
            it.write(text.toByteArray(Charsets.UTF_8))
        }
        return Environment.DIRECTORY_DOWNLOADS + "/" + (name(ctx, uri) ?: fileName)
    }

    /** The exported file this app can see in Download (Android 11+: one it wrote itself), or null. */
    private fun find(ctx: Context): Uri? {
        if (Build.VERSION.SDK_INT < 29) return null
        ctx.contentResolver.query(MediaStore.Downloads.EXTERNAL_CONTENT_URI, arrayOf(MediaStore.MediaColumns._ID),
            MediaStore.MediaColumns.DISPLAY_NAME + "=?", arrayOf(fileName), MediaStore.MediaColumns.DATE_MODIFIED + " DESC")?.use { c ->
            if (c.moveToFirst()) return Uri.withAppendedPath(MediaStore.Downloads.EXTERNAL_CONTENT_URI, c.getLong(0).toString())
        }
        return null
    }

    private fun name(ctx: Context, uri: Uri): String? = try {
        ctx.contentResolver.query(uri, arrayOf(MediaStore.MediaColumns.DISPLAY_NAME), null, null, null)?.use { c ->
            if (c.moveToFirst()) c.getString(0) else null
        }
    } catch (e: Exception) { null }

    /** Where import looks, for the messages. */
    fun place(): String = if (legacy()) File(downloads(), fileName).absolutePath else Environment.DIRECTORY_DOWNLOADS + "/" + fileName

    /** (text, where) of the file in Download, or null when it is not there (Android 11+: then pick it). */
    fun findText(ctx: Context): Pair<String, String>? {
        if (legacy()) {
            val f = File(downloads(), fileName)
            return if (f.isFile) Pair(f.readText(Charsets.UTF_8), f.absolutePath) else null
        }
        val uri = find(ctx) ?: return null
        return Pair(readUri(ctx, uri), Environment.DIRECTORY_DOWNLOADS + "/" + (name(ctx, uri) ?: fileName))
    }

    fun readUri(ctx: Context, uri: Uri): String =
        (ctx.contentResolver.openInputStream(uri) ?: throw java.io.IOException(uri.toString())).use {
            String(it.readBytes(), Charsets.UTF_8)
        }

    /** Backup of the current settings, then the file; BadFile (nothing changed) when it cannot be imported. */
    fun import(ctx: Context, text: String): SettingsFile.Report {
        val store = Store(ctx)
        val current = store.values()
        val (new, report) = SettingsFile.read(text, current)
        backups(ctx).save(current, "import", player())
        apply(store, current, new)
        return report
    }

    /** Back to the settings from before the last import (the current ones become a backup first); null without one. */
    fun undo(ctx: Context): SettingsFile.Report? {
        val store = Store(ctx)
        val current = store.values()
        val (new, report, _) = backups(ctx).rollback(current, player()) ?: return null
        apply(store, current, new)
        return report
    }

    /** #147: the HTTP import and undo apply the same way; returns the changed ids. */
    fun apply(ctx: Context, new: Map<String, Any?>): List<String> {
        val store = Store(ctx)
        return apply(store, store.values(), new)
    }

    private fun apply(store: Store, current: Map<String, Any?>, new: Map<String, Any?>): List<String> {
        val changed = new.keys.filter { current[it] != new[it] }.sorted()
        for (k in changed) store.set(k, new[k])
        return changed
    }
}
