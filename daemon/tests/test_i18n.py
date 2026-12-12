import os
import unittest
from unittest import mock

from fanforge.i18n import MESSAGES, current_lang, t

LANG_VARS = ("FANFORGE_LANG", "LC_ALL", "LC_MESSAGES", "LANG")


def env(**values):
    clean = {k: v for k, v in os.environ.items() if k not in LANG_VARS}
    clean.update(values)
    return mock.patch.dict(os.environ, clean, clear=True)


class I18nTests(unittest.TestCase):
    def test_english_is_the_default(self):
        with env():
            self.assertEqual(current_lang(), "en")
            self.assertIn("automatic", t("auto_sent"))

    def test_portuguese_via_fanforge_lang(self):
        with env(FANFORGE_LANG="pt_BR.UTF-8"):
            self.assertEqual(current_lang(), "pt")
            self.assertIn("automático", t("auto_sent"))

    def test_portuguese_via_system_locale(self):
        with env(LANG="pt_BR.UTF-8"):
            self.assertEqual(current_lang(), "pt")

    def test_fanforge_lang_overrides_system_locale(self):
        with env(FANFORGE_LANG="en", LANG="pt_BR.UTF-8"):
            self.assertEqual(current_lang(), "en")

    def test_unknown_language_falls_back_to_english(self):
        with env(FANFORGE_LANG="de_DE.UTF-8"):
            self.assertEqual(current_lang(), "en")

    def test_catalogs_have_the_same_keys(self):
        self.assertEqual(set(MESSAGES["en"]), set(MESSAGES["pt"]))

    def test_placeholders_match_between_languages(self):
        import string

        def fields(text):
            return {f for _, f, _, _ in string.Formatter().parse(text) if f}

        for key in MESSAGES["en"]:
            self.assertEqual(
                fields(MESSAGES["en"][key]), fields(MESSAGES["pt"][key]), msg=key
            )


if __name__ == "__main__":
    unittest.main()
