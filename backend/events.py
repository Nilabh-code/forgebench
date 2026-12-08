"""events.py — SSE hub: reads worker event files, fans out per run (§1, §3).

The worker writes JSON-lines events to data/runs/<id>/events.jsonl. Each SSE
client gets: the FULL file first (replay), then follows the tail until the run
reaches a terminal status and the file stops growing.

Fan-out model: one async generator per client reading the same file with its
own offset. Cheap (single-user local app), replayable, no shared state to
corrupt.
"""
from __future__ import annotations

import asyncio
import json

from . import paths, statemachine as sm, store

POLL_INTERVAL = 0.25  # seconds


def _sse(etype: str, payload: dict) -> str:
    return f"event: {etype}\ndata: {json.dumps(payload, default=str)}\n\n"


async def event_generator(run_id: str):
    """Async generator of SSE-formatted strings for one run."""
    path = paths.events_path(run_id)
    offset = 0
    tail_idle = 0

    while True:
        # read whatever is new since last offset
        try:
            size = path.stat().st_size if path.exists() else 0
        except OSError:
            size = 0
        if size > offset:
            tail_idle = 0
            with open(path, "r") as f:
                f.seek(offset)
                chunk = f.read()
                offset = f.tell()
            for line in chunk.splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    continue  # partial line mid-write — retry next poll
                etype = ev.pop("type", "log")
                yield _sse(etype, ev)
        else:
            tail_idle += 1

        # stop when the run is terminal and we've drained the file
        run = store.get_run(run_id)
        status = (run or {}).get("status")
        if status and sm.is_terminal(status):
            if size <= offset:
                yield _sse("eof", {"status": status})
                return
        if tail_idle > 60 * 20:  # 20 min of no events & no terminal status
            yield _sse("eof", {"status": status, "reason": "idle-timeout"})
            return
        await asyncio.sleep(POLL_INTERVAL)


def sse_headers() -> dict:
    return {
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
    }