"""Recipient honesty HTML — browser SHA-256 check only (not full pack verify).

Self-contained page embeds pack_manifest file digests. A recipient can drag
``.bbpack.zip`` members (or the zip itself when ``zip_sha256`` is known) and
compare hashes with Web Crypto — without Python / BlackBox installed.

Honesty limits (must stay visible in the page):
- Does NOT verify seal.json, hash-chain tip, or signatures in the browser.
- Does NOT emit PASS / score / authentic / ready=true.
- Matching hash = bytes equal the listed digest only.
"""

from __future__ import annotations

import html
import json
import zipfile
from pathlib import Path
from typing import Any

from dup_blackbox import __version__
from dup_blackbox.errors import BlackBoxError
from dup_blackbox.journal import sha256_hex
from dup_blackbox.pack import PACK_SCHEMA

SCHEMA = "dup.blackbox.recipient_html.v1"
HTML_NAME = "verify_offline.html"

HONESTY_BANNER = (
    "Browser SHA-256 check only — not full signature/policy verify, never PASS. "
    "Matching digests mean listed bytes matched — not authorship, not mission readiness, "
    "not soak. Prefer `blackbox pack-verify` / `blackbox verify` for seal+chain checks."
)


def build_recipient_payload_from_manifest(
    man: dict[str, Any],
    *,
    pack_path: str = "",
    zip_sha256: str | None = None,
) -> dict[str, Any]:
    if man.get("schema") != PACK_SCHEMA:
        raise BlackBoxError(f"refuse: unknown pack schema: {man.get('schema')!r}")
    files = man.get("files")
    if not isinstance(files, list) or not files:
        raise BlackBoxError("refuse: pack_manifest.files empty or invalid")
    entries: list[dict[str, Any]] = []
    for entry in files:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "")
        digest = str(entry.get("sha256") or "")
        if not name or not digest:
            continue
        if name == HTML_NAME:
            continue  # avoid self-hash theatre in the browser UI
        entries.append(
            {
                "name": name,
                "sha256": digest,
                "bytes": entry.get("bytes"),
            }
        )
    if not entries:
        raise BlackBoxError("refuse: no hashable files in pack_manifest")
    return {
        "schema": SCHEMA,
        "tool": "dup-blackbox",
        "tool_version": __version__,
        "pack": pack_path,
        "pack_schema": PACK_SCHEMA,
        "session_id": man.get("session_id"),
        "tip_hash": man.get("tip_hash"),
        "seal_sha256": man.get("seal_sha256"),
        "zip_sha256": zip_sha256,
        "ready": False,
        "files": entries,
        "proves": [
            "Browser can recompute SHA-256 of dropped bytes",
            "Listed file digests came from pack_manifest.json at export time",
        ],
        "does_not_prove": [
            "Seal / hash-chain / tip integrity (use blackbox pack-verify / verify)",
            "Authorship, authentic, PASS, soak, or mission readiness",
            "That the pack was not rebuilt with forged digests before export",
            "Live MCP replay or ProofPack sibling seal",
        ],
        "note": HONESTY_BANNER,
    }


def build_recipient_payload_from_zip(zip_path: Path) -> dict[str, Any]:
    zip_path = Path(zip_path).resolve()
    if not zip_path.is_file():
        raise BlackBoxError(f"pack zip missing: {zip_path}")
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
        if "pack_manifest.json" not in names:
            raise BlackBoxError("refuse: pack missing pack_manifest.json")
        try:
            man = json.loads(zf.read("pack_manifest.json").decode("utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BlackBoxError(f"unreadable pack_manifest.json: {exc}") from exc
    return build_recipient_payload_from_manifest(
        man,
        pack_path=str(zip_path),
        zip_sha256=sha256_hex(zip_path.read_bytes()),
    )


def render_recipient_html(payload: dict[str, Any]) -> str:
    data = {k: v for k, v in payload.items() if not str(k).startswith("_")}
    for bad in ("pass", "score", "score_percent", "grade", "authentic"):
        data.pop(bad, None)
    data["ready"] = False
    blob = json.dumps(data, ensure_ascii=False)
    blob_js = json.dumps(blob)
    title = html.escape(f"BlackBox recipient check — {data.get('pack', '')}")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{title}</title>
<style>
  :root {{
    --bg:#0f1419; --panel:#1a222c; --text:#e8eef4; --muted:#8b9bb0;
    --ok:#3ecf8e; --warn:#f0b429; --danger:#f07178; --line:#2c3a4a; --accent:#3d9cf0;
  }}
  * {{ box-sizing:border-box; }}
  body {{
    margin:0; font-family:"Segoe UI", system-ui, sans-serif; color:var(--text);
    background:radial-gradient(900px 420px at 8% -10%, #1a3050 0%, var(--bg) 55%);
    min-height:100vh; padding:1.25rem;
  }}
  main {{ max-width:760px; margin:0 auto; display:grid; gap:1rem; }}
  h1 {{ font-size:1.25rem; margin:0; }}
  .sub {{ color:var(--muted); font-size:0.92rem; line-height:1.45; }}
  .banner {{
    background:#3a3218; border:1px solid #6b5a22; color:#f5e6b8;
    border-radius:10px; padding:0.75rem 1rem; line-height:1.45;
  }}
  .panel {{
    background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:1rem;
  }}
  #drop {{
    border:2px dashed var(--line); border-radius:12px; padding:1.5rem; text-align:center;
    color:var(--muted); cursor:pointer;
  }}
  #drop.over {{ border-color:var(--accent); color:var(--text); }}
  #result {{ margin-top:0.75rem; font-weight:600; }}
  #result.ok {{ color:var(--ok); }}
  #result.bad {{ color:var(--danger); }}
  ul {{ margin:0.4rem 0 0; padding-left:1.2rem; color:var(--muted); }}
  li {{ margin:0.25rem 0; }}
  code {{ font-size:0.85rem; word-break:break-all; }}
  table {{ width:100%; border-collapse:collapse; font-size:0.85rem; }}
  th, td {{ text-align:left; padding:0.35rem 0.25rem; border-bottom:1px solid var(--line); }}
  th {{ color:var(--muted); font-weight:600; }}
</style>
</head>
<body>
<main>
  <header>
    <h1>DUP BlackBox — recipient hash check</h1>
    <p class="sub">Offline HTML from dup-blackbox {html.escape(str(data.get("tool_version") or ""))}.
      Drag a pack member (or the .bbpack.zip when zip digest is embedded) to compare
      SHA-256. This page does <strong>not</strong> verify seal/chain or signatures.</p>
  </header>
  <div class="banner" id="banner"></div>
  <section class="panel">
    <div class="sub">Pack: <code id="packPath"></code></div>
    <div class="sub">Session: <code id="sid"></code> · tip: <code id="tip"></code></div>
    <div class="sub">Expected zip SHA-256: <code id="zipExpected"></code></div>
    <div class="sub">ready=<span id="ready">false</span></div>
  </section>
  <section class="panel">
    <div id="drop" tabindex="0">Drop .bbpack.zip or a session file here (or click) — Web Crypto SHA-256</div>
    <input type="file" id="file" hidden/>
    <div id="result"></div>
    <div class="sub" id="actual"></div>
  </section>
  <section class="panel">
    <strong>Listed file digests (from pack_manifest)</strong>
    <table>
      <thead><tr><th>name</th><th>sha256</th><th>bytes</th></tr></thead>
      <tbody id="files"></tbody>
    </table>
  </section>
  <section class="panel">
    <strong>What this page claims to prove</strong>
    <ul id="proves"></ul>
  </section>
  <section class="panel">
    <strong>What it does <em>not</em> prove</strong>
    <ul id="dnp"></ul>
  </section>
</main>
<script>
const DATA = JSON.parse({blob_js});
function esc(s) {{
  return String(s ?? "").replace(/[&<>"']/g, c => ({{
    "&":"&amp;","<":"&lt;",">":"&gt;","\\"":"&quot;","'":"&#39;"
  }})[c]);
}}
document.getElementById("banner").textContent = DATA.note || "";
document.getElementById("packPath").textContent = DATA.pack || "";
document.getElementById("sid").textContent = DATA.session_id || "";
document.getElementById("tip").textContent = String(DATA.tip_hash || "").slice(0, 24);
document.getElementById("zipExpected").textContent = DATA.zip_sha256 || "(not embedded — drop individual files)";
document.getElementById("ready").textContent = "false";
function fillList(id, items) {{
  const ul = document.getElementById(id);
  ul.innerHTML = "";
  (items || []).forEach(it => {{
    const li = document.createElement("li");
    li.textContent = String(it);
    ul.appendChild(li);
  }});
  if (!(items || []).length) {{
    const li = document.createElement("li");
    li.textContent = "(none listed)";
    ul.appendChild(li);
  }}
}}
fillList("proves", DATA.proves);
fillList("dnp", DATA.does_not_prove);
const tb = document.getElementById("files");
(DATA.files || []).forEach(f => {{
  const tr = document.createElement("tr");
  tr.innerHTML = "<td><code>" + esc(f.name) + "</code></td><td><code>" +
    esc(f.sha256) + "</code></td><td>" + esc(f.bytes) + "</td>";
  tb.appendChild(tr);
}});

async function sha256Hex(buf) {{
  const dig = await crypto.subtle.digest("SHA-256", buf);
  return [...new Uint8Array(dig)].map(b => b.toString(16).padStart(2,"0")).join("");
}}
async function checkFile(file) {{
  const res = document.getElementById("result");
  const act = document.getElementById("actual");
  res.className = "";
  res.textContent = "Hashing…";
  act.textContent = "";
  const buf = await file.arrayBuffer();
  const hex = await sha256Hex(buf);
  act.innerHTML = "Actual: <code>" + esc(hex) + "</code> · name: <code>" + esc(file.name) + "</code>";
  const zipExp = (DATA.zip_sha256 || "").toLowerCase();
  const lower = file.name.toLowerCase();
  if (zipExp && (lower.endsWith(".bbpack.zip") || lower.endsWith(".zip"))) {{
    if (hex === zipExp) {{
      res.className = "ok";
      res.textContent = "Zip hash match — archive bytes equal export digest. Still not PASS / not seal verify.";
    }} else {{
      res.className = "bad";
      res.textContent = "Zip hash mismatch — archive bytes differ from export digest.";
    }}
    return;
  }}
  const files = DATA.files || [];
  const byName = files.find(f => f.name === file.name);
  const byHash = files.find(f => String(f.sha256 || "").toLowerCase() === hex);
  if (byName) {{
    const exp = String(byName.sha256 || "").toLowerCase();
    if (hex === exp) {{
      res.className = "ok";
      res.textContent = "File hash match for " + file.name + " — bytes equal listed digest. Still not PASS.";
    }} else {{
      res.className = "bad";
      res.textContent = "File hash mismatch for " + file.name + ".";
    }}
    return;
  }}
  if (byHash) {{
    res.className = "ok";
    res.textContent = "Hash matches listed member " + byHash.name + " (filename differed). Still not PASS.";
    return;
  }}
  res.className = "bad";
  res.textContent = "No matching digest in pack_manifest for this file.";
}}
const drop = document.getElementById("drop");
const input = document.getElementById("file");
drop.addEventListener("click", () => input.click());
drop.addEventListener("dragover", e => {{ e.preventDefault(); drop.classList.add("over"); }});
drop.addEventListener("dragleave", () => drop.classList.remove("over"));
drop.addEventListener("drop", e => {{
  e.preventDefault();
  drop.classList.remove("over");
  const f = e.dataTransfer.files && e.dataTransfer.files[0];
  if (f) checkFile(f);
}});
input.addEventListener("change", () => {{
  const f = input.files && input.files[0];
  if (f) checkFile(f);
}});
</script>
</body>
</html>
"""


def write_recipient_html(zip_path: Path, dest: Path) -> dict[str, Any]:
    """Write sibling recipient HTML for an existing .bbpack.zip."""
    payload = build_recipient_payload_from_zip(zip_path)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(render_recipient_html(payload), encoding="utf-8")
    return {
        "ok": True,
        "ready": False,
        "schema": SCHEMA,
        "written": str(dest),
        "pack": str(Path(zip_path).resolve()),
        "files": len(payload.get("files") or []),
        "zip_sha256": payload.get("zip_sha256"),
        "honesty": HONESTY_BANNER,
    }


def recipient_html_bytes_for_pack(
    man: dict[str, Any],
    *,
    pack_label: str = "",
) -> bytes:
    """HTML bytes to embed inside a pack zip (no zip_sha256 — zip not closed yet)."""
    payload = build_recipient_payload_from_manifest(
        man,
        pack_path=pack_label or "(inside .bbpack.zip)",
        zip_sha256=None,
    )
    return render_recipient_html(payload).encode("utf-8")
