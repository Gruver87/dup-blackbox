"""TDQS hygiene for MCP tools/list (Glama-oriented enrichment)."""

from __future__ import annotations

import unittest

from dup_blackbox.mcp_shim import _stub_tools
from dup_blackbox.mcp_tdqs import MIN_DESC_LEN, TOOL_SPECS, enrich_tools, hygiene_errors


class TestMcpTdqs(unittest.TestCase):
    def test_enriched_stub_tools_pass_hygiene(self) -> None:
        tools = _stub_tools()
        errs = hygiene_errors(tools)
        self.assertEqual(errs, [], msg="\n".join(errs))

    def test_tool_count_matches_specs(self) -> None:
        tools = _stub_tools()
        names = {t["name"] for t in tools}
        self.assertEqual(names, set(TOOL_SPECS))
        self.assertGreaterEqual(len(tools), 40)

    def test_every_tool_has_long_desc_and_annotations(self) -> None:
        for t in _stub_tools():
            desc = t["description"]
            self.assertGreaterEqual(len(desc), MIN_DESC_LEN, t["name"])
            ann = t["annotations"]
            for hint in ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"):
                self.assertIsInstance(ann[hint], bool, f"{t['name']}.{hint}")
            self.assertTrue(ann.get("title"))
            for prop_name, prop in (t["inputSchema"].get("properties") or {}).items():
                self.assertTrue(
                    str(prop.get("description") or "").strip(),
                    f"{t['name']}.{prop_name}",
                )

    def test_enrich_is_idempotent(self) -> None:
        once = _stub_tools()
        twice = enrich_tools(once)
        self.assertEqual(
            [t["description"] for t in once],
            [t["description"] for t in twice],
        )

    def test_hygiene_catches_short_desc(self) -> None:
        bad = [
            {
                "name": "blackbox_doctor",
                "description": "short",
                "annotations": {
                    "title": "Doctor",
                    "readOnlyHint": True,
                    "destructiveHint": False,
                    "idempotentHint": True,
                    "openWorldHint": False,
                },
                "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
            }
        ]
        errs = hygiene_errors(bad)
        self.assertTrue(any("description length" in e for e in errs))


if __name__ == "__main__":
    unittest.main()
