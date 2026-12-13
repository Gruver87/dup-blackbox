"""Console UX markers — EN/RU, help, banner keys (never PASS)."""

from __future__ import annotations

import unittest
from pathlib import Path

STATIC = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "dup_blackbox"
    / "dashboard"
    / "static"
    / "index.html"
)


class ConsoleUxTests(unittest.TestCase):
    def test_console_has_i18n_help_and_flash(self) -> None:
        html = STATIC.read_text(encoding="utf-8")
        self.assertIn('translate="no"', html)
        self.assertIn("setLang", html)
        self.assertIn("btn_open", html)
        self.assertIn("data-theme-set", html)
        self.assertIn("data-lang=\"es\"", html)
        self.assertIn("tickClocks", html)
        self.assertIn("apiHeaders", html)
        self.assertIn("X-BlackBox-Token", html)
        self.assertIn("banner_selected", html)
        self.assertIn("banner_empty", html)
        self.assertIn("helpPanel", html)
        self.assertIn("button.selected", html)
        self.assertIn("markLastButton", html)
        self.assertNotIn("lastAction", html)
        self.assertNotIn('class="primary"', html)
        self.assertIn("grp_session", html)
        self.assertIn('"ru"', html)
        self.assertIn("Справка", html)
        self.assertNotIn("Железная дорога", html)
        self.assertIn("toolCallId", html)
        self.assertIn("chk_tool_error", html)
        self.assertIn("pp=dry-run", html)
        self.assertIn("/api/session-delete", html)
        self.assertIn("ProofPack (dry-run)", html)


if __name__ == "__main__":
    unittest.main()
