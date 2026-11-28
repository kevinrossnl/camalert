"""The master translation catalogue (core/i18n, tools/i18n/i18n.py, #38/#43): every format is generated from it and
checked for missing translations, placeholders, forbidden synonyms, tone and glossary terms."""
import json
import os
import re
import unittest
import xml.etree.ElementTree as ET

import _paths

_paths.add(os.path.join(_paths.TOOLS, "i18n"), _paths.TOOLS)
import i18n  # noqa: E402

LANGS = ("nl", "de", "fr", "it", "pl")
KODI_CODES = {"en": "en_gb", "nl": "nl_nl", "de": "de_de", "fr": "fr_fr", "it": "it_it", "pl": "pl_pl"}
KODI_LANGUAGE = os.path.join(_paths.KODI_ADDON, "resources", "language")
HA_TRANSLATIONS = os.path.join(_paths.HA, "translations")
ATV_RES = os.path.join(_paths.PLAYERS, "androidtv", "app", "src", "main", "res")
WEB_TEXTS = os.path.join(_paths.PLAYERS, "web", "core", "i18n.js")
EXT_LOCALES = os.path.join(_paths.PLAYERS, "web", "extension", "_locales")

# #43: the variants the UI review found in the shipped files; none may come back, in any format.
# (English text it applies to (regex) or None for every text, the old variant (regex))
OLD_VARIANTS = {
    "nl": [(None, r"Foto-venster"), (None, r"Omschakelen naar live beeld"), (None, r"Naar livestream schakelen"),
           (r"^Display mode$", r"^Weergave$"), (r"\b(hold|paused)\b", r"\bvast\b"), (None, r"\bu\b"), (None, r"\buw\b")],
    "de": [(None, r"Nur Hinweis"), (r"^Display mode$", r"^Anzeige$"), (None, r"Sperrzeit"), (None, r"\bSie "),
           (None, r"\bIhr(e|en|em|er|es)?\b"), (None, r"\bIhnen\b")],
    "fr": [(None, r"Tournée"), (None, r"\bVisite\b"), (None, r"Basculer vers le direct"), (None, r"Passer au direct"),
           (r"(?i)\bpaused\b", r"\bfixe\b"), (None, r"\btu\b")],
    "it": [(None, r"Passa al flusso live"), (None, r"Passa allo streaming live"), (None, r"\b(tuo|tua|tuoi|tue)\b")],
    "pl": [(None, r"Okno zdjęć"), (r"(?i)\bpaused\b", r"(?i)\bstop\b"), (None, r"\b(twój|twoja|twoje|Pan|Pani)\b")],
}


class TestCatalogue(unittest.TestCase):
    def test_no_problems(self):
        self.assertEqual(i18n.problems(), [], "run: python3 tools/i18n/i18n.py update / build, then translate")

    def test_glossary(self):
        g = i18n.glossary()
        langs = ("en",) + i18n.LANGS
        self.assertEqual(len({"priority" if t["id"].startswith("priority_") else t["id"] for t in g["terms"]}), 20)
        for t in g["terms"]:
            self.assertTrue(all(t.get(lang) for lang in langs), t["id"])
        self.assertEqual(g["tone"], {"nl": "je", "de": "du", "fr": "vous", "it": "impersonal", "pl": "impersonal"})
        self.assertEqual(set(g["forbidden"]), set(langs))

    def problems_with(self, lang, msgid, text, where=None):
        """problems() with one translation replaced."""
        load, real = i18n.load, {}

        def fake(lng):
            cat = real.setdefault(lng, load(lng))
            if lng == lang:
                cat = dict(cat)
                cat[("", msgid)] = text
            return cat
        i18n.load = fake
        try:
            return [p for p in i18n.problems() if not p.startswith("not up to date")]
        finally:
            i18n.load = load

    def test_forbidden_synonym_fails(self):
        cases = [("nl", "Photo window", "Foto-venster"), ("de", "Notification", "Nur Hinweis"),
                 ("fr", "Tour: seconds per camera", "Tournée : secondes par caméra"),
                 ("pl", "Photo window", "Okno zdjęć"), ("de", "Address of your go2rtc server, e.g. http://192.168.1.10:1984",
                                                          "Adresse Ihres go2rtc-Servers, z. B. http://192.168.1.10:1984"),
                 ("nl", "Ignore normal requests while the receiver is recording.",
                  "Normale verzoeken negeren terwijl u een opname maakt.")]
        for lang, msgid, text in cases:
            with self.subTest(lang=lang, text=text):
                self.assertTrue(any("uses" in p for p in self.problems_with(lang, msgid, text)))

    def test_old_kodi_labels_are_refused(self):
        """#60 / #56: the Kodi labels that differed from the glossary are refused in English sources too."""
        import json
        import re
        with open(os.path.join(_paths.ROOT, "core", "i18n", "glossary.json"), encoding="utf-8") as f:
            rules = json.load(f)["forbidden"]["en"]
        for old in ("Recent events", "Switch to live stream", "Notification only"):
            with self.subTest(old=old):
                self.assertTrue(any(re.search(r["pattern"], old, re.I) for r in rules))

    def test_placeholder_mismatch_fails_in_every_format(self):
        cases = [("nl", "%s: snapshot %d ms", "%s: foto ms"),                       # Enigma2 + Kodi
                 ("de", "Show {camera}", "Kamera anzeigen")]                         # Home Assistant
        for lang, msgid, text in cases:
            with self.subTest(msgid=msgid):
                found = self.problems_with(lang, msgid, text)
                self.assertTrue(any("placeholders differ" in p for p in found), found)
        found = self.problems_with("fr", "%s: snapshot %d ms", "")
        self.assertTrue(any("missing translation" in p for p in found))

    def test_glossary_term_verbatim(self):
        found = self.problems_with("it", "Display mode", "Visualizzazione")
        self.assertTrue(any("glossary term" in p for p in found), found)
        found = self.problems_with("de", "Volume during live view (%)", "Lautstärke beim Live-Video (%)")
        self.assertTrue(any("contains the term" in p for p in found), found)

    def test_placeholders(self):
        self.assertEqual(i18n.placeholders("%s at %(cam)s {camera} [%key:common::x%] %d"),
                         sorted(["%s", "%(cam)s", "{camera}", "[%key:common::x%]", "%d"]))

    def test_lookup_prefers_context(self):
        cat = {("", "Normal"): "Normale", ("kodi", "Normal"): "K", ("kodi:30231", "Normal"): "Normal"}
        self.assertEqual(i18n.lookup(cat, "kodi:30231", "Normal"), "Normal")
        self.assertEqual(i18n.lookup(cat, "kodi:30140", "Normal"), "K")
        self.assertEqual(i18n.lookup(cat, "e2", "Normal"), "Normale")
        self.assertIsNone(i18n.lookup(cat, "e2", "Other"))

    def test_kodi_ids_stay(self):
        """Ids of the en_gb strings.po are the Kodi source: every translated file has the same ids in the same order."""
        en = [i for i, _s in i18n.kodi_source()]
        self.assertTrue(all(i >= 30000 for i in en))
        for lang in i18n.LANGS:
            ids = [int(c[1:]) for c, _i, _s, _x in i18n.read_po(i18n._kodi_path(lang))]
            self.assertEqual(ids, en, lang)

    def test_example_names_stay_english(self):
        """#43: example camera and stream names are go2rtc names, the same in every language."""
        msgid = "e.g. front_door=rot180|garden=mirror (rot180, mirror, flip)"
        found = self.problems_with("de", msgid, "z. B. haustuer=rot180|garten=mirror (rot180, mirror, flip)")
        self.assertTrue(any("example name" in p for p in found), found)
        self.assertFalse(self.problems_with("de", msgid, "z. B. front_door=rot180|garden=mirror (rot180, mirror, flip)"))

    def test_term_inside_a_sentence_is_small(self):
        msgid = [m for _w, m in i18n.sources() if m.startswith("A photo window of its own")][0]
        good = i18n.lookup(i18n.load("fr"), "ha", msgid)
        found = self.problems_with("fr", msgid, good.replace("Une fenêtre photo", "Une Fenêtre photo"))
        self.assertTrue(any("small letter" in p for p in found), found)

    def test_extension_store_texts_are_checked(self):
        real = i18n.extension_texts
        i18n.extension_texts = lambda lang: [("Kamerabilder auf Ihrem Bildschirm", "x")] if lang == "de" else []
        try:
            self.assertTrue(any("uses" in p for p in i18n.problems()))
        finally:
            i18n.extension_texts = real


def shipped(lang):
    """{(format, key): (english, text)} straight from the files every player ships (not from the catalogue), so a
    hand edit of a generated file is caught too."""
    out = {}
    for _c, msgid, text, _x in i18n.read_po(os.path.join(_paths.PO, lang + ".po")):
        out[("enigma2", msgid)] = (msgid, text)
    kodi = os.path.join(KODI_LANGUAGE, "resource.language.%s" % KODI_CODES[lang], "strings.po")
    for ctx, msgid, text, _x in i18n.read_po(kodi):
        out[("kodi", ctx)] = (msgid, text)

    def leaves(d, prefix=""):
        for k, v in d.items():
            if isinstance(v, dict):
                yield from leaves(v, prefix + k + ".")
            else:
                yield prefix + k, v
    with open(os.path.join(HA_TRANSLATIONS, "en.json"), encoding="utf-8") as f:
        en = dict(leaves(json.load(f)))
    with open(os.path.join(HA_TRANSLATIONS, lang + ".json"), encoding="utf-8") as f:
        for k, v in leaves(json.load(f)):
            out[("ha", k)] = (en.get(k, ""), v)
    def android(path):
        """{name: text} of an Android strings.xml, with the resource escapes (\\' \\" \\n) undone."""
        unescape = lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1))  # noqa: E731
        return {e.get("name"): re.sub(r"\\(.)", unescape, "".join(e.itertext())) for e in ET.parse(path).getroot()}
    en = android(os.path.join(ATV_RES, "values", "strings.xml"))
    for name, text in android(os.path.join(ATV_RES, "values-" + lang, "strings.xml")).items():
        out[("androidtv", name)] = (en.get(name, ""), text)
    with open(WEB_TEXTS, encoding="utf-8") as f:
        js = f.read()
    texts = json.loads(js[js.index("{"):js.rindex("}") + 1])
    for msgid, text in texts[lang].items():
        out[("web", msgid)] = (msgid, text)
    with open(os.path.join(EXT_LOCALES, lang, "messages.json"), encoding="utf-8") as f:
        for k, m in json.load(f).items():
            out[("extension", k)] = ("", m["message"])
    return out


class TestShippedFiles(unittest.TestCase):
    """#43: terminology and tone in the generated files themselves: Enigma2 po/, every Kodi strings.po, the Home
    Assistant translations, Android TV strings.xml, the web player texts and the extension's store texts."""

    @classmethod
    def setUpClass(cls):
        cls.glossary = i18n.glossary()
        cls.files = {lang: shipped(lang) for lang in LANGS}

    def test_every_format_is_read(self):
        for lang in LANGS:
            formats = {f for f, _k in self.files[lang]}
            self.assertEqual(formats, {"enigma2", "kodi", "ha", "androidtv", "web", "extension"}, lang)

    def test_no_forbidden_synonym_or_tone(self):
        for lang in LANGS:
            rules = [(None, re.compile(r["pattern"], 0 if r.get("case") else re.I))
                     for r in self.glossary["forbidden"][lang]]
            rules += [(en and re.compile(en), re.compile(p)) for en, p in OLD_VARIANTS[lang]]
            for (fmt, key), (en, text) in self.files[lang].items():
                for where, rx in rules:
                    if where and not where.search(en):
                        continue
                    with self.subTest(lang=lang, fmt=fmt, key=key, pattern=rx.pattern):
                        self.assertIsNone(rx.search(text), text)

    def test_glossary_terms_verbatim(self):
        """A text that is exactly a glossary term (in English) is exactly its translation, in every format."""
        terms = {t["en"].lower(): t for t in self.glossary["terms"]}
        seen = set()
        for lang in LANGS:
            for (fmt, key), (en, text) in self.files[lang].items():
                t = terms.get(en.strip().lower())
                if t:
                    seen.add(t["id"])
                    with self.subTest(lang=lang, fmt=fmt, key=key):
                        self.assertEqual(text.lower(), t[lang].lower())
        self.assertIn("photo_window", seen)
        self.assertIn("display_mode", seen)

    def test_example_names_stay_english(self):
        names = [re.compile(r"(?<![\w.])%s(?!\w)" % re.escape(n)) for n in self.glossary["verbatim"]]
        for lang in LANGS:
            for (fmt, key), (en, text) in self.files[lang].items():
                for rx in names:
                    if rx.search(en):
                        with self.subTest(lang=lang, fmt=fmt, key=key, name=rx.pattern):
                            self.assertRegex(text, rx)

    def test_issue_43_fixes(self):
        """The single findings of #43: Kodi 30075 complete, 30019 says when the port is used, HA camera field."""
        for lang in LANGS:
            f = self.files[lang]
            with self.subTest(lang=lang, id=30075):
                self.assertIn("HLS", f[("kodi", "#30075")][1])
                self.assertEqual(f[("kodi", "#30075")][1].count(";"), 2)
            with self.subTest(lang=lang, id=30019):
                self.assertEqual(f[("kodi", "#30019")][0], "Usually 8554. Used for live view in the RTSP format.")
                self.assertIn("RTSP", f[("kodi", "#30019")][1])
                live = {t["id"]: t for t in self.glossary["terms"]}["live_view"][lang]
                if lang in self.glossary["contains_languages"]:  # Polish inflects the term
                    self.assertIn(live.lower(), f[("kodi", "#30019")][1].lower())
        self.assertEqual(self.files["nl"][("ha", "services.show.fields.camera.name")][1], "Camera's")


if __name__ == "__main__":
    unittest.main()
