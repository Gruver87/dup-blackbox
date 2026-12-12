"""Structured policy files (YAML subset + JSON)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.policy import (
    POLICY_SCHEMA,
    load_policy_file,
    resolve_runtime_policy,
)


class TestPolicyFile(unittest.TestCase):
    def test_load_yaml_strict_example(self) -> None:
        root = Path(__file__).resolve().parents[1]
        spec = load_policy_file(root / "examples" / "policy.strict.yaml")
        self.assertEqual(spec.profile, "strict")
        self.assertEqual(spec.max_calls, 30)
        self.assertIn("dangerous.*", spec.deny_tools)
        self.assertIn("legacy.wipe", spec.deny_tools)
        pub = spec.to_public()
        self.assertEqual(pub["schema"], POLICY_SCHEMA)
        self.assertFalse(pub["ready"])

    def test_load_json_lab_example(self) -> None:
        root = Path(__file__).resolve().parents[1]
        spec = load_policy_file(root / "examples" / "policy.lab.json")
        self.assertEqual(spec.max_calls, 60)
        self.assertIn("unsafe.*", spec.deny_tools)

    def test_cli_overrides_union_deny(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "p.yaml"
            path.write_text(
                "\n".join(
                    [
                        f"schema: {POLICY_SCHEMA}",
                        "profile: off",
                        "deny_tools:",
                        "  - file.only",
                    ]
                ),
                encoding="utf-8",
            )
            limiter, deny, spec = resolve_runtime_policy(
                profile="default",
                policy_file=path,
                rate_limit=10,
                rate_window=30.0,
                deny_tools=["cli.extra"],
            )
            self.assertIsNotNone(limiter)
            assert limiter is not None
            self.assertEqual(limiter.max_calls, 10)
            self.assertEqual(limiter.window_sec, 30.0)
            self.assertEqual(spec.profile, "off")
            self.assertIn("file.only", deny.patterns)
            self.assertIn("cli.extra", deny.patterns)

    def test_unknown_key_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.yaml"
            path.write_text("schema: dup.blackbox.policy/1\nhard_ban: true\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_policy_file(path)

    def test_unsupported_yaml_anchor_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.yaml"
            path.write_text("schema: dup.blackbox.policy/1\nprofile: &x default\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_policy_file(path)

    def test_cli_policy_command(self) -> None:
        root = Path(__file__).resolve().parents[1]
        rc = cli_main(["--json", "policy", "--file", str(root / "examples" / "policy.strict.yaml")])
        self.assertEqual(rc, 0)

    def test_mcp_blackbox_policy_tool(self) -> None:
        self.assertIn("blackbox_policy", [t["name"] for t in _stub_tools()])
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="pol")
            out = _handle_stub(
                Recorder(j),
                "blackbox_policy",
                {
                    "policy_file": str(root / "examples" / "policy.strict.yaml"),
                    "deny_tools": ["cli.extra"],
                },
            )
            self.assertTrue(out.get("ok"))
            self.assertFalse(out.get("ready"))
            self.assertEqual(out.get("profile"), "strict")
            self.assertIn("dangerous.*", out.get("deny_patterns") or [])
            self.assertIn("cli.extra", out.get("deny_patterns") or [])


if __name__ == "__main__":
    unittest.main()
