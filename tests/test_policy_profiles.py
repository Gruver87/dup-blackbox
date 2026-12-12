"""Policy profile presets."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub
from dup_blackbox.policy import POLICY_PROFILES, limiter_from_policy
from dup_blackbox.seal import seal_session


class TestPolicyProfiles(unittest.TestCase):
    def test_profiles(self) -> None:
        self.assertIsNotNone(limiter_from_policy("default"))
        self.assertIsNotNone(limiter_from_policy("strict"))
        self.assertIsNone(limiter_from_policy("off"))
        strict = limiter_from_policy("strict")
        assert strict is not None
        self.assertEqual(strict.max_calls, int(POLICY_PROFILES["strict"]["max_calls"]))
        with self.assertRaises(ValueError):
            limiter_from_policy("nope")

    def test_mcp_index_upsert_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="idx")
            j.append("session.close", {"reason": "t"})
            seal_session(j)
            rec = Recorder(j)
            out = _handle_stub(rec, "blackbox_index", {})
            self.assertTrue(out.get("ok"))
            self.assertEqual(out.get("mode"), "upsert")
            self.assertFalse(out.get("ready"))


if __name__ == "__main__":
    unittest.main()
