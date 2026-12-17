#!/usr/bin/env python3
"""Build side-by-side intact + hole_map-stripped .bbpack.zip for Verity / Lounge demos.

Not PASS. Intact: pack-verify ok=true, ready=false, hole_map present.
Stripped: pack-verify ok=false, ABSENT hole_map, sealed!=complete.
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

from dup_blackbox.journal import SessionJournal, digest_payload
from dup_blackbox.pack import pack_session, verify_pack, write_pack_verify
from dup_blackbox.seal import seal_session

OUT = Path(__file__).resolve().parents[1] / "examples" / "verity-hole-map-packs"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    work = OUT / "_build"
    if work.exists():
        for p in work.rglob("*"):
            if p.is_file():
                p.unlink()
    work.mkdir(parents=True, exist_ok=True)

    j = SessionJournal.create(work / "session", label="verity-demo-0.2.79")
    j.append(
        "mcp.tools.call",
        {"call_id": "c1", "name": "demo.echo", "arguments_digest": digest_payload({"q": "verity"})},
    )
    j.append(
        "mcp.tools.result",
        {
            "call_id": "c1",
            "name": "demo.echo",
            "is_error": False,
            "result_digest": digest_payload({"ok": True}),
        },
    )
    j.append("session.close", {"reason": "verity-demo"})
    seal_session(j)

    intact = OUT / "dup-blackbox-demo-intact.bbpack.zip"
    pack_session(j, intact)

    with zipfile.ZipFile(intact, "r") as zin:
        members = {
            n: zin.read(n)
            for n in zin.namelist()
            if n not in ("hole_map.json", "hole_map.html", "pack_manifest.json")
        }
        man = json.loads(zin.read("pack_manifest.json").decode("utf-8"))
    files = [
        e
        for e in (man.get("files") or [])
        if isinstance(e, dict) and e.get("name") not in ("hole_map.json", "hole_map.html")
    ]
    man["files"] = files
    man.pop("hole_map", None)

    stripped = OUT / "dup-blackbox-demo-stripped-no-hole-map.bbpack.zip"
    with zipfile.ZipFile(stripped, "w") as zout:
        for n, data in members.items():
            zout.writestr(n, data)
        zout.writestr(
            "pack_manifest.json",
            (json.dumps(man, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
        )

    v_ok = verify_pack(intact)
    v_bad = verify_pack(stripped)
    write_pack_verify(intact, OUT / "intact.pack-verify.json", fmt="json")
    write_pack_verify(stripped, OUT / "stripped.pack-verify.json", fmt="json")
    write_pack_verify(intact, OUT / "intact.pack-verify.html", fmt="html")
    write_pack_verify(stripped, OUT / "stripped.pack-verify.html", fmt="html")

    report = {
        "dup_blackbox": "0.2.79+",
        "note": "Demo only — not PASS / not audit. absent hole_map != empty map.",
        "intact": {
            "file": intact.name,
            "ok": v_ok.get("ok"),
            "ready": v_ok.get("ready"),
            "hole_map_present": (v_ok.get("hole_map") or {}).get("present"),
            "headline": (v_ok.get("handoff") or {}).get("headline"),
        },
        "stripped": {
            "file": stripped.name,
            "ok": v_bad.get("ok"),
            "ready": v_bad.get("ready"),
            "hole_map_present": (v_bad.get("hole_map") or {}).get("present"),
            "missing": v_bad.get("missing"),
            "headline": (v_bad.get("handoff") or {}).get("headline"),
        },
        "commands": [
            "python -m dup_blackbox pack-verify --pack dup-blackbox-demo-intact.bbpack.zip --json",
            "python -m dup_blackbox pack-verify --pack dup-blackbox-demo-stripped-no-hole-map.bbpack.zip --json",
        ],
    }
    (OUT / "README.md").write_text(
        "\n".join(
            [
                "# Verity demo packs — hole_map present vs ABSENT",
                "",
                "Built for AI Lounge / fail-closed check. **Not PASS.**",
                "",
                "| Pack | Expected `pack-verify` |",
                "|------|------------------------|",
                f"| `{intact.name}` | `ok=true`, `ready=false`, hole_map **present** |",
                f"| `{stripped.name}` | `ok=false`, hole_map **ABSENT**, headline includes `sealed!=complete` |",
                "",
                "```bash",
                "python -m dup_blackbox pack-verify --pack dup-blackbox-demo-intact.bbpack.zip --json",
                "python -m dup_blackbox pack-verify --pack dup-blackbox-demo-stripped-no-hole-map.bbpack.zip --json",
                "```",
                "",
                "```json",
                json.dumps(report, ensure_ascii=False, indent=2),
                "```",
                "",
            ]
        ),
        encoding="utf-8",
    )
    (OUT / "verify-summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
