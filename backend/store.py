"""SQLite run-history store (data/forgebench.db, WAL). Spec §1 + §6.

Tables:
  runs(id, name, model, dataset, config_json, status, stage,
       created_at, finished_at, headline_json)
  stages(run_id, name, status, started_at, finished_at, detail_json)
  metrics(run_id, name, side, value_json)

`side` is 'base' or 'ft' for bench metrics (NULL for run-level scalars like
eval_loss). Pure-python module apart from the sqlite3 stdlib.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

from . import paths

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id            TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    model         TEXT NOT NULL,
    dataset       TEXT NOT NULL,
    config_json   TEXT NOT NULL DEFAULT '{}',
    status        TEXT NOT NULL DEFAULT 'PENDING',
    stage         TEXT NOT NULL DEFAULT 'BENCH_BASE',
    created_at    REAL NOT NULL,
    finished_at   REAL,
    headline_json TEXT
);
CREATE TABLE IF NOT EXISTS stages (
    run_id      TEXT NOT NULL,
    name        TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'PENDING',
    started_at  REAL,
    finished_at REAL,
    detail_json TEXT,
    PRIMARY KEY (run_id, name)
);
CREATE TABLE IF NOT EXISTS metrics (
    run_id     TEXT NOT NULL,
    name       TEXT NOT NULL,
    side       TEXT,
    value_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_metrics_run ON metrics(run_id);
CREATE INDEX IF NOT EXISTS idx_runs_created ON runs(created_at DESC);
"""

_lock = threading.Lock()


def connect(db: Path | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(db or paths.db_path(), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def init_db(db: Path | None = None) -> None:
    with _lock, connect(db) as conn:
        conn.executescript(_SCHEMA)


# ---------------------------------------------------------------- runs

def create_run(run_id: str, name: str, model: str, dataset: str, config: dict) -> None:
    """Insert (or replace — upsert, so CLI retries with --run-id work)."""
    init_db()
    with _lock, connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO runs"
            " (id, name, model, dataset, config_json, status, stage, created_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (run_id, name, model, dataset, json.dumps(config), "PENDING",
             "BENCH_BASE", time.time()),
        )


def get_run(run_id: str) -> dict | None:
    init_db()
    with _lock, connect() as conn:
        row = conn.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
    return _row_to_run(row) if row else None


def list_runs(limit: int = 200) -> list[dict]:
    init_db()
    with _lock, connect() as conn:
        rows = conn.execute(
            "SELECT * FROM runs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [_row_to_run(r) for r in rows]


def active_run() -> dict | None:
    """The one non-terminal run (single-active-run rule)."""
    init_db()
    with _lock, connect() as conn:
        row = conn.execute(
            "SELECT * FROM runs WHERE status NOT IN ('DONE','CANCELED','FAILED')"
            " ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    return _row_to_run(row) if row else None


def update_run(run_id: str, **fields) -> None:
    """Set arbitrary run columns; config/headline are json-dumped."""
    init_db()
    allowed = {"name", "model", "dataset", "status", "stage", "finished_at"}
    sets, vals = [], []
    for k, v in fields.items():
        if k in allowed:
            sets.append(f"{k}=?")
            vals.append(v)
        elif k == "config":
            sets.append("config_json=?")
            vals.append(json.dumps(v))
        elif k == "headline":
            sets.append("headline_json=?")
            vals.append(json.dumps(v))
    if not sets:
        return
    vals.append(run_id)
    with _lock, connect() as conn:
        conn.execute(f"UPDATE runs SET {', '.join(sets)} WHERE id=?", vals)


def set_headline(run_id: str, headline: dict) -> None:
    update_run(run_id, headline=headline)


def _row_to_run(row: sqlite3.Row) -> dict:
    d = dict(row)
    for k, jk in (("config", "config_json"), ("headline", "headline_json")):
        raw = d.pop(jk, None)
        d[k] = json.loads(raw) if raw else ({} if k == "config" else None)
    return d


# ---------------------------------------------------------------- stages

def stage_start(run_id: str, name: str) -> None:
    init_db()
    with _lock, connect() as conn:
        conn.execute(
            "INSERT INTO stages (run_id, name, status, started_at) VALUES (?,?,?,?)"
            " ON CONFLICT(run_id,name) DO UPDATE SET"
            " status=excluded.status, started_at=excluded.started_at,"
            " finished_at=NULL, detail_json=NULL",
            (run_id, name, "RUNNING", time.time()),
        )


def stage_finish(run_id: str, name: str, status: str = "DONE", detail: dict | None = None) -> None:
    init_db()
    with _lock, connect() as conn:
        conn.execute(
            "UPDATE stages SET status=?, finished_at=?, detail_json=?"
            " WHERE run_id=? AND name=?",
            (status, time.time(), json.dumps(detail) if detail else None, run_id, name),
        )


def list_stages(run_id: str) -> list[dict]:
    init_db()
    with _lock, connect() as conn:
        rows = conn.execute(
            "SELECT * FROM stages WHERE run_id=?", (run_id,)
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        raw = d.pop("detail_json", None)
        d["detail"] = json.loads(raw) if raw else None
        out.append(d)
    return out


def reset_stages(run_id: str, keep: frozenset[str] = frozenset()) -> None:
    """Wipe stage rows except those in `keep` (used by FINETUNE resume)."""
    init_db()
    with _lock, connect() as conn:
        conn.execute(
            "DELETE FROM stages WHERE run_id=? AND name NOT IN (%s)"
            % ",".join("?" * max(len(keep), 1)),
            (run_id, *keep),
        )


# ---------------------------------------------------------------- metrics

def add_metric(run_id: str, name: str, value, side: str | None = None) -> None:
    init_db()
    with _lock, connect() as conn:
        conn.execute(
            "INSERT INTO metrics (run_id, name, side, value_json) VALUES (?,?,?,?)",
            (run_id, name, side, json.dumps(value)),
        )


def metrics_for(run_id: str, side: str | None = None) -> dict[str, object]:
    """name -> value map for one side (last write wins)."""
    init_db()
    q = "SELECT name, value_json FROM metrics WHERE run_id=?"
    args: tuple = (run_id,)
    if side is not None:
        q += " AND side=?"
        args += (side,)
    with _lock, connect() as conn:
        rows = conn.execute(q, args).fetchall()
    return {r["name"]: json.loads(r["value_json"]) for r in rows}