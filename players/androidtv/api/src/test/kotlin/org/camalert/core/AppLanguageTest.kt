package org.camalert.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** #10: the language wrapper reads the setting every time, so a change applies without a process restart. */
class AppLanguageTest {
    @Test fun readsTheSettingEveryTime() {
        var stored: String? = "system"
        var reads = 0
        val lang = AppLanguage { reads++; stored }
        assertNull(lang.current())
        stored = "nl"
        assertEquals("nl", lang.current())
        stored = "system"
        assertNull(lang.current())
        assertEquals(3, reads)
    }

    @Test fun unknownMissingOrBrokenMeansDeviceLanguage() {
        assertNull(AppLanguage { null }.current())
        assertNull(AppLanguage { "xx" }.current())
        assertNull(AppLanguage { throw IllegalStateException("no prefs") }.current())
        assertEquals("de", AppLanguage { "de" }.current())
    }

    @Test fun staleAfterAChangeInBothDirections() {
        var stored: String? = "system"
        val lang = AppLanguage { stored }
        val shown = lang.current()
        assertFalse(lang.stale(shown))
        stored = "nl"
        assertTrue(lang.stale(shown))
        val shownNl = lang.current()
        assertFalse(lang.stale(shownNl))
        stored = "system"
        assertTrue(lang.stale(shownNl))
    }
}
