"""Explicit session delete — confirm required; removes disk bytes; never PASS."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from dup_blackbox.errors import BlackBoxError, SessionError
from dup_blackbox.journal import SessionJournal
from dup_blackbox.sessions import delete_session


class SessionDeleteTests(unittest.TestCase):
    def test_refuse_without_confirm(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            j = SessionJournal.create(root, label="demo", agent="test")
            with self.assertRaises(BlackBoxError):
                delete_session(j.root, root, confirm=False)
            self.assertTrue(j.root.is_dir())

    def test_delete_removes_directory(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            j = SessionJournal.create(root, label="demo", agent="test")
            path = j.root
            self.assertTrue(path.is_dir())
            out = delete_session(path, root, confirm=True)
            self.assertTrue(out["ok"])
            self.assertFalse(out["ready"])
            self.assertFalse(path.exists())
            self.assertIn("deleted", out)

    def test_refuse_outside_root(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "sessions"
            root.mkdir()
            other = Path(td) / "other"
            other.mkdir()
            (other / "session.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(SessionError):
                delete_session(other, root, confirm=True)


if __name__ == "__main__":
    unittest.main()
