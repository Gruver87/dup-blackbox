"""DUP BlackBox CLI."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dup_blackbox import __version__
from dup_blackbox.errors import BlackBoxError
from dup_blackbox.holes import build_hole_map
from dup_blackbox.journal import SessionJournal
from dup_blackbox.seal import seal_session, verify_session

DEFAULT_SESSIONS = Path.home() / ".dup-blackbox" / "sessions"


def _out(data: dict, *, as_json: bool) -> int:
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        for k, v in data.items():
            if k in {
                "proves",
                "does_not_prove",
                "still_attackable",
                "rails",
                "assets",
                "mismatches",
                "rows",
                "errors",
                "findings",
            }:
                continue
            print(f"{k}: {v}")
    return 0 if data.get("ok", True) is not False else 1


def cmd_init(args: argparse.Namespace) -> int:
    base = Path(args.dir) if args.dir else DEFAULT_SESSIONS
    journal = SessionJournal.create(base, label=args.label or "", agent=args.agent or "")
    return _out(
        {
            "ok": True,
            "session": str(journal.root),
            "session_id": journal.read_meta()["session_id"],
            "honesty": "Recording started — not PASS.",
        },
        as_json=args.json,
    )


def cmd_event(args: argparse.Namespace) -> int:
    from dup_blackbox.record import append_event

    journal = SessionJournal.open(Path(args.session))
    payload = json.loads(args.payload) if args.payload else {}
    digest_of = json.loads(args.digest_of) if args.digest_of else None
    return _out(
        append_event(journal, args.kind, payload=payload, digest_of=digest_of),
        as_json=args.json,
    )


def cmd_tool(args: argparse.Namespace) -> int:
    from dup_blackbox.record import record_tool

    journal = SessionJournal.open(Path(args.session))
    return _out(
        record_tool(
            journal,
            phase=args.phase,
            name=args.name,
            call_id=args.call_id or "",
            arguments=args.arguments or "{}",
            result=args.result or "{}",
            is_error=bool(args.is_error),
        ),
        as_json=args.json,
    )


def _pack_after_seal(journal: SessionJournal, args: argparse.Namespace, data: dict) -> None:
    """Optionally zip a just-sealed session. Mutates data in place."""
    if not bool(getattr(args, "pack", False)):
        return
    from dup_blackbox.pack import pack_session

    dest = (
        Path(args.pack_out)
        if getattr(args, "pack_out", "")
        else journal.root.parent / f"{journal.root.name}.bbpack.zip"
    )
    data["pack"] = pack_session(journal, dest)


def cmd_close(args: argparse.Namespace) -> int:
    journal = SessionJournal.open(Path(args.session))
    ev = journal.append("session.close", {"reason": args.reason or "operator"})
    meta = journal.read_meta()
    data: dict = {"ok": True, "seq": ev.seq, "ready": False}
    if bool(getattr(args, "seal", False)):
        seal = seal_session(
            journal, skip_proofpack=bool(getattr(args, "skip_proofpack", False))
        )
        data.update(
            {
                "status": "sealed",
                "seal_sha256": seal.get("seal_sha256"),
                "manifest": seal.get("manifest"),
                "exports": seal.get("exports"),
                "proofpack": seal.get("proofpack"),
                "honesty": "session.close + seal — seal ≠ PASS / ≠ authentic.",
            }
        )
        if bool(getattr(args, "reindex", False)):
            from dup_blackbox.index import upsert_session

            data["index"] = upsert_session(journal)
        _pack_after_seal(journal, args, data)
    else:
        if bool(getattr(args, "pack", False)):
            raise BlackBoxError("refuse: --pack requires --seal (pack needs a sealed session)")
        if meta.get("status") != "sealed":
            meta["status"] = "closed"
            journal.write_meta(meta)
        data["status"] = meta.get("status")
    return _out(data, as_json=args.json)


def cmd_holes(args: argparse.Namespace) -> int:
    from dup_blackbox.holes import write_holes

    journal = SessionJournal.open(Path(args.session))
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session) / ("hole_map.html" if fmt == "html" else "hole_map.json")
        )
        holes = write_holes(journal, dest, fmt=fmt)
        if args.json:
            print(json.dumps(holes, ensure_ascii=False, indent=2))
        else:
            print(
                f"ok: true  format: {holes.get('format')}  written: {holes.get('written')}  "
                f"residual={holes.get('residual_count')}  ready=false"
            )
            print(holes.get("honesty") or "")
        return 0

    holes = build_hole_map(journal)
    if args.json:
        print(json.dumps(holes, ensure_ascii=False, indent=2))
    else:
        print(f"residual_count: {holes['residual_count']}")
        print(f"rail_counts: {holes['rail_counts']}")
        print("proves:")
        for p in holes["proves"]:
            print(f"  + {p}")
        print("does_not_prove:")
        for p in holes["does_not_prove"]:
            print(f"  - {p}")
        print("still_attackable:")
        for r in holes["still_attackable"]:
            print(f"  ! [{r.get('severity')}] {r.get('id')}: {r.get('adversary_can')}")
        print(holes["honesty"])
    return 0


def cmd_seal(args: argparse.Namespace) -> int:
    journal = SessionJournal.open(Path(args.session))
    seal = seal_session(journal, skip_proofpack=bool(getattr(args, "skip_proofpack", False)))
    data: dict = {
        "ok": True,
        "seal_sha256": seal["seal_sha256"],
        "events": seal["events"],
        "residual_count": seal["residual_count"],
        "ready": False,
        "honesty": seal["honesty"],
        "path": str(journal.root / "seal.json"),
        "manifest": seal.get("manifest"),
        "exports": seal.get("exports"),
        "proofpack": seal.get("proofpack"),
    }
    if args.reindex:
        from dup_blackbox.index import upsert_session

        data["index"] = upsert_session(journal)
    _pack_after_seal(journal, args, data)
    return _out(data, as_json=args.json)


def cmd_report(args: argparse.Namespace) -> int:
    from dup_blackbox.report import build_report, write_report

    journal = SessionJournal.open(Path(args.session))
    fmt = "html" if args.html else "json"
    if args.out:
        data = write_report(journal, Path(args.out), fmt=fmt)
    elif args.html:
        dest = Path(args.session) / "report.html"
        data = write_report(journal, dest, fmt="html")
    else:
        data = build_report(journal)
    if args.json or (args.out and fmt == "json"):
        print(json.dumps(data, ensure_ascii=False, indent=2))
    elif args.html or (args.out and fmt == "html"):
        print(f"ok: true  path: {data.get('path')}  format: html  ready=false")
        print(data.get("honesty"))
    else:
        sess = data.get("session") or {}
        print(f"session: {sess.get('session_id')}  status={sess.get('status')}")
        print(f"events: {(data.get('chain') or {}).get('events')}  residual={(data.get('holes') or {}).get('residual_count')}")
        print(f"capture_gaps: {(data.get('readiness') or {}).get('capture_gaps')}  ready=false")
        print(f"kinds: {data.get('kinds')}")
        print(data.get("honesty"))
    return 0 if data.get("ok") else 1


def cmd_verify(args: argparse.Namespace) -> int:
    from dup_blackbox.seal import write_verify

    journal = SessionJournal.open(Path(args.session))
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session) / ("verify.html" if fmt == "html" else "verify.json")
        )
        result = write_verify(journal, dest, fmt=fmt)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(
                f"ok: {result.get('ok')}  format: {result.get('format')}  written: {result.get('written')}  "
                f"ready=false"
            )
            print(result.get("honesty") or "")
        return 0 if result.get("ok") else 1
    result = verify_session(journal)
    return _out(result, as_json=args.json)


def cmd_manifest(args: argparse.Namespace) -> int:
    from dup_blackbox.manifest import build_manifest, write_manifest

    journal = SessionJournal.open(Path(args.session))
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session) / ("manifest.html" if fmt == "html" else "manifest.json")
        )
        data = write_manifest(journal, dest, fmt=fmt)
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print(
                f"ok: true  format: {data.get('format')}  written: {data.get('written')}  "
                f"sealed: {data.get('sealed')}  ready=false"
            )
            print(data.get("honesty") or "")
        return 0 if data.get("ok") else 1

    data = build_manifest(journal)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        sess = data.get("session") or {}
        chain = data.get("chain") or {}
        print(f"schema: {data.get('schema')}  ready=false")
        print(f"session: {sess.get('session_id')}  status={sess.get('status')}")
        print(f"chain_ok: {chain.get('ok')}  events: {chain.get('events')}  sealed: {data.get('sealed')}")
        for f in data.get("files") or []:
            if f.get("present"):
                print(f"  {f.get('name')}: {f.get('bytes')} B  {str(f.get('sha256') or '')[:16]}…")
            else:
                print(f"  {f.get('name')}: absent")
        print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_timeline(args: argparse.Namespace) -> int:
    from dup_blackbox.timeline import build_timeline, write_timeline

    journal = SessionJournal.open(Path(args.session))
    kind = str(getattr(args, "kind", "") or "")
    limit = int(getattr(args, "limit", 0) or 0)
    since_seq = int(getattr(args, "since_seq", 0) or 0)
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session) / ("timeline.html" if fmt == "html" else "timeline.json")
        )
        data = write_timeline(
            journal,
            dest,
            fmt=fmt,
            kind=kind,
            limit=limit,
            since_seq=since_seq,
        )
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print(
                f"ok: true  format: {data.get('format')}  written: {data.get('written')}  "
                f"returned: {data.get('returned')}  ready=false"
            )
            print(data.get("honesty") or "")
        return 0 if data.get("ok") else 1

    data = build_timeline(
        journal,
        kind=kind,
        limit=limit,
        since_seq=since_seq,
        hash_chars=0 if args.json else 16,
    )
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(
            f"events: {data.get('returned')}/{data.get('matched')} matched  "
            f"total={data.get('total_events')}  ready=false"
        )
        for r in data.get("events") or []:
            print(f"{r['seq']:4d}  {r['kind']:<22}  {r['event_hash']}…")
        print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_watch(args: argparse.Namespace) -> int:
    from dup_blackbox.errors import BlackBoxError
    from dup_blackbox.watch import require_finite_watch_write, watch_session, write_watch_snapshot

    journal = SessionJournal.open(Path(args.session))
    want_write = bool(getattr(args, "out", "") or getattr(args, "html", False))
    if want_write:
        try:
            require_finite_watch_write(
                once=bool(args.once),
                max_events=int(args.max_events or 0),
            )
        except BlackBoxError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        fmt = "html" if bool(getattr(args, "html", False)) else "json"
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session) / ("watch.html" if fmt == "html" else "watch.json")
        )
        # Finite export always uses once semantics (max_events still caps).
        data = write_watch_snapshot(
            journal,
            dest,
            fmt=fmt,
            kind=str(getattr(args, "kind", "") or ""),
            since_seq=int(getattr(args, "since_seq", 0) or 0),
            max_events=int(args.max_events or 0),
        )
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print(
                f"ok: true  format: {data.get('format')}  written: {data.get('written')}  "
                f"emitted: {data.get('emitted')}  ready=false"
            )
            print(data.get("honesty") or "")
        return 0 if data.get("ok") else 1

    count = 0
    try:
        for ev in watch_session(
            journal,
            poll_sec=float(args.poll),
            max_events=int(args.max_events or 0),
            once=bool(args.once),
            kind=str(getattr(args, "kind", "") or ""),
            since_seq=int(getattr(args, "since_seq", 0) or 0),
        ):
            count += 1
            if args.json:
                print(json.dumps(ev, ensure_ascii=False))
            else:
                print(f"{ev.get('seq'):>4}  {ev.get('kind'):<22}  {str(ev.get('event_hash') or '')[:16]}…")
    except KeyboardInterrupt:
        pass
    if args.json:
        print(json.dumps({"ok": True, "ready": False, "emitted": count, "honesty": "watch ended"}, ensure_ascii=False))
    else:
        print(f"emitted: {count}  ready=false")
    return 0


def cmd_tools(args: argparse.Namespace) -> int:
    from dup_blackbox.tools_catalog import build_tools_catalog, write_tools_catalog

    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path.cwd() / ("tools.html" if fmt == "html" else "tools.json")
        )
        data = write_tools_catalog(dest, fmt=fmt)
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print(
                f"ok: true  format: {data.get('format')}  written: {data.get('written')}  "
                f"count: {data.get('count')}  ready=false"
            )
            print(data.get("honesty") or "")
        return 0

    data = build_tools_catalog()
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(f"version: {data.get('version')}  tools: {data.get('count')}  ready=false")
        for t in data.get("tools") or []:
            print(f"  - {t['name']}")
        print(data["honesty"])
    return 0


def cmd_policy(args: argparse.Namespace) -> int:
    """Validate / resolve structured soft-policy file or named profile."""
    from dup_blackbox.policy import POLICY_PROFILES, resolve_runtime_policy, write_policy_report

    try:
        limiter, deny, spec = resolve_runtime_policy(
            profile=str(args.profile or "default"),
            policy_file=Path(args.file) if args.file else None,
            rate_limit=int(args.rate_limit),
            rate_window=float(args.rate_window),
            deny_tools=args.deny_tool or [],
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        err = {"ok": False, "ready": False, "error": str(exc), "honesty": "policy validate failed (≠ PASS)"}
        if args.json:
            print(json.dumps(err, ensure_ascii=False, indent=2))
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    data = {
        "ok": True,
        "ready": False,
        **spec.to_public(),
        "limiter": None
        if limiter is None
        else {"max_calls": limiter.max_calls, "window_sec": limiter.window_sec},
        "deny_patterns": list(deny.patterns),
        "known_profiles": sorted(POLICY_PROFILES.keys()),
        "honesty": (
            "Resolved soft policy for inspection only — policy.refuse, never hard ban / never PASS."
        ),
    }
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path.cwd() / ("policy.html" if fmt == "html" else "policy.json")
        )
        data = write_policy_report(data, dest, fmt=fmt)
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print(
                f"ok: true  format: {data.get('format')}  written: {data.get('written')}  "
                f"profile: {data.get('profile')}  ready=false"
            )
            print(data.get("honesty") or "")
        return 0

    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(f"ok: true  ready=false  schema={data['schema']}")
        print(f"source: {spec.source}")
        print(f"profile: {spec.profile}")
        if limiter is None:
            print("limiter: off")
        else:
            print(f"limiter: {limiter.max_calls}/{limiter.window_sec}s")
        print(f"deny_tools: {len(deny.patterns)}")
        for pat in deny.patterns:
            print(f"  - {pat}")
        print(data["honesty"])
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    from dup_blackbox.doctor import run_doctor, write_doctor

    root = Path(args.dir) if getattr(args, "dir", "") else DEFAULT_SESSIONS
    deep = bool(getattr(args, "deep", False))
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else root / ("doctor.html" if fmt == "html" else "doctor.json")
        )
        data = write_doctor(root, dest, fmt=fmt, deep=deep)
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print(
                f"ok: {data.get('ok')}  format: {data.get('format')}  written: {data.get('written')}  "
                f"ready=false"
            )
            print(data.get("honesty") or "")
        return 0 if data.get("ok") else 1

    data = run_doctor(sessions_root=root, deep=deep)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0 if data.get("ok") else 1
    print(f"version: {data.get('version')}")
    print(f"default_sessions: {data.get('default_sessions')}")
    print(f"tools: {data.get('tools')}")
    print("ready: false")
    if data.get("deep"):
        d = data["deep"]
        print(
            f"deep: sessions={d.get('sessions')} sealed={d.get('sealed')} "
            f"recording={d.get('recording')} events={d.get('events')} "
            f"notes={d.get('notes')} gaps={d.get('gaps')} claims={d.get('claims')} "
            f"broken={len(d.get('broken_chains') or [])} "
            f"index_present={d.get('index_present')}"
        )
        for row in (d.get("broken_chains") or [])[:20]:
            print(f"  broken: {row.get('path')}: {row.get('error')}")
    print(data.get("honesty"))
    return 0 if data.get("ok") else 1


def cmd_health(args: argparse.Namespace) -> int:
    from dup_blackbox.doctor import run_health, write_health

    root = Path(args.dir) if getattr(args, "dir", "") else DEFAULT_SESSIONS
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else root / ("health.html" if fmt == "html" else "health.json")
        )
        data = write_health(root, dest, fmt=fmt)
        return _out(data, as_json=args.json)
    return _out(run_health(sessions_root=root), as_json=args.json)


def cmd_ui(args: argparse.Namespace) -> int:
    from dup_blackbox.dashboard.server import serve

    return serve(host=args.host, port=args.port, sessions_root=Path(args.dir) if args.dir else DEFAULT_SESSIONS)


def cmd_proofpack(args: argparse.Namespace) -> int:
    from dup_blackbox.proofpack_bridge import seal_session_with_proofpack, write_proofpack_report

    journal = SessionJournal.open(Path(args.session))
    note = seal_session_with_proofpack(journal, dry_run=bool(args.dry_run))
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session)
            / ("proofpack_bridge.html" if fmt == "html" else "proofpack_bridge.json")
        )
        note = write_proofpack_report(note, dest, fmt=fmt)
    return _out(note, as_json=args.json)


def cmd_claim(args: argparse.Namespace) -> int:
    from dup_blackbox.claims import assert_claim

    journal = SessionJournal.open(Path(args.session))
    return _out(assert_claim(journal, args.text), as_json=args.json)


def cmd_claims(args: argparse.Namespace) -> int:
    from dup_blackbox.claims import list_claims, write_claims

    journal = SessionJournal.open(Path(args.session))
    limit = int(getattr(args, "limit", 0) or 0)
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session) / ("claims.html" if fmt == "html" else "claims.json")
        )
        data = write_claims(journal, dest, fmt=fmt, limit=limit)
        if args.json:
            return _out(data, as_json=True)
        print(data.get("honesty") or "")
        print(f"written: {data.get('written')}")
        return 0 if data.get("ok") else 1
    data = list_claims(journal, limit=limit)
    if args.json:
        return _out(data, as_json=True)
    print(f"claims: returned={data.get('returned')} matched={data.get('matched')}")
    for c in data.get("claims") or []:
        print(f"  #{c.get('seq')}  {c.get('text')}")
    print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_pairs(args: argparse.Namespace) -> int:
    from dup_blackbox.pairs import build_pairs, write_pairs

    journal = SessionJournal.open(Path(args.session))
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session) / ("pairs.html" if fmt == "html" else "pairs.json")
        )
        data = write_pairs(journal, dest, fmt=fmt)
        if args.json:
            return _out(data, as_json=True)
        print(data.get("honesty") or "")
        print(f"written: {data.get('written')}")
        return 0 if data.get("ok") else 1
    data = build_pairs(journal)
    if args.json:
        return _out(data, as_json=True)
    print(
        f"pairs: paired={data.get('paired')} unmatched_calls={data.get('unmatched_calls')} "
        f"orphan_results={data.get('orphan_results')} calls={data.get('calls')} "
        f"results={data.get('results')}"
    )
    for row in (data.get("unmatched") or [])[:20]:
        print(f"  unmatched  {row.get('call_id')}  {row.get('name')}  seq={row.get('seq')}")
    for row in (data.get("orphans") or [])[:20]:
        print(f"  orphan     {row.get('call_id')}  {row.get('name')}  seq={row.get('seq')}")
    print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_failures(args: argparse.Namespace) -> int:
    from dup_blackbox.failures import build_failures, write_failures

    journal = SessionJournal.open(Path(args.session))
    limit = int(getattr(args, "limit", 0) or 0)
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session) / ("failures.html" if fmt == "html" else "failures.json")
        )
        data = write_failures(journal, dest, fmt=fmt, limit=limit)
        if args.json:
            return _out(data, as_json=True)
        print(data.get("honesty") or "")
        print(f"written: {data.get('written')}")
        return 0 if data.get("ok") else 1
    data = build_failures(journal, limit=limit)
    if args.json:
        return _out(data, as_json=True)
    print(
        f"failures: matched={data.get('matched')} tool_errors={data.get('tool_errors')} "
        f"kind_errors={data.get('kind_errors')} returned={data.get('returned')}"
    )
    for row in (data.get("failures") or [])[:20]:
        print(
            f"  {row.get('seq')}  {row.get('source')}  {row.get('kind')}  "
            f"{row.get('name')}  call_id={row.get('call_id')}"
        )
    print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_invoked(args: argparse.Namespace) -> int:
    from dup_blackbox.invoked import build_invoked, write_invoked

    journal = SessionJournal.open(Path(args.session))
    limit = int(getattr(args, "limit", 0) or 0)
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session) / ("invoked.html" if fmt == "html" else "invoked.json")
        )
        data = write_invoked(journal, dest, fmt=fmt, limit=limit)
        if args.json:
            return _out(data, as_json=True)
        print(data.get("honesty") or "")
        print(f"written: {data.get('written')}")
        return 0 if data.get("ok") else 1
    data = build_invoked(journal, limit=limit)
    if args.json:
        return _out(data, as_json=True)
    print(
        f"invoked: distinct={data.get('distinct_tools')} "
        f"tool_events={data.get('total_tool_events')} "
        f"unnamed_calls={data.get('unnamed_calls')} returned={data.get('returned')}"
    )
    for row in (data.get("invoked") or [])[:20]:
        print(
            f"  {row.get('name')}  calls={row.get('calls')} results={row.get('results')} "
            f"errors={row.get('errors')}"
        )
    print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_tags(args: argparse.Namespace) -> int:
    from dup_blackbox.tags import build_tags, write_tags

    journal = SessionJournal.open(Path(args.session))
    limit = int(getattr(args, "limit", 0) or 0)
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session) / ("tags.html" if fmt == "html" else "tags.json")
        )
        data = write_tags(journal, dest, fmt=fmt, limit=limit)
        if args.json:
            return _out(data, as_json=True)
        print(data.get("honesty") or "")
        print(f"written: {data.get('written')}")
        return 0 if data.get("ok") else 1
    data = build_tags(journal, limit=limit)
    if args.json:
        return _out(data, as_json=True)
    print(
        f"tags: notes={data.get('notes')} distinct={data.get('distinct_tags')} "
        f"tagged={data.get('tagged')} untagged={data.get('untagged')} "
        f"returned={data.get('returned')}"
    )
    for row in (data.get("tags") or [])[:20]:
        print(f"  {row.get('tag')}  count={row.get('count')}")
    print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_span(args: argparse.Namespace) -> int:
    from dup_blackbox.span import build_span, write_span

    journal = SessionJournal.open(Path(args.session))
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session) / ("span.html" if fmt == "html" else "span.json")
        )
        data = write_span(journal, dest, fmt=fmt)
        if args.json:
            return _out(data, as_json=True)
        print(data.get("honesty") or "")
        print(f"written: {data.get('written')}")
        return 0 if data.get("ok") else 1
    data = build_span(journal)
    if args.json:
        return _out(data, as_json=True)
    first = data.get("first") or {}
    last = data.get("last") or {}
    print(
        f"span: events={data.get('events')} duration_sec={data.get('duration_sec')} "
        f"empty={data.get('empty')}"
    )
    if first:
        print(f"  first  seq={first.get('seq')}  kind={first.get('kind')}  ts={first.get('ts')}")
    if last:
        print(f"  last   seq={last.get('seq')}  kind={last.get('kind')}  ts={last.get('ts')}")
    print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_find(args: argparse.Namespace) -> int:
    from dup_blackbox.find import FindError, build_find, write_find

    journal = SessionJournal.open(Path(args.session))
    call_id = str(getattr(args, "call_id", "") or "")
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    try:
        if getattr(args, "out", "") or bool(getattr(args, "html", False)):
            dest = (
                Path(args.out)
                if getattr(args, "out", "")
                else Path(args.session) / ("find.html" if fmt == "html" else "find.json")
            )
            data = write_find(journal, dest, call_id, fmt=fmt)
            if args.json:
                return _out(data, as_json=True)
            print(data.get("honesty") or "")
            print(f"written: {data.get('written')}")
            return 0 if data.get("ok") else 1
        data = build_find(journal, call_id)
    except FindError as exc:
        if args.json:
            return _out({"ok": False, "ready": False, "error": str(exc)}, as_json=True)
        print(str(exc))
        return 1
    if args.json:
        return _out(data, as_json=True)
    print(
        f"find: call_id={data.get('call_id')} pair_status={data.get('pair_status')} "
        f"matched={data.get('matched')} calls={data.get('calls')} "
        f"results={data.get('results')} errors={data.get('errors')}"
    )
    for row in (data.get("events") or [])[:20]:
        print(
            f"  {row.get('seq')}  {row.get('kind')}  {row.get('name')}  "
            f"is_error={row.get('is_error')}"
        )
    print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_dupes(args: argparse.Namespace) -> int:
    from dup_blackbox.dupes import build_dupes, write_dupes

    journal = SessionJournal.open(Path(args.session))
    limit = int(getattr(args, "limit", 0) or 0)
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session) / ("dupes.html" if fmt == "html" else "dupes.json")
        )
        data = write_dupes(journal, dest, fmt=fmt, limit=limit)
        if args.json:
            return _out(data, as_json=True)
        print(data.get("honesty") or "")
        print(f"written: {data.get('written')}")
        return 0 if data.get("ok") else 1
    data = build_dupes(journal, limit=limit)
    if args.json:
        return _out(data, as_json=True)
    print(f"dupes: matched={data.get('matched')} returned={data.get('returned')}")
    for row in (data.get("dupes") or [])[:20]:
        print(
            f"  {row.get('call_id')}  {row.get('name')}  "
            f"calls={row.get('call_count')} results={row.get('result_count')}"
        )
    print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_latency(args: argparse.Namespace) -> int:
    from dup_blackbox.latency import build_latency, write_latency

    journal = SessionJournal.open(Path(args.session))
    limit = int(getattr(args, "limit", 0) or 0)
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session) / ("latency.html" if fmt == "html" else "latency.json")
        )
        data = write_latency(journal, dest, fmt=fmt, limit=limit)
        if args.json:
            return _out(data, as_json=True)
        print(data.get("honesty") or "")
        print(f"written: {data.get('written')}")
        return 0 if data.get("ok") else 1
    data = build_latency(journal, limit=limit)
    if args.json:
        return _out(data, as_json=True)
    summary = data.get("summary") or {}
    print(
        f"latency: matched={data.get('matched')} median={summary.get('median_sec')} "
        f"mean={summary.get('mean_sec')} max={summary.get('max_sec')} "
        f"min={summary.get('min_sec')}"
    )
    for row in (data.get("latencies") or [])[:20]:
        print(
            f"  {row.get('call_id')}  {row.get('name')}  "
            f"duration_sec={row.get('duration_sec')}  is_error={row.get('is_error')}"
        )
    print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_search(args: argparse.Namespace) -> int:
    from dup_blackbox.search import SearchError, build_search, write_search

    journal = SessionJournal.open(Path(args.session))
    query = str(getattr(args, "query", "") or "")
    kind = str(getattr(args, "kind", "") or "")
    limit = int(getattr(args, "limit", 50) or 50)
    case_sensitive = bool(getattr(args, "case_sensitive", False))
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    try:
        if getattr(args, "out", "") or bool(getattr(args, "html", False)):
            dest = (
                Path(args.out)
                if getattr(args, "out", "")
                else Path(args.session) / ("search.html" if fmt == "html" else "search.json")
            )
            data = write_search(
                journal,
                dest,
                query,
                fmt=fmt,
                kind=kind,
                limit=limit,
                case_sensitive=case_sensitive,
            )
            if args.json:
                return _out(data, as_json=True)
            print(data.get("honesty") or "")
            print(f"written: {data.get('written')}")
            return 0 if data.get("ok") else 1
        data = build_search(
            journal, query, kind=kind, limit=limit, case_sensitive=case_sensitive
        )
    except SearchError as exc:
        if args.json:
            return _out({"ok": False, "ready": False, "error": str(exc)}, as_json=True)
        print(str(exc))
        return 1
    if args.json:
        return _out(data, as_json=True)
    print(
        f"search: query={data.get('query')!r} matched={data.get('matched')} "
        f"returned={data.get('returned')} scanned={data.get('scanned')}"
    )
    for row in (data.get("hits") or [])[:20]:
        print(
            f"  {row.get('seq')}  {row.get('kind')}  where={','.join(row.get('where') or [])}"
        )
    print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_recent(args: argparse.Namespace) -> int:
    from dup_blackbox.recent import build_recent, write_recent

    journal = SessionJournal.open(Path(args.session))
    limit = int(getattr(args, "limit", 0) or 20)
    kind = str(getattr(args, "kind", "") or "")
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session) / ("recent.html" if fmt == "html" else "recent.json")
        )
        data = write_recent(journal, dest, fmt=fmt, limit=limit, kind=kind)
        if args.json:
            return _out(data, as_json=True)
        print(data.get("honesty") or "")
        print(f"written: {data.get('written')}")
        return 0 if data.get("ok") else 1
    data = build_recent(journal, limit=limit, kind=kind)
    if args.json:
        return _out(data, as_json=True)
    print(
        f"recent: returned={data.get('returned')} matched={data.get('matched')} "
        f"total={data.get('total_events')} limit={limit}"
    )
    for r in data.get("events") or []:
        print(f"  #{r.get('seq')}  {r.get('kind')}  {str(r.get('event_hash') or '')[:16]}")
    print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_kinds(args: argparse.Namespace) -> int:
    from dup_blackbox.kinds import build_kinds, write_kinds

    journal = SessionJournal.open(Path(args.session))
    limit = int(getattr(args, "limit", 0) or 0)
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session) / ("kinds.html" if fmt == "html" else "kinds.json")
        )
        data = write_kinds(journal, dest, fmt=fmt, limit=limit)
        if args.json:
            return _out(data, as_json=True)
        print(data.get("honesty") or "")
        print(f"written: {data.get('written')}")
        return 0 if data.get("ok") else 1
    data = build_kinds(journal, limit=limit)
    if args.json:
        return _out(data, as_json=True)
    print(
        f"kinds: total={data.get('total_events')} distinct={data.get('distinct_kinds')} "
        f"returned={data.get('returned')}"
    )
    for row in data.get("kinds") or []:
        print(f"  {row.get('count'):>5}  {row.get('kind')}")
    print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_summary(args: argparse.Namespace) -> int:
    from dup_blackbox.summary import build_summary, write_summary

    journal = SessionJournal.open(Path(args.session))
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session) / ("summary.html" if fmt == "html" else "summary.json")
        )
        data = write_summary(journal, dest, fmt=fmt)
        if args.json:
            return _out(data, as_json=True)
        print(data.get("honesty") or "")
        print(f"written: {data.get('written')}")
        return 0 if data.get("ok") else 1
    data = build_summary(journal)
    if args.json:
        return _out(data, as_json=True)
    counts = data.get("counts") or {}
    print(
        f"summary: status={data.get('status')} sealed={data.get('sealed')} "
        f"verify_ok={data.get('verify_ok')} events={counts.get('events')} "
        f"notes={counts.get('notes')} gaps={counts.get('gaps')} claims={counts.get('claims')}"
    )
    print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_exports(args: argparse.Namespace) -> int:
    from dup_blackbox.exports_index import write_session_exports_index

    journal = SessionJournal.open(Path(args.session))
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    dest = (
        Path(args.out)
        if getattr(args, "out", "")
        else Path(args.session) / ("exports_index.html" if fmt == "html" else "exports_index.json")
    )
    data = write_session_exports_index(journal, dest, fmt=fmt)
    if args.json:
        return _out(data, as_json=True)
    print(data.get("honesty") or "")
    print(f"written: {data.get('written')}  files={data.get('file_count')}")
    return 0 if data.get("ok") else 1


def cmd_readiness(args: argparse.Namespace) -> int:
    from dup_blackbox.claims import evaluate_readiness, write_readiness

    journal = SessionJournal.open(Path(args.session))
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session) / ("readiness.html" if fmt == "html" else "readiness.json")
        )
        data = write_readiness(journal, dest, fmt=fmt)
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print(
                f"ok: true  format: {data.get('format')}  written: {data.get('written')}  "
                f"ready=false  sealed={data.get('sealed')}  verify_ok={data.get('verify_ok')}"
            )
            print(data.get("honesty") or "")
        return 0 if data.get("ok") else 1
    return _out(evaluate_readiness(journal), as_json=args.json)


def cmd_session_delete(args: argparse.Namespace) -> int:
    from dup_blackbox.errors import BlackBoxError, SessionError
    from dup_blackbox.sessions import delete_session

    root = Path(args.dir) if args.dir else DEFAULT_SESSIONS
    try:
        data = delete_session(
            Path(args.session),
            root,
            confirm=bool(args.confirm),
        )
    except (BlackBoxError, SessionError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(
            f"ok: true  deleted: {data.get('deleted')}  "
            f"session_id: {data.get('session_id')}  ready=false"
        )
        print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_sessions(args: argparse.Namespace) -> int:
    from dup_blackbox.sessions import list_sessions, write_sessions

    root = Path(args.dir) if args.dir else DEFAULT_SESSIONS
    status = str(getattr(args, "status", "") or "")
    limit = int(getattr(args, "limit", 0) or 0)
    deep = bool(getattr(args, "deep", False))
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else root / ("sessions.html" if fmt == "html" else "sessions.json")
        )
        data = write_sessions(root, dest, fmt=fmt, status=status, limit=limit, deep=deep)
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print(
                f"ok: true  format: {data.get('format')}  written: {data.get('written')}  "
                f"count: {data.get('count')}  ready=false"
            )
            print(data.get("honesty") or "")
        return 0 if data.get("ok") else 1

    data = list_sessions(root, status=status, limit=limit, deep=deep)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(f"root: {data.get('root')}  count: {data.get('count')}  ready=false")
        for s in data.get("sessions") or []:
            line = (
                f"  {s.get('session_id')}  status={s.get('status')}  "
                f"sealed={s.get('sealed')}  label={s.get('label') or '-'}"
            )
            if s.get("events") is not None:
                line += f"  events={s.get('events')}  notes={s.get('notes')}  gaps={s.get('gaps')}"
            if s.get("chain_ok") is False:
                line += f"  chain_ok=false  err={s.get('chain_error')}"
            print(line)
        for err in data.get("errors") or []:
            print(f"  ERROR {err.get('path')}: {err.get('error')}")
        print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_cassette_export(args: argparse.Namespace) -> int:
    from dup_blackbox.cassette import export_cassette

    journal = SessionJournal.open(Path(args.session))
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", ""):
        dest = Path(args.out)
    else:
        dest = Path(args.session) / ("cassette.html" if fmt == "html" else "cassette.json")
    data = export_cassette(journal, dest, fmt=fmt)
    return _out(data, as_json=args.json)


def cmd_cassette_import(args: argparse.Namespace) -> int:
    from dup_blackbox.cassette import import_cassette

    dest_root = Path(args.dir) if args.dir else DEFAULT_SESSIONS
    journal = import_cassette(Path(args.cassette), dest_root)
    return _out(
        {
            "ok": True,
            "session": str(journal.root),
            "session_id": journal.read_meta().get("session_id"),
            "ready": False,
            "honesty": "Imported for inspection — not live MCP replay / not PASS.",
        },
        as_json=args.json,
    )


def cmd_diff(args: argparse.Namespace) -> int:
    from dup_blackbox.replay_diff import diff_sessions, write_diff

    left = SessionJournal.open(Path(args.left))
    right = SessionJournal.open(Path(args.right))
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else left.root / ("replay_diff.html" if fmt == "html" else "replay_diff.json")
        )
        result = write_diff(left, right, dest, fmt=fmt)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(
                f"ok: true  format: {result.get('format')}  written: {result.get('written')}  "
                f"identical: {result.get('identical')}  ready=false"
            )
            print(result.get("honesty") or "")
        return 0 if result.get("ok") else 1

    result = diff_sessions(left, right)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"identical: {result['identical']}")
        print(f"left:  {result['left']['session_id']} residual={result['left']['residual_count']}")
        print(f"right: {result['right']['session_id']} residual={result['right']['residual_count']}")
        tools = result["tools"]
        print(f"tools only_left={len(tools['only_left'])} only_right={len(tools['only_right'])} "
              f"digest_mismatches={len(tools['digest_mismatches'])}")
        print(f"kinds sequence_equal={result['kinds']['sequence_equal']}")
        print(result["honesty"])
    return 0 if result.get("ok") else 1


def cmd_lint(args: argparse.Namespace) -> int:
    from dup_blackbox.honesty_lint import lint_paths, lint_text, write_lint_report

    if args.text:
        findings = lint_text(args.text, source="<cli>")
        data = {
            "schema": "dup.blackbox.lint/1",
            "ok": len(findings) == 0,
            "ready": False,
            "scanned": 1,
            "findings": findings,
            "honesty": "Inline text lint — ok≠PASS.",
        }
    else:
        paths = [Path(p) for p in (args.paths or ["."])]
        data = lint_paths(paths)

    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path.cwd() / ("lint.html" if fmt == "html" else "lint.json")
        )
        data = write_lint_report(data, dest, fmt=fmt)
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print(
                f"ok: {data.get('ok')}  format: {data.get('format')}  written: {data.get('written')}  "
                f"findings: {len(data.get('findings') or [])}  ready=false"
            )
            print(data.get("honesty") or "")
        return 0 if data.get("ok") else 1

    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(f"ok: {data['ok']}  scanned: {data.get('scanned')}  findings: {len(data['findings'])}")
        for f in data["findings"][:50]:
            print(f"  {f['path']}:{f['line']} [{f['rule']}] {f['snippet']}")
        print(data["honesty"])
    return 0 if data.get("ok") else 1


def cmd_redact(args: argparse.Namespace) -> int:
    from dup_blackbox.redact import preview_redact, write_redact_report

    json_in = (getattr(args, "json_in", "") or "").strip()
    file_path = (getattr(args, "file", "") or "").strip()
    if bool(json_in) == bool(file_path):
        raise BlackBoxError("refuse: redact requires exactly one of --json-in or --file")
    if file_path:
        raw = Path(file_path).read_text(encoding="utf-8")
        try:
            value = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise BlackBoxError(f"refuse: invalid JSON file: {exc}") from exc
    else:
        try:
            value = json.loads(json_in)
        except json.JSONDecodeError as exc:
            raise BlackBoxError(f"refuse: invalid --json-in: {exc}") from exc
    data = preview_redact(value)
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path.cwd() / ("redact.html" if fmt == "html" else "redact.json")
        )
        data = write_redact_report(data, dest, fmt=fmt)
    return _out(data, as_json=args.json)


def cmd_note(args: argparse.Namespace) -> int:
    from dup_blackbox.notes import append_note

    journal = SessionJournal.open(Path(args.session))
    return _out(append_note(journal, args.text or "", tag=args.tag or ""), as_json=args.json)


def cmd_notes(args: argparse.Namespace) -> int:
    from dup_blackbox.notes import list_notes, write_notes

    journal = SessionJournal.open(Path(args.session))
    tag = str(getattr(args, "tag", "") or "")
    limit = int(getattr(args, "limit", 0) or 0)
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session) / ("notes.html" if fmt == "html" else "notes.json")
        )
        data = write_notes(journal, dest, fmt=fmt, tag=tag, limit=limit)
        if args.json:
            return _out(data, as_json=True)
        print(data.get("honesty") or "")
        print(f"written: {data.get('written')}")
        return 0 if data.get("ok") else 1
    data = list_notes(journal, tag=tag, limit=limit)
    if args.json:
        return _out(data, as_json=True)
    print(f"notes: returned={data.get('returned')} matched={data.get('matched')}")
    for n in data.get("notes") or []:
        tag_bit = f" [{n.get('tag')}]" if n.get("tag") else ""
        print(f"  #{n.get('seq')}{tag_bit}  {n.get('text')}")
    print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_gap(args: argparse.Namespace) -> int:
    journal = SessionJournal.open(Path(args.session))
    reason = (args.reason or "").strip()
    if not reason:
        raise BlackBoxError("refuse: capture.gap requires --reason")
    payload = {
        "reason": reason,
        "note": args.note or "",
        "ready": False,
        "honesty": "capture.gap records an unobserved interval — contradicts continuity, never PASS.",
    }
    ev = journal.append("capture.gap", payload)
    return _out(
        {
            "ok": True,
            "seq": ev.seq,
            "event_hash": ev.event_hash,
            "kind": "capture.gap",
            "ready": False,
            "honesty": payload["honesty"],
        },
        as_json=args.json,
    )


def cmd_gaps(args: argparse.Namespace) -> int:
    from dup_blackbox.gaps import list_gaps, write_gaps

    journal = SessionJournal.open(Path(args.session))
    limit = int(getattr(args, "limit", 0) or 0)
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else Path(args.session) / ("gaps.html" if fmt == "html" else "gaps.json")
        )
        data = write_gaps(journal, dest, fmt=fmt, limit=limit)
        if args.json:
            return _out(data, as_json=True)
        print(data.get("honesty") or "")
        print(f"written: {data.get('written')}")
        return 0 if data.get("ok") else 1
    data = list_gaps(journal, limit=limit)
    if args.json:
        return _out(data, as_json=True)
    print(f"gaps: returned={data.get('returned')} matched={data.get('matched')}")
    for g in data.get("gaps") or []:
        print(f"  #{g.get('seq')}  {g.get('reason')}")
    print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_pack(args: argparse.Namespace) -> int:
    from dup_blackbox.pack import pack_session

    journal = SessionJournal.open(Path(args.session))
    dest = Path(args.out) if args.out else Path(args.session).resolve().parent / f"{journal.root.name}.bbpack.zip"
    return _out(pack_session(journal, dest), as_json=args.json)


def cmd_pack_html(args: argparse.Namespace) -> int:
    from dup_blackbox.pack_html import write_recipient_html

    pack = Path(args.pack)
    dest = (
        Path(args.out)
        if getattr(args, "out", "")
        else pack.parent / (pack.name + ".verify_offline.html")
    )
    data = write_recipient_html(pack, dest)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(
            f"ok: {data.get('ok')}  written: {data.get('written')}  "
            f"files: {data.get('files')}  ready=false"
        )
        print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_release_honesty(args: argparse.Namespace) -> int:
    from dup_blackbox.release_honesty import write_release_honesty_bundle

    dist = Path(args.dist)
    out = Path(args.out) if args.out else Path("release_honesty")
    pred, stmt = write_release_honesty_bundle(dist, out)
    data = {
        "ok": True,
        "ready": False,
        "predicate": str(pred),
        "statement": str(stmt),
        "digests": str(out / "release_artifact_digests.json"),
        "honesty": (
            "Release Honesty binds wheel/sdist digests via GitHub OIDC — "
            "not session seal / not PASS / not readiness."
        ),
    }
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(f"ok: true  predicate: {pred}  statement: {stmt}  ready=false")
        print(data["honesty"])
    return 0


def cmd_unpack(args: argparse.Namespace) -> int:
    from dup_blackbox.pack import unpack_session

    dest_root = Path(args.dir) if args.dir else DEFAULT_SESSIONS
    journal = unpack_session(Path(args.pack), dest_root)
    return _out(
        {
            "ok": True,
            "session": str(journal.root),
            "session_id": journal.read_meta().get("session_id"),
            "ready": False,
            "honesty": "Unpacked for inspection — not live MCP replay / not PASS.",
        },
        as_json=args.json,
    )


def cmd_pack_verify(args: argparse.Namespace) -> int:
    from dup_blackbox.pack import verify_pack, write_pack_verify

    pack = Path(args.pack)
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else pack.parent / (pack.name + (".pack-verify.html" if fmt == "html" else ".pack-verify.json"))
        )
        data = write_pack_verify(pack, dest, fmt=fmt)
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print(
                f"ok: {data.get('ok')}  format: {data.get('format')}  written: {data.get('written')}  "
                f"checked: {data.get('checked')}  ready=false"
            )
            handoff = (data.get("handoff") or {}).get("headline")
            if handoff:
                print(f"handoff: {handoff}")
            print(data.get("honesty") or "")
        return 0 if data.get("ok") else 1

    data = verify_pack(pack)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(f"ok: {data.get('ok')}  ready=false  checked: {data.get('checked')}")
        handoff = (data.get("handoff") or {}).get("headline")
        if handoff:
            print(f"handoff: {handoff}")
        print(f"path: {data.get('path')}")
        print(f"session_id: {data.get('session_id')}  tip: {str(data.get('tip_hash') or '')[:16]}…")
        if data.get("missing"):
            print(f"missing: {data['missing']}")
        if data.get("mismatches"):
            print(f"mismatches: {len(data['mismatches'])}")
            for row in data["mismatches"]:
                print(f"  - {row}")
        print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_pack_list(args: argparse.Namespace) -> int:
    from dup_blackbox.pack import list_pack, write_pack_list

    pack = Path(args.pack)
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else pack.parent / (pack.name + (".pack-list.html" if fmt == "html" else ".pack-list.json"))
        )
        data = write_pack_list(pack, dest, fmt=fmt)
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print(
                f"ok: {data.get('ok')}  format: {data.get('format')}  written: {data.get('written')}  "
                f"count: {data.get('count')}  ready=false"
            )
            print(data.get("honesty") or "")
        return 0 if data.get("ok") else 1

    data = list_pack(pack)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(f"ok: {data.get('ok')}  ready=false  count: {data.get('count')}")
        print(f"path: {data.get('path')}")
        print(f"session_id: {data.get('session_id')}")
        for row in data.get("files") or []:
            print(
                f"  {row.get('name')}  bytes={row.get('bytes')}  "
                f"in_zip={row.get('in_zip')}  sha={str(row.get('sha256') or '')[:16]}…"
            )
        print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def cmd_prune(args: argparse.Namespace) -> int:
    from dup_blackbox.prune import apply_prune, plan_prune, write_prune_plan

    root = Path(args.dir) if args.dir else DEFAULT_SESSIONS
    want_write = bool(getattr(args, "out", "") or getattr(args, "html", False))
    if want_write and bool(args.confirm):
        print("refuse: prune --html/--out is dry-run plan only — drop --confirm", file=sys.stderr)
        return 1
    if want_write:
        fmt = "html" if bool(getattr(args, "html", False)) else "json"
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else root / ("prune.html" if fmt == "html" else "prune.json")
        )
        data = write_prune_plan(
            root,
            dest,
            fmt=fmt,
            older_than_days=float(args.older_than_days),
            include_sealed=bool(args.include_sealed),
        )
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print(
                f"ok: true  format: {data.get('format')}  written: {data.get('written')}  "
                f"candidates: {len(data.get('candidates') or [])}  dry_run=true  ready=false"
            )
            print(data.get("honesty") or "")
        return 0 if data.get("ok") else 1

    plan = plan_prune(
        root,
        older_than_days=float(args.older_than_days),
        include_sealed=bool(args.include_sealed),
    )
    plan["dry_run"] = not bool(args.confirm)
    if args.confirm:
        result = apply_prune(plan, confirm=True)
        result["plan_candidates"] = len(plan.get("candidates") or [])
        return _out(result, as_json=args.json)
    if args.json:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
    else:
        print(f"dry_run: true  candidates: {len(plan['candidates'])}  skipped: {len(plan['skipped'])}")
        for c in plan["candidates"][:50]:
            print(f"  DEL? {c['session_id']}  age={c['age_days']}d  sealed={c['sealed']}  {c['path']}")
        print(plan["honesty"])
        print("Re-run with --confirm to delete candidates (irreversible).")
    return 0


def cmd_index(args: argparse.Namespace) -> int:
    from dup_blackbox.index import (
        default_index_path,
        rebuild_index,
        upsert_session,
        write_index_report,
    )

    if args.session:
        journal = SessionJournal.open(Path(args.session))
        db = Path(args.db) if args.db else default_index_path(journal.root.parent)
        data = upsert_session(journal, db_path=db)
        root = journal.root.parent
    else:
        root = Path(args.dir) if args.dir else DEFAULT_SESSIONS
        db = Path(args.db) if args.db else default_index_path(root)
        data = rebuild_index(root, db_path=db)
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else root / ("index.html" if fmt == "html" else "index.json")
        )
        data = write_index_report(data, dest, fmt=fmt)
    return _out(data, as_json=args.json)


def cmd_query(args: argparse.Namespace) -> int:
    from dup_blackbox.index import default_index_path, query_index, write_query

    root = Path(args.dir) if args.dir else DEFAULT_SESSIONS
    db = Path(args.db) if args.db else default_index_path(root)
    kind = args.kind or ""
    tool = args.tool or ""
    call_id = args.call_id or ""
    session_id = args.session_id or ""
    limit = int(args.limit)
    fmt = "html" if bool(getattr(args, "html", False)) else "json"
    if getattr(args, "out", "") or bool(getattr(args, "html", False)):
        dest = (
            Path(args.out)
            if getattr(args, "out", "")
            else root / ("query.html" if fmt == "html" else "query.json")
        )
        data = write_query(
            db,
            dest,
            fmt=fmt,
            kind=kind,
            tool=tool,
            call_id=call_id,
            session_id=session_id,
            limit=limit,
        )
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print(
                f"ok: {data.get('ok')}  format: {data.get('format')}  written: {data.get('written')}  "
                f"count: {data.get('count', 0)}  ready=false"
            )
            if data.get("error"):
                print(f"ERROR: {data['error']}")
            print(data.get("honesty") or "")
        return 0 if data.get("ok") else 1

    data = query_index(
        db,
        kind=kind,
        tool=tool,
        call_id=call_id,
        session_id=session_id,
        limit=limit,
    )
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(f"ok: {data.get('ok')}  count: {data.get('count', 0)}  ready=false")
        for row in data.get("rows") or []:
            print(
                f"  {row.get('session_id')}  #{row.get('seq')}  {row.get('kind'):<22}  "
                f"tool={row.get('tool_name') or '-'}  call={row.get('call_id') or '-'}"
            )
        if data.get("error"):
            print(f"ERROR: {data['error']}")
        print(data.get("honesty") or "")
    return 0 if data.get("ok") else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="dup-blackbox", description="DUP BlackBox — local MCP flight recorder")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--json", action="store_true", help="JSON output")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("doctor", help="Inventory / version (optional --html/--out)")
    s.add_argument("--dir", default="", help="Sessions root for --deep scan")
    s.add_argument("--deep", action="store_true", help="Scan sessions + index (≠ PASS)")
    s.add_argument("--html", action="store_true", help="Write doctor.html under sessions root")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_doctor)

    s = sub.add_parser("health", help="Process liveness + shallow counts (≠ doctor / ≠ PASS)")
    s.add_argument("--dir", default="", help="Sessions root")
    s.add_argument("--html", action="store_true", help="Write health.html under sessions root")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_health)

    s = sub.add_parser("tools", help="List/export stable MCP stub tool names (≠ PASS)")
    s.add_argument("--html", action="store_true", help="Write tools.html (cwd default)")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_tools)

    s = sub.add_parser("policy", help="Validate/resolve soft policy file or profile (≠ PASS)")
    s.add_argument("--file", default="", help="YAML/JSON policy path (dup.blackbox.policy/1)")
    s.add_argument(
        "--profile",
        default="default",
        choices=["default", "strict", "off"],
        help="Base named profile when file omits profile / no --file",
    )
    s.add_argument("--rate-limit", type=int, default=-1, dest="rate_limit")
    s.add_argument("--rate-window", type=float, default=60.0, dest="rate_window")
    s.add_argument("--deny-tool", action="append", default=[], dest="deny_tool")
    s.add_argument("--html", action="store_true", help="Write policy.html (cwd default)")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_policy)

    s = sub.add_parser("watch", help="Tail session events.jsonl (inspection only)")
    s.add_argument("--session", required=True)
    s.add_argument("--poll", type=float, default=0.5, help="Poll interval seconds")
    s.add_argument("--max-events", type=int, default=0, dest="max_events", help="Stop after N matched events")
    s.add_argument("--once", action="store_true", help="Emit current backlog then exit")
    s.add_argument("--kind", default="", help="Exact or fnmatch kind filter")
    s.add_argument("--since-seq", type=int, default=0, dest="since_seq", help="Only seq > N")
    s.add_argument("--html", action="store_true", help="Write watch.html snapshot (requires --once or --max-events)")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML; finite only)")
    s.set_defaults(func=cmd_watch)

    s = sub.add_parser("init", help="Create a new recording session")
    s.add_argument("--dir", default="", help="Sessions root (default ~/.dup-blackbox/sessions)")
    s.add_argument("--label", default="")
    s.add_argument("--agent", default="")
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("event", help="Append a raw event")
    s.add_argument("--session", required=True)
    s.add_argument("--kind", required=True)
    s.add_argument("--payload", default="")
    s.add_argument("--digest-of", default="", dest="digest_of")
    s.set_defaults(func=cmd_event)

    s = sub.add_parser("tool", help="Record mcp.tools.call or result")
    s.add_argument("--session", required=True)
    s.add_argument("--phase", choices=["call", "result"], required=True)
    s.add_argument("--name", required=True)
    s.add_argument("--call-id", default="", dest="call_id")
    s.add_argument("--arguments", default="{}")
    s.add_argument("--result", default="{}")
    s.add_argument("--is-error", action="store_true", dest="is_error")
    s.set_defaults(func=cmd_tool)

    s = sub.add_parser("close", help="Append session.close (optional --seal/--pack)")
    s.add_argument("--session", required=True)
    s.add_argument("--reason", default="")
    s.add_argument("--seal", action="store_true", help="Also seal after close (≠ PASS)")
    s.add_argument(
        "--reindex",
        action="store_true",
        help="With --seal: upsert SQLite index (cache only)",
    )
    s.add_argument("--pack", action="store_true", help="With --seal: also write .bbpack.zip")
    s.add_argument("--pack-out", default="", dest="pack_out", help="Pack destination path")
    s.add_argument(
        "--skip-proofpack",
        action="store_true",
        dest="skip_proofpack",
        help="With --seal: skip soft ProofPack dry-run",
    )
    s.set_defaults(func=cmd_close)

    s = sub.add_parser("holes", help="Print/export hole map (not PASS)")
    s.add_argument("--session", required=True)
    s.add_argument("--html", action="store_true", help="Write hole_map.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_holes)

    s = sub.add_parser("seal", help="Seal session digests (optional --pack)")
    s.add_argument("--session", required=True)
    s.add_argument(
        "--reindex",
        action="store_true",
        help="Also rebuild SQLite index for sessions root (cache only, ≠ authenticity)",
    )
    s.add_argument("--pack", action="store_true", help="Also write .bbpack.zip after seal")
    s.add_argument("--pack-out", default="", dest="pack_out", help="Pack destination path")
    s.add_argument(
        "--skip-proofpack",
        action="store_true",
        dest="skip_proofpack",
        help="Skip soft ProofPack dry-run sibling bridge",
    )
    s.set_defaults(func=cmd_seal)

    s = sub.add_parser("report", help="Operator session summary (≠ PASS)")
    s.add_argument("--session", required=True)
    s.add_argument("--out", default="", help="Write report to path")
    s.add_argument("--html", action="store_true", help="Write HTML report (default out: <session>/report.html)")
    s.set_defaults(func=cmd_report)

    s = sub.add_parser("verify", help="Verify seal + chain (optional --html/--out)")
    s.add_argument("--session", required=True)
    s.add_argument("--html", action="store_true", help="Write verify.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_verify)

    s = sub.add_parser("manifest", help="Compact session inventory (≠ PASS)")
    s.add_argument("--session", required=True)
    s.add_argument("--html", action="store_true", help="Write manifest.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_manifest)

    s = sub.add_parser("timeline", help="List/export events (optional --kind/--html/--out)")
    s.add_argument("--session", required=True)
    s.add_argument("--kind", default="", help="Exact or fnmatch kind filter")
    s.add_argument("--limit", type=int, default=0, help="Max events returned (0=all matched)")
    s.add_argument("--since-seq", type=int, default=0, dest="since_seq", help="Only seq > N")
    s.add_argument("--out", default="", help="Write timeline JSON/HTML to path")
    s.add_argument("--html", action="store_true", help="Write HTML (default out: <session>/timeline.html)")
    s.set_defaults(func=cmd_timeline)

    s = sub.add_parser("ui", help="Local console (loopback)")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--dir", default="")
    s.set_defaults(func=cmd_ui)

    s = sub.add_parser(
        "proofpack",
        help="Optional sibling: seal events.jsonl with ProofPack (after blackbox seal)",
    )
    s.add_argument("--session", required=True)
    s.add_argument("--dry-run", action="store_true", dest="dry_run")
    s.add_argument("--html", action="store_true", help="Write proofpack_bridge.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_proofpack)

    s = sub.add_parser("claim", help="Record claim.assert (bans PASS/soak vocabulary)")
    s.add_argument("--session", required=True)
    s.add_argument("--text", required=True)
    s.set_defaults(func=cmd_claim)

    s = sub.add_parser("claims", help="List/export claim.assert events (speech ≠ PASS)")
    s.add_argument("--session", required=True)
    s.add_argument("--limit", type=int, default=0, help="Max claims returned (0 = all)")
    s.add_argument("--html", action="store_true", help="Write claims.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_claims)

    s = sub.add_parser(
        "pairs",
        help="mcp.tools.call/result pairing inventory (unmatched ≠ PASS)",
    )
    s.add_argument("--session", required=True)
    s.add_argument("--html", action="store_true", help="Write pairs.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_pairs)

    s = sub.add_parser(
        "failures",
        help="tool is_error + *.error inventory (observation ≠ PASS)",
    )
    s.add_argument("--session", required=True)
    s.add_argument("--limit", type=int, default=0, help="Max failures returned (0 = all)")
    s.add_argument("--html", action="store_true", help="Write failures.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_failures)

    s = sub.add_parser(
        "invoked",
        help="mcp.tools.* name histogram (≠ stub catalog tools; ≠ PASS)",
    )
    s.add_argument("--session", required=True)
    s.add_argument("--limit", type=int, default=0, help="Max tool names returned (0 = all)")
    s.add_argument("--html", action="store_true", help="Write invoked.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_invoked)

    s = sub.add_parser(
        "tags",
        help="operator.note tag histogram (annotation ≠ PASS)",
    )
    s.add_argument("--session", required=True)
    s.add_argument("--limit", type=int, default=0, help="Max tags returned (0 = all)")
    s.add_argument("--html", action="store_true", help="Write tags.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_tags)

    s = sub.add_parser(
        "span",
        help="first→last event wall-clock span (observation ≠ PASS / ≠ soak)",
    )
    s.add_argument("--session", required=True)
    s.add_argument("--html", action="store_true", help="Write span.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_span)

    s = sub.add_parser(
        "find",
        help="lookup events by call_id (pair_status ≠ PASS)",
    )
    s.add_argument("--session", required=True)
    s.add_argument("--call-id", required=True, dest="call_id", help="call_id to look up")
    s.add_argument("--html", action="store_true", help="Write find.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_find)

    s = sub.add_parser(
        "dupes",
        help="reused call_id inventory (capture anomaly ≠ PASS)",
    )
    s.add_argument("--session", required=True)
    s.add_argument("--limit", type=int, default=0, help="Max dupes returned (0 = all)")
    s.add_argument("--html", action="store_true", help="Write dupes.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_dupes)

    s = sub.add_parser(
        "latency",
        help="call→result wall-clock deltas (observation ≠ PASS / ≠ soak)",
    )
    s.add_argument("--session", required=True)
    s.add_argument("--limit", type=int, default=0, help="Max rows returned (0 = all)")
    s.add_argument("--html", action="store_true", help="Write latency.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_latency)

    s = sub.add_parser(
        "search",
        help="substring search kind+payload (on-demand ≠ PASS)",
    )
    s.add_argument("--session", required=True)
    s.add_argument("--query", required=True, help="Substring to find")
    s.add_argument("--kind", default="", help="Optional kind filter (exact or fnmatch)")
    s.add_argument("--limit", type=int, default=50, help="Max hits returned (default 50)")
    s.add_argument(
        "--case-sensitive",
        action="store_true",
        dest="case_sensitive",
        help="Case-sensitive match (default off)",
    )
    s.add_argument("--html", action="store_true", help="Write search.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_search)

    s = sub.add_parser("recent", help="Last N journal events (observation ≠ PASS)")
    s.add_argument("--session", required=True)
    s.add_argument("--limit", type=int, default=20, help="Max recent events (default 20)")
    s.add_argument("--kind", default="", help="Optional kind filter (exact or fnmatch)")
    s.add_argument("--html", action="store_true", help="Write recent.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_recent)

    s = sub.add_parser("kinds", help="Event-kind histogram (inventory ≠ PASS)")
    s.add_argument("--session", required=True)
    s.add_argument("--limit", type=int, default=0, help="Max kinds returned (0 = all)")
    s.add_argument("--html", action="store_true", help="Write kinds.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_kinds)

    s = sub.add_parser("summary", help="Shallow session inventory counts (≠ PASS)")
    s.add_argument("--session", required=True)
    s.add_argument("--html", action="store_true", help="Write summary.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_summary)

    s = sub.add_parser(
        "exports",
        help="Scan on-disk inspection files and write exports_index (no reseal; ≠ PASS)",
    )
    s.add_argument("--session", required=True)
    s.add_argument("--html", action="store_true", help="Primary write as HTML (also refreshes JSON)")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_exports)

    s = sub.add_parser("note", help="Record operator.note (bans PASS/soak vocabulary)")
    s.add_argument("--session", required=True)
    s.add_argument("--text", required=True)
    s.add_argument("--tag", default="", help="Optional short tag (also bans PASS vocab)")
    s.set_defaults(func=cmd_note)

    s = sub.add_parser("notes", help="List/export operator.note events (annotation ≠ PASS)")
    s.add_argument("--session", required=True)
    s.add_argument("--tag", default="", help="Filter by exact tag")
    s.add_argument("--limit", type=int, default=0, help="Max notes returned (0 = all)")
    s.add_argument("--html", action="store_true", help="Write notes.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_notes)

    s = sub.add_parser("readiness", help="Always ready=false; list/export human-review gaps")
    s.add_argument("--session", required=True)
    s.add_argument("--html", action="store_true", help="Write readiness.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_readiness)

    s = sub.add_parser("sessions", help="List/export local sessions (inventory ≠ PASS)")
    s.add_argument("--dir", default="")
    s.add_argument("--status", default="", help="Filter by session status")
    s.add_argument("--limit", type=int, default=0, help="Max sessions (0 = all)")
    s.add_argument("--deep", action="store_true", help="Include chain tip/events/notes/gaps")
    s.add_argument("--html", action="store_true", help="Write sessions.html under --dir")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_sessions)

    s = sub.add_parser(
        "session-delete",
        help="Delete one session directory from disk (requires --confirm)",
    )
    s.add_argument("--session", required=True, help="Session directory path")
    s.add_argument("--dir", default="", help="Sessions root (safety boundary)")
    s.add_argument(
        "--confirm",
        action="store_true",
        help="Actually delete (refuse without this flag)",
    )
    s.set_defaults(func=cmd_session_delete)

    s = sub.add_parser("cassette-export", help="Export inspection cassette (JSON importable / HTML view)")
    s.add_argument("--session", required=True)
    s.add_argument("--html", action="store_true", help="Write cassette.html (inspection only)")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_cassette_export)

    s = sub.add_parser("cassette-import", help="Import cassette into a new session dir")
    s.add_argument("--cassette", required=True)
    s.add_argument("--dir", default="")
    s.set_defaults(func=cmd_cassette_import)

    s = sub.add_parser("diff", help="Structural ReplayDiff of two sessions (≠ PASS)")
    s.add_argument("--left", required=True)
    s.add_argument("--right", required=True)
    s.add_argument("--html", action="store_true", help="Write replay_diff.html (beside left)")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_diff)

    s = sub.add_parser("lint", help="Honesty vocabulary lint (bans PASS/soak theatre)")
    s.add_argument("paths", nargs="*", help="Files or dirs (default: .)")
    s.add_argument("--text", default="", help="Lint a single string instead of files")
    s.add_argument("--html", action="store_true", help="Write lint.html (cwd default)")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_lint)

    s = sub.add_parser(
        "redact",
        help="Preview secret-key redaction + digest (inspection only; ≠ PASS)",
    )
    s.add_argument("--json-in", default="", dest="json_in", help="Inline JSON payload to redact")
    s.add_argument("--file", default="", help="JSON file to redact (mutually exclusive with --json-in)")
    s.add_argument("--html", action="store_true", help="Write redact.html (cwd default)")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_redact)

    s = sub.add_parser("gap", help="Record capture.gap (unobserved interval — ≠ PASS)")
    s.add_argument("--session", required=True)
    s.add_argument("--reason", required=True)
    s.add_argument("--note", default="")
    s.set_defaults(func=cmd_gap)

    s = sub.add_parser("gaps", help="List/export capture.gap events (inventory ≠ PASS)")
    s.add_argument("--session", required=True)
    s.add_argument("--limit", type=int, default=0, help="Max gaps returned (0 = all)")
    s.add_argument("--html", action="store_true", help="Write gaps.html beside session")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_gaps)

    s = sub.add_parser("index", help="Rebuild or upsert SQLite query index (≠ seal)")
    s.add_argument("--dir", default="", help="Sessions root (full rebuild)")
    s.add_argument("--session", default="", help="Upsert one session only (incremental)")
    s.add_argument("--db", default="", help="Index path (default: <dir>/index.sqlite3)")
    s.add_argument("--html", action="store_true", help="Write index.html under sessions root")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_index)

    s = sub.add_parser("query", help="Query indexed events by kind/tool/call_id")
    s.add_argument("--dir", default="")
    s.add_argument("--db", default="")
    s.add_argument("--kind", default="")
    s.add_argument("--tool", default="")
    s.add_argument("--call-id", default="", dest="call_id")
    s.add_argument("--session-id", default="", dest="session_id")
    s.add_argument("--limit", type=int, default=100)
    s.add_argument("--html", action="store_true", help="Write query.html under sessions root")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_query)

    s = sub.add_parser("pack", help="Zip sealed session for offline inspection")
    s.add_argument("--session", required=True)
    s.add_argument("--out", default="", help="Destination .bbpack.zip")
    s.set_defaults(func=cmd_pack)

    s = sub.add_parser(
        "pack-html",
        help="Write recipient browser SHA-256 HTML for a .bbpack.zip (≠ full verify / never PASS)",
    )
    s.add_argument("--pack", required=True, help="Path to .bbpack.zip")
    s.add_argument("--out", default="", help="Destination .verify_offline.html")
    s.set_defaults(func=cmd_pack_html)

    s = sub.add_parser("unpack", help="Extract pack zip into a new session dir")
    s.add_argument("--pack", required=True, help="Path to .bbpack.zip")
    s.add_argument("--dir", default="")
    s.set_defaults(func=cmd_unpack)

    s = sub.add_parser("pack-verify", help="Verify pack zip digests without unpack (≠ PASS)")
    s.add_argument("--pack", required=True, help="Path to .bbpack.zip")
    s.add_argument("--html", action="store_true", help="Write sibling .pack-verify.html")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_pack_verify)

    s = sub.add_parser(
        "release-honesty",
        help="Write Release Honesty predicate for dist/ wheel+sdist (≠ SLSA / ≠ PASS)",
    )
    s.add_argument("dist", help="Directory with .whl / .tar.gz")
    s.add_argument("-o", "--out", default="release_honesty", help="Output directory")
    s.set_defaults(func=cmd_release_honesty)

    s = sub.add_parser(
        "pack-list",
        help="List pack_manifest inventory without digest check (≠ verify / ≠ PASS)",
    )
    s.add_argument("--pack", required=True, help="Path to .bbpack.zip")
    s.add_argument("--html", action="store_true", help="Write sibling .pack-list.html")
    s.add_argument("--out", default="", help="Write path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_pack_list)

    s = sub.add_parser("prune", help="List/delete old sessions (dry-run default)")
    s.add_argument("--dir", default="")
    s.add_argument("--older-than-days", type=float, default=30.0, dest="older_than_days")
    s.add_argument("--include-sealed", action="store_true", dest="include_sealed")
    s.add_argument("--confirm", action="store_true", help="Actually delete candidates")
    s.add_argument("--html", action="store_true", help="Write prune.html plan (dry-run only)")
    s.add_argument("--out", default="", help="Write plan path (JSON default; with --html → HTML)")
    s.set_defaults(func=cmd_prune)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except BlackBoxError as exc:
        err = {"ok": False, "error": str(exc), "ready": False}
        if getattr(args, "json", False):
            print(json.dumps(err, ensure_ascii=False, indent=2), file=sys.stderr)
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
