"""MCP --profile core|full surface (7 core / full catalog)."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import (
    CORE_TOOL_NAMES,
    Recorder,
    _active_tool_names,
    _all_tool_names,
    _profile_gate_error,
    _stub_tools,
    _tools_for_session,
    main,
    selftest,
    serve_stub,
)


class TestMcpProfile(unittest.TestCase):
    def test_core_count_locked(self) -> None:
        self.assertEqual(len(CORE_TOOL_NAMES), 7)
        self.assertEqual(
            CORE_TOOL_NAMES,
            frozenset(
                {
                    "blackbox_init",
                    "blackbox_tool",
                    "blackbox_close",
                    "blackbox_seal",
                    "blackbox_holes",
                    "blackbox_verify",
                    "blackbox_pack",
                }
            ),
        )
        self.assertGreaterEqual(len(_all_tool_names()), 40)
        self.assertTrue(CORE_TOOL_NAMES.issubset(_all_tool_names()))

    def test_tools_for_session_filters(self) -> None:
        core = _tools_for_session(profile="core")
        full = _tools_for_session(profile="full")
        self.assertEqual({t["name"] for t in core}, set(CORE_TOOL_NAMES))
        self.assertEqual(len(core), 7)
        self.assertEqual({t["name"] for t in full}, {t["name"] for t in _stub_tools()})
        self.assertGreaterEqual(len(full), 40)

    def test_profile_gate_refuses_full_only(self) -> None:
        err = _profile_gate_error("blackbox_doctor", profile="core")
        self.assertIsNotNone(err)
        assert err is not None
        self.assertFalse(err["ok"])
        self.assertIn("profile full", err["error"])
        self.assertIsNone(_profile_gate_error("blackbox_holes", profile="core"))
        self.assertIsNone(_profile_gate_error("blackbox_doctor", profile="full"))
        unknown = _profile_gate_error("not_a_real_tool", profile="core")
        self.assertIsNotNone(unknown)
        assert unknown is not None
        self.assertIn("unknown tool", unknown["error"])

    def test_serve_stub_lists_core_and_gates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="profile")
            rec = Recorder(j)
            reqs = [
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n",
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "tools/call",
                        "params": {"name": "blackbox_doctor", "arguments": {}},
                    }
                )
                + "\n",
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {"name": "blackbox_holes", "arguments": {}},
                    }
                )
                + "\n",
            ]
            buf = io.StringIO()
            with mock.patch("sys.stdin", io.StringIO("".join(reqs))), redirect_stdout(buf):
                serve_stub(rec, profile="core")
            lines = [ln for ln in buf.getvalue().splitlines() if ln.strip()]
            listed = {t["name"] for t in json.loads(lines[0])["result"]["tools"]}
            self.assertEqual(listed, set(CORE_TOOL_NAMES))
            gated = json.loads(lines[1])["result"]
            self.assertTrue(gated["isError"])
            self.assertIn("profile full", gated["content"][0]["text"])
            holes = json.loads(lines[2])["result"]
            self.assertFalse(holes.get("isError", False))
            body = json.loads(holes["content"][0]["text"])
            self.assertFalse(body.get("ready"))

    def test_selftest_ok(self) -> None:
        self.assertEqual(selftest(), 0)

    def test_main_selftest_flag(self) -> None:
        self.assertEqual(main(["--selftest"]), 0)

    def test_active_tool_names(self) -> None:
        self.assertEqual(_active_tool_names("core"), CORE_TOOL_NAMES)
        self.assertEqual(_active_tool_names("full"), _all_tool_names())


if __name__ == "__main__":
    unittest.main()
