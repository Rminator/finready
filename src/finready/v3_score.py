"""Run the saved model queries on the study v3 ledgers and record accuracy.

Run:  python -m finready.v3_score --out results_v3 --procs 4
Outputs: ledgers.csv (readiness scores), accuracy.csv, clean_by_question.csv, reply_status.csv
"""
from __future__ import annotations

import argparse
import json
from functools import partial
from multiprocessing import Pool
from pathlib import Path

import pandas as pd

from .checks import CHECKS, FINANCE_SPECIFIC, WEIGHTS_V1, readiness_report
from .generator import generate_ledger
from .injectors import inject_combined
from .qa import _score, build_questions, load_db
from .v3_design import N_PERIODS, PROMPTS, SEEDS, build_calls, conditions, execute, extract_sql, guard, prompts_sha256, same_layout

SCORES = ["composite", "composite_w", "worst_check", "finance_specific", "generic_dq", "completeness_only"]


def load_queries(out: Path) -> tuple[dict, dict, pd.DataFrame]:
    """Return the call list, {(text, prompt): {repeat: sql}} and reply counts. Refuses an incomplete set."""
    state = json.loads((out / "run_state.json").read_text())
    calls = build_calls()
    if state["prompts_sha256"] != prompts_sha256(calls):
        raise ValueError("the saved replies answer different prompts")
    if not state["repeats"]:
        raise ValueError("the model run is not finished")
    want = {k: c for k, c in calls.items() if c["repeat"] < state["repeats"]}
    recs = {}
    for line in (out / "replies.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["status"] != "error":
            recs[r["call_id"]] = r
    missing = set(want) - set(recs)
    if missing:
        raise ValueError(f"{len(missing)} replies are missing")
    queries, status = {}, []
    for k, c in want.items():
        r = recs[k]
        sql = extract_sql(r["text"]) if r["status"] == "ok" else ""
        queries.setdefault((c["text"], c["prompt_name"]), {})[c["repeat"]] = sql
        status.append({"model": r["model"], "prompt": c["prompt_name"], "status": r["status"]})
    return calls, queries, pd.DataFrame(status).value_counts().rename("n").reset_index()


def score_ledger(rep: int, calls: dict, queries: dict) -> tuple[list, list, list]:
    clean = generate_ledger(seed=rep)
    questions = build_questions(clean, n_periods=N_PERIODS, seed=rep)
    ledgers, acc, by_q = [], [], []
    for c in conditions(rep):
        L = inject_combined(clean, c["spec"], seed=rep) if c["spec"] else clean
        if not same_layout(L, calls):
            raise ValueError(f"table layout changed in ledger {rep}, {c['cond']}")
        r = readiness_report(L)
        base = {"rep": rep, "cond": c["cond"]}
        ledgers.append({**base, "kind": c["kind"], "level": c["level"], "spec": json.dumps(c["spec"], sort_keys=True),
                        **{f"s_{k}": r["scores"][k] for k in CHECKS}, **{k: r[k] for k in SCORES},
                        "finance_w": sum(WEIGHTS_V1[k] * r["scores"][k] for k in FINANCE_SPECIFIC) / sum(WEIGHTS_V1[k] for k in FINANCE_SPECIFIC)})
        con = load_db(L)
        guard(con)
        cache, hits = {}, {}
        for q in questions:
            for prompt in PROMPTS.values():
                for repeat, sql in queries[(q.text, prompt)].items():
                    if sql not in cache:
                        cache[sql] = execute(con, sql)
                    ok = _score(cache[sql], q)
                    hits.setdefault((prompt, repeat), []).append(ok)
                    if c["kind"] == "clean":
                        by_q.append({"rep": rep, "prompt": prompt, "repeat": repeat, "template": q.template, "correct": ok})
        con.close()
        acc += [{**base, "prompt": p, "repeat": k, "accuracy": sum(v) / len(v)} for (p, k), v in hits.items()]
    return ledgers, acc, by_q


def run(out: str, procs: int = 2, seeds: list[int] | None = None) -> None:
    folder = Path(out)
    calls, queries, status = load_queries(folder)
    with Pool(procs) as pool:
        parts = pool.map(partial(score_ledger, calls=calls, queries=queries), seeds or SEEDS, chunksize=1)
    pd.DataFrame([r for p in parts for r in p[0]]).to_csv(folder / "ledgers.csv", index=False)
    pd.DataFrame([r for p in parts for r in p[1]]).to_csv(folder / "accuracy.csv", index=False)
    (pd.DataFrame([r for p in parts for r in p[2]]).groupby(["prompt", "template"])["correct"].mean()
     .reset_index().to_csv(folder / "clean_by_question.csv", index=False))
    status.to_csv(folder / "reply_status.csv", index=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results_v3")
    ap.add_argument("--procs", type=int, default=2)
    a = ap.parse_args()
    run(a.out, a.procs)
