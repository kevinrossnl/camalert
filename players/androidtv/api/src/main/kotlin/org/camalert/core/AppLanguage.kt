// CamAlert for Android TV. Copyright (C) 2026 CamAlert developers. GPL v2.
package org.camalert.core

/**
 * #10: CamAlert's own language. [read] returns the stored setting and is asked on every call (never cached), so a
 * screen that is (re)created after a change gets the new language at once.
 */
class AppLanguage(private val read: () -> String?) {
    /** The language to force, or null for the device language ("system", unknown or unreadable). */
    fun current(): String? = (try { read() } catch (e: Exception) { null })?.takeIf { it in CoreData.load().languageNames }

    /** True when a screen built in [shown] (null = device language) no longer matches the setting. */
    fun stale(shown: String?): Boolean = current() != shown
}
