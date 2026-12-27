"""Fixed design of study v3 (PREREGISTRATION_v3.md): prompts, call list, ledger versions, scoring.

Nothing here contacts a model. `v3_run` collects the replies, `v3_score` runs them on the ledgers.
"""
from __future__ import annotations

import hashlib
import sqlite3

import numpy as np

from .experiment import N_COMBOS
from .generator import REGIONS, Ledger, generate_ledger
from .injectors import KINDS
from .qa import TEMPLATES, TEXT, Question, build_prompt

SEEDS = list(range(300, 320))
LEVELS = [0.002, 0.01, 0.05, 0.2, 0.5]
N_PERIODS = 15
PROMPTS = {"s": "schema_only", "m": "semantic_layer"}
MAX_REPEATS = 3
ORDER_SEED = 3000
SCHEMA_SEED = 0  # a pilot ledger, used only for its table layout and month names
MAX_VM_STEPS = 50_000_000  # SQLite work limit per query; counted in steps, so it does not depend on the computer
STEP_CHUNK = 100_000


def question_texts(periods: list[str]) -> list[str]:
    """Every question text that build_questions can produce, in a fixed order."""
    out = []
    for p in periods[1:]:
        for t in TEMPLATES:
            regions = REGIONS if t == "revenue_region" else [""]
            out += [TEXT[t].format(period=p, region=r) for r in regions]
    return out


def build_calls() -> dict[str, dict]:
    """call_id -> {text, prompt_name, repeat, prompt} for all 2,100 possible calls."""
    L = generate_ledger(seed=SCHEMA_SEED)
    texts = question_texts(list(L.calendar["period"]))
    calls = {}
    for rep in range(MAX_REPEATS):
        for code, cond in PROMPTS.items():
            for i, text in enumerate(texts):
                q = Question("", "", text, "", None)
                calls[f"q{i:03d}-{code}-r{rep}"] = {
                    "text": text, "prompt_name": cond, "repeat": rep, "prompt": build_prompt(L, q, cond)}
    return calls


def call_order(calls: dict[str, dict], repeat: int) -> list[str]:
    """One repeat's 700 calls in a fixed random order, so no question type or prompt is asked at one time of day."""
    ids = [k for k, c in calls.items() if c["repeat"] == repeat]
    return [ids[i] for i in np.random.default_rng(ORDER_SEED + repeat).permutation(len(ids))]


def prompts_sha256(calls: dict[str, dict]) -> str:
    return hashlib.sha256("\n".join(f"{k}\t{c['prompt']}" for k, c in calls.items()).encode()).hexdigest()


def conditions(rep: int) -> list[dict]:
    """53 ledger versions, built as in v1 and v2 but with the v3 damage levels."""
    out = [{"cond": "clean", "kind": "clean", "level": 0.0, "spec": {}}]
    for k in KINDS:
        for lv in LEVELS:
            out.append({"cond": f"{k}@{lv}", "kind": k, "level": lv, "spec": {k: lv}})
    rng = np.random.default_rng(1000 + rep)
    for j in range(N_COMBOS):
        n = int(rng.integers(2, 5))
        kinds = rng.choice(KINDS, n, replace=False)
        spec = {str(k): float(rng.choice(LEVELS)) for k in kinds}
        out.append({"cond": f"combo{j}", "kind": "combo", "level": float(np.mean(list(spec.values()))), "spec": spec})
    return out


def extract_sql(reply: str | None) -> str:
    """Remove one code fence that wraps the whole reply. Nothing else is repaired."""
    s = (reply or "").strip()
    if s.startswith("```") and s.endswith("```") and "\n" in s:
        s = s[s.index("\n") + 1:-3].strip()
    return s


_ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, 33}  # 33 = SQLITE_RECURSIVE


def guard(con: sqlite3.Connection) -> None:
    """Model-written SQL may only read: no writes, no attaching files, no pragmas."""
    con.set_authorizer(lambda action, *_: sqlite3.SQLITE_OK if action in _ALLOWED else sqlite3.SQLITE_DENY)
    if hasattr(con, "setlimit"):  # Python 3.11+
        con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 10_000_000)


def execute(con: sqlite3.Connection, sql: str):
    """First cell of the result, or None if the query is empty, fails or exceeds the work limit."""
    if not sql:
        return None
    used = 0

    def tick():
        nonlocal used
        used += STEP_CHUNK
        return int(used > MAX_VM_STEPS)

    con.set_progress_handler(tick, STEP_CHUNK)
    try:
        row = con.execute(sql).fetchone()
        return None if row is None else row[0]
    except (sqlite3.Error, sqlite3.Warning, ValueError, OverflowError, MemoryError):
        return None
    finally:
        con.set_progress_handler(None, 0)


def same_layout(L: Ledger, calls: dict[str, dict]) -> bool:
    """The saved replies apply to a ledger only if its prompts equal the ones that were sent."""
    for code, cond in PROMPTS.items():
        c = calls[f"q000-{code}-r0"]
        if build_prompt(L, Question("", "", c["text"], "", None), cond) != c["prompt"]:
            return False
    return True
