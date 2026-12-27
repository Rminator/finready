"""Confirmatory analysis exactly as specified in PREREGISTRATION_v3.md.

Run:  python -m finready.confirmatory_v3 --out results_v3   (after finready.v3_run and finready.v3_score)
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .confirmatory import _rho
from .confirmatory_v2 import _holm
from .injectors import KINDS
from .v3_design import LEVELS, SEEDS
from .v3_claude import MODEL

B = 2000
BOOT_SEED = 2029
ALPHA = 0.05
MIN_RHO = 0.10
INCONCLUSIVE = (0.03, 0.07)
H10_KINDS = ["recon_gap", "metric_drift", "restatement"]
S, M = 0, 1  # schema_only, semantic_layer
SCORES = ["composite", "composite_w", "worst_check", "finance_specific", "finance_w", "generic_dq", "completeness_only"]


class Data:
    """acc[ledger, version, prompt, repeat] plus the ledger table in the same order."""

    def __init__(self, ledgers: pd.DataFrame, accuracy: pd.DataFrame):
        self.reps = sorted(ledgers["rep"].unique())
        self.conds = [ledgers[ledgers["rep"] == r].reset_index(drop=True) for r in self.reps]
        n = len(self.conds[0])
        repeats = sorted(accuracy["repeat"].unique())
        acc = accuracy.set_index(["rep", "cond", "prompt", "repeat"])["accuracy"]
        idx = pd.MultiIndex.from_tuples([(r, c, p, k) for r, t in zip(self.reps, self.conds) for c in t["cond"]
                                         for p in ("schema_only", "semantic_layer") for k in repeats])
        vals = acc.reindex(idx).to_numpy()
        if np.isnan(vals).any() or len(acc) != len(idx):
            raise ValueError("accuracy.csv does not match ledgers.csv")
        self.acc = vals.reshape(len(self.reps), n, 2, len(repeats))
        self.kind = np.array([t["kind"] for t in self.conds])
        self.level = np.array([t["level"] for t in self.conds], float)
        self.bad = {s: np.array([(1 - t[s]).round(12) for t in self.conds]) for s in SCORES}
        self.clean = [int(np.flatnonzero(k == "clean")[0]) for k in self.kind]


def _views(d: Data, led: np.ndarray, reps: np.ndarray):
    """Clean accuracy [ledger, prompt] and accuracy loss [ledger, version, prompt], averaged over repeats."""
    a = d.acc[led][..., reps].mean(axis=-1)
    clean = a[np.arange(len(led)), [d.clean[i] for i in led]]
    return clean, clean[:, None, :] - a


def h9(d, led, reps):
    clean, _ = _views(d, led, reps)
    return float((clean[:, M] - clean[:, S]).mean())


def h10(d, led, reps):
    _, loss = _views(d, led, reps)
    k = np.isin(d.kind[led], H10_KINDS)
    return float((loss[..., M] - loss[..., S])[k].mean())


def h11(d, led, reps):
    _, loss = _views(d, led, reps)
    y = loss.mean(axis=-1).round(12).ravel()
    return _rho(d.bad["generic_dq"][led].ravel(), y) - _rho(d.bad["composite"][led].ravel(), y)


def h12(d, led, reps):
    _, loss = _views(d, led, reps)
    g = d.bad["generic_dq"][led] == 0
    return _rho(d.bad["finance_w"][led][g], loss[..., M].round(12)[g])


TESTS = [("H9", "clean accuracy, semantic layer minus schema only", h9),
         ("H10", "extra accuracy loss with the semantic layer (recon gap, metric drift, restatement)", h10),
         ("H11", "rho(generic_dq) - rho(composite), both prompts", h11),
         ("H12", "rho(finance_w) where generic_dq = 1, semantic layer", h12)]


def analyze(d: Data) -> list[dict]:
    n_led, n_rep = len(d.reps), d.acc.shape[-1]
    rng = np.random.default_rng(BOOT_SEED)
    draws = [(rng.integers(0, n_led, n_led), rng.integers(0, n_rep, n_rep)) for _ in range(B)]
    rows = []
    for tid, desc, fn in TESTS:
        point = fn(d, np.arange(n_led), np.arange(n_rep))
        boot = np.array([fn(d, *x) for x in draws])
        bad = int((~(boot > 0)).sum())  # an undefined statistic counts against the hypothesis
        ok = boot[~np.isnan(boot)]
        lo, hi = np.percentile(ok, [2.5, 97.5]) if len(ok) else (np.nan, np.nan)
        rows.append({"id": tid, "family": "primary", "desc": desc, "point": point, "lo": lo, "hi": hi,
                     "p": (1 + bad) / (B + 1) if not np.isnan(point) else 1.0})
    _holm(rows)
    for r in rows:
        ok = r["p_holm"] < ALPHA and (r["id"] != "H12" or r["point"] >= MIN_RHO)
        r["verdict"] = "inconclusive" if INCONCLUSIVE[0] <= r["p_holm"] <= INCONCLUSIVE[1] else ("yes" if ok else "no")
    return rows


def report(d: Data, rows: list[dict], by_question: pd.DataFrame, status: pd.DataFrame) -> str:
    n_led, n_rep = len(d.reps), d.acc.shape[-1]
    lines = ["# Confirmatory results (PREREGISTRATION_v3.md)", "",
             f"{d.acc.shape[0] * d.acc.shape[1]} ledger versions from {n_led} ledgers (seeds {d.reps[0]} to {d.reps[-1]}); "
             f"model {MODEL} through Claude Code; repeats completed: {n_rep}. Bootstrap over ledgers and repeats, B={B}, seed {BOOT_SEED}. "
             f"Holm at {ALPHA} across the four tests; Holm p from {INCONCLUSIVE[0]} to {INCONCLUSIVE[1]} is inconclusive.", "",
             "| Test | Statistic | Point | 95% interval | p (one-sided) | p (Holm) | Supported |", "|---|---|---|---|---|---|---|"]
    lines += [f"| {r['id']} | {r['desc']} | {r['point']:.3f} | [{r['lo']:.3f}, {r['hi']:.3f}] | {r['p']:.4f} | "
              f"{r['p_holm']:.4f} | {r['verdict']} |" for r in rows]
    lines += ["", f"H12 also requires a point estimate of at least {MIN_RHO:.2f}."]
    if n_rep == 1:
        lines.append("With one repeat, the intervals do not include how much the model's own answers vary from run to run.")
    lines += ["", "Everything below is descriptive, not a test.", "", "## Clean-ledger accuracy, with the range across repeats", "",
              "| Schema only | Semantic layer |", "|---|---|"]
    clean = np.array([d.acc[i, d.clean[i]] for i in range(n_led)]).mean(axis=0)  # prompt, repeat
    lines.append("| " + " | ".join(f"{clean[p].mean():.3f} ({clean[p].min():.3f} to {clean[p].max():.3f})" for p in (S, M)) + " |")
    _, loss = _views(d, np.arange(n_led), np.arange(n_rep))
    for p, title in ((S, "schema only"), (M, "semantic layer")):
        lines += ["", f"## Mean accuracy loss by defect and level, {title}", "",
                  "| Defect | " + " | ".join(f"{lv:.1%}" for lv in LEVELS) + " |", "|---" * (len(LEVELS) + 1) + "|"]
        for k in KINDS:
            cells = [loss[..., p][(d.kind == k) & (d.level == lv)] for lv in LEVELS]
            lines.append(f"| {k} | " + " | ".join(f"{c.mean():+.3f}" if len(c) else "" for c in cells) + " |")
    g = d.bad["generic_dq"] == 0
    lines += ["", f"## Rank correlation of each score with accuracy loss ({int(g.sum())} versions have generic_dq = 1)", "",
              "| Score | Schema only, all | Semantic layer, all | Schema only, generic_dq = 1 | Semantic layer, generic_dq = 1 |", "|---|---|---|---|---|"]
    y = loss.round(12)
    for s in SCORES:
        b = d.bad[s]
        lines.append(f"| {s} | " + " | ".join(f"{v:.2f}" for v in (_rho(b.ravel(), y[..., S].ravel()), _rho(b.ravel(), y[..., M].ravel()),
                                                                  _rho(b[g], y[..., S][g]), _rho(b[g], y[..., M][g]))) + " |")
    for title, t in (("Clean-ledger accuracy by question type", by_question), ("Reply status", status)):
        lines += ["", f"## {title}", "", "| " + " | ".join(t.columns) + " |", "|---" * len(t.columns) + "|"]
        lines += ["| " + " | ".join(f"{v:.3f}" if isinstance(v, float) else str(v) for v in row) + " |" for row in t.itertuples(index=False)]
    return "\n".join(lines) + "\n"


def run(out: str, check_seeds: bool = True) -> str:
    folder = Path(out)
    ledgers = pd.read_csv(folder / "ledgers.csv")
    if check_seeds and sorted(ledgers["rep"].unique().tolist()) != SEEDS:
        raise ValueError(f"expected ledger seeds 300-319, got {sorted(ledgers['rep'].unique().tolist())}")
    d = Data(ledgers, pd.read_csv(folder / "accuracy.csv"))
    text = report(d, analyze(d), pd.read_csv(folder / "clean_by_question.csv"), pd.read_csv(folder / "reply_status.csv"))
    (folder / "confirmatory_v3_summary.md").write_text(text, encoding="utf-8")
    return text


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results_v3")
    a = ap.parse_args()
    print(run(a.out))
