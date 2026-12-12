"""Staged-relaunch marker: the verified artifact, persisted for next boot (0.2.131).

``download.installed`` (0.2.130) told the RUNNING app that a verified update
is ready. The other half of the Tauri story is the NEXT boot: "restart to
install" should not have to re-derive anything — the fact (and the manifest)
must survive the process boundary. This module is that durable half:

* :func:`stage_relaunch` writes ``<download_dir>/.forge-relaunch.json``
  atomically (tmp + replace) with ``{downloadPath, name, manifest, stagedAt}``;
* :func:`read_staged` returns it at startup (``None`` when absent; a corrupt
  marker is a ``ValueError`` naming the file — it is machine-written, so
  corruption is an anomaly worth surfacing, never a silent ignore);
* :func:`clear_staged` removes it once the app has acted (prompted/applied).

Whoever consumes the marker decides what "install" means for their packaging
(launch the downloaded installer, swap binaries, or merely announce) — the
framework owns only the durable fact, consistent with everything else here.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

MARKER_NAME = ".forge-relaunch.json"


def marker_path(download_dir: Path) -> Path:
    """The staged-relaunch marker path inside *download_dir*."""
    return Path(download_dir) / MARKER_NAME


def stage_relaunch(download_dir: Path, payload: Mapping[str, Any]) -> Path:
    """Persist *payload* as the staged-relaunch marker; return its path.

    ``stagedAt`` (UTC ISO-8601) is added when the caller did not supply one.
    The write is atomic (tmp sibling + ``os.replace``): a crash mid-write
    leaves the previous marker or none — never a torn one.
    """
    record: dict[str, Any] = dict(payload)
    record.setdefault(
        "stagedAt", datetime.now(timezone.utc).isoformat())
    target = marker_path(download_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    tmp.replace(target)
    return target


def read_staged(download_dir: Path) -> dict[str, Any] | None:
    """The staged marker, or ``None`` when there is none.

    A marker that exists but does not parse (or is not a JSON object) raises
    ``ValueError`` naming the file — machine-written corruption is surfaced,
    not swallowed.
    """
    target = marker_path(download_dir)
    if not target.is_file():
        return None
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"损坏的 relaunch 标记: {target}（{exc}）") from exc
    if not isinstance(data, dict):
        raise ValueError(f"损坏的 relaunch 标记: {target}（顶层不是 JSON 对象）")
    return data


def clear_staged(download_dir: Path) -> bool:
    """Remove the marker; ``True`` when one was there to remove."""
    target = marker_path(download_dir)
    try:
        target.unlink()
        return True
    except FileNotFoundError:
        return False
