"""Pipeline state machine: states, legal transitions, cancel/retry rules (spec §2).

Pure python. The worker (backend/worker.py) drives these transitions; the API
only reads them.
"""
from __future__ import annotations

import enum


class Stage(str, enum.Enum):
    BENCH_BASE = "BENCH_BASE"
    FINETUNE = "FINETUNE"
    BENCH_FT = "BENCH_FT"
    VERIFY = "VERIFY"
    COMPARE = "COMPARE"
    REPORT = "REPORT"
    DONE = "DONE"
    CANCELED = "CANCELED"
    FAILED = "FAILED"


#: Happy-path order; the worker iterates this list.
STAGE_ORDER = [
    Stage.BENCH_BASE,
    Stage.FINETUNE,
    Stage.BENCH_FT,
    Stage.VERIFY,
    Stage.COMPARE,
    Stage.REPORT,
]

#: Stages where the user may cancel (worker gets SIGTERM).
CANCELABLE = {Stage.BENCH_BASE, Stage.FINETUNE, Stage.BENCH_FT, Stage.VERIFY}

#: Terminal states.
TERMINAL = {Stage.DONE, Stage.CANCELED, Stage.FAILED}

#: Stages that are pure functions of artifacts — always re-derivable.
PURE = {Stage.COMPARE, Stage.REPORT}

_NEXT: dict[Stage, Stage] = {
    Stage.BENCH_BASE: Stage.FINETUNE,
    Stage.FINETUNE: Stage.BENCH_FT,
    Stage.BENCH_FT: Stage.VERIFY,
    Stage.VERIFY: Stage.COMPARE,
    Stage.COMPARE: Stage.REPORT,
    Stage.REPORT: Stage.DONE,
}


def coerce(stage: Stage | str) -> Stage | None:
    try:
        return Stage(stage)
    except ValueError:
        return None


def is_terminal(stage: Stage | str) -> bool:
    s = coerce(stage)
    return s is None or s in TERMINAL


def next_stage(stage: Stage | str) -> Stage | None:
    """Auto-advance target, or None when terminal/unknown."""
    s = coerce(stage)
    if s is None or s in TERMINAL:
        return None
    return _NEXT.get(s)


def can_cancel(stage: Stage | str) -> bool:
    s = coerce(stage)
    return s is not None and s in CANCELABLE


def legal_transition(stage: Stage | str, target: Stage | str) -> bool:
    a, b = coerce(stage), coerce(target)
    if a is None or b is None:
        return False
    if b is Stage.CANCELED:
        return a in CANCELABLE
    if b in (Stage.FAILED, Stage.DONE):
        return a not in TERMINAL
    return _NEXT.get(a) is b


def is_pure(stage: Stage | str) -> bool:
    s = coerce(stage)
    return s is not None and s in PURE