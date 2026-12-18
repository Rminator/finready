"""Pilot experiment: does a readiness score predict forecast degradation under injected defects?

Run:  python -m finready.experiment --reps 5 --out results
Outputs: results/pilot_raw.csv, results/pilot_summary.md, results/score_vs_degradation.png
"""
from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from .checks import CHECKS, FINANCE_SPECIFIC, readiness_report
from .forecasting import MODELS, evaluate
from .generator import generate_ledger, revenue_series
from .injectors import KIND_TO_CHECK, KINDS, inject_combined

LEVELS = [0.05, 0.1, 0.2, 0.35, 0.5]
N_COMBOS = 12
SCORE_VARIANTS = ["composite", "composite_w", "worst_check", "finance_specific", "generic_dq", "completeness_only"]


def _conditions(rep: int) -> list[dict]:
    conds = [{"cond": "clean", "kind": "clean", "level": 0.0, "spec": {}}]
    for k in KINDS:
        for lv in LEVELS:
            conds.append({"cond": f"{k}@{lv}", "kind": k, "level": lv, "spec": {k: lv}})
    rng = np.random.default_rng(1000 + rep)
    for j in range(N_COMBOS):
        n = int(rng.integers(2, 5))
        kinds = rng.choice(KINDS, n, replace=False)
        spec = {str(k): float(rng.choice(LEVELS)) for k in kinds}
        conds.append({"cond": f"combo{j}", "kind": "combo", "level": float(np.mean(list(spec.values()))), "spec": spec})
    return conds


def _run_rep(rep: int) -> list[dict]:
    clean = generate_ledger(seed=rep)
    truth = revenue_series(clean)
    base = evaluate(clean, truth).set_index(["view", "model"])["smape"]
    rows = []
    for c in _conditions(rep):
        L = inject_combined(clean, c["spec"], seed=rep) if c["spec"] else clean
        rep_ = readiness_report(L)
        ev = evaluate(L, truth).set_index(["view", "model"])["smape"]
        deg = ev - base
        row = {"rep": rep, "cond": c["cond"], "kind": c["kind"], "level": c["level"], "spec": json.dumps(c["spec"], sort_keys=True)}
        for chk in CHECKS:
            row[f"s_{chk}"] = rep_["scores"][chk]
        for v in SCORE_VARIANTS:
            row[v] = rep_[v]
        for view in ("gl", "mart"):
            row[f"deg_{view}"] = float(deg.loc[view].mean())
            for m in MODELS:
                row[f"deg_{view}_{m}"] = float(deg.loc[(view, m)])
        rows.append(row)
    return rows


def run(reps: int = 5, out: str = "results", procs: int = 2, rep_start: int = 0) -> pd.DataFrame:
    Path(out).mkdir(parents=True, exist_ok=True)
    with Pool(procs) as pool:
        parts = pool.map(_run_rep, range(rep_start, rep_start + reps))
    df = pd.DataFrame([r for p in parts for r in p])
    df.to_csv(Path(out) / "pilot_raw.csv", index=False)
    return df


def _rho(x, y) -> tuple[float, float]:
    if np.nanstd(x) == 0 or np.nanstd(y) == 0:
        return float("nan"), float("nan")
    r = spearmanr(x, y)
    return float(r.statistic), float(r.pvalue)


def ensure_variants(df: pd.DataFrame) -> pd.DataFrame:
    from .checks import WEIGHTS_V1
    df = df.copy()
    if "composite_w" not in df:
        df["composite_w"] = sum(WEIGHTS_V1[c] * df[f"s_{c}"] for c in CHECKS) / sum(WEIGHTS_V1.values())
    if "worst_check" not in df:
        df["worst_check"] = df[[f"s_{c}" for c in CHECKS]].min(axis=1)
    return df


def analyze(df: pd.DataFrame, out: str = "results") -> str:
    df = ensure_variants(df)
    lines = ["# Pilot results (synthetic ledgers; forecasting task only)", ""]
    n_rep = df["rep"].nunique()
    lines += [f"{len(df)} ledger conditions = {n_rep} replicate ledgers x (1 clean + {len(KINDS)} defects x {len(LEVELS)} levels + {N_COMBOS} random combinations).",
              "Degradation = mean sMAPE (over 3 forecasting models x 8 rolling origins) minus the same replicate's clean sMAPE, "
              "measured against clean ground truth. Score 'badness' = 1 - score.", ""]
    lines += ["## Overall: does badness rank forecast damage? (Spearman rho, all conditions)", "",
              "| Score | view=gl rho (p) | view=mart rho (p) |", "|---|---|---|"]
    for v in SCORE_VARIANTS:
        bad = 1 - df[v]
        a, b = _rho(bad, df["deg_gl"]), _rho(bad, df["deg_mart"])
        lines.append(f"| {v} | {a[0]:.2f} ({a[1]:.1g}) | {b[0]:.2f} ({b[1]:.1g}) |")
    lines += ["", "## Per defect: target-check badness vs degradation within that defect family", "",
              "| Defect | check | rho gl | rho mart | mean degradation at level 0.5 (gl / mart) | mean degradation at 0.05 (gl / mart) |", "|---|---|---|---|---|---|"]
    for k in KINDS:
        sub = df[df["kind"] == k]
        bad = 1 - sub[f"s_{KIND_TO_CHECK[k]}"]
        g, m = _rho(bad, sub["deg_gl"]), _rho(bad, sub["deg_mart"])
        hi, lo = sub[sub["level"] == 0.5], sub[sub["level"] == 0.05]
        lines.append(f"| {k} | {KIND_TO_CHECK[k]} | {g[0]:.2f} | {m[0]:.2f} | {hi['deg_gl'].mean():+.3f} / {hi['deg_mart'].mean():+.3f} | {lo['deg_gl'].mean():+.3f} / {lo['deg_mart'].mean():+.3f} |")
    lines += ["", "## Combined-defect conditions only", "", "| Score | rho gl | rho mart |", "|---|---|---|"]
    cmb = df[df["kind"] == "combo"]
    for v in SCORE_VARIANTS:
        bad = 1 - cmb[v]
        a, b = _rho(bad, cmb["deg_gl"]), _rho(bad, cmb["deg_mart"])
        lines.append(f"| {v} | {a[0]:.2f} | {b[0]:.2f} |")
    sub = df[df["generic_dq"] > 0.9999]
    lines += ["", f"## Incremental value: ledgers where the generic-DQ score is a perfect 1.0 (n={len(sub)})", "",
              "These ledgers carry only defects the generic checks cannot see (reconciliation, definition drift, late postings, "
              "undocumented restatements, lineage breaks), so any damage ranking here comes from the finance-specific checks.", "",
              "| Score | rho gl | rho mart |", "|---|---|---|"]
    ex = sub.assign(
        worst_check=sub[[f"s_{c}" for c in CHECKS]].min(axis=1),
        finance_worst=sub[[f"s_{c}" for c in FINANCE_SPECIFIC]].min(axis=1))
    for v in ("composite", "finance_specific"):
        a, b = _rho(1 - ex[v], ex["deg_gl"]), _rho(1 - ex[v], ex["deg_mart"])
        lines.append(f"| {v} | {a[0]:.2f} | {b[0]:.2f} |")
    lines += ["", "Mean degradation by defect among these ledgers (gl / mart): " + "; ".join(
        f"{k} {g.deg_gl.mean():+.3f}/{g.deg_mart.mean():+.3f}" for k, g in sub.groupby("kind")) + ".", ""]
    full = df.assign(
        worst_check=df[[f"s_{c}" for c in CHECKS]].min(axis=1),
        finance_worst=df[[f"s_{c}" for c in FINANCE_SPECIFIC]].min(axis=1))
    lines += ["## Exploratory, post-hoc (NOT pre-registered): alternative aggregations over all conditions", "",
              "| Score | rho gl | rho mart |", "|---|---|---|"]
    for v in ("worst_check", "finance_worst"):
        a, b = _rho(1 - full[v], full["deg_gl"]), _rho(1 - full[v], full["deg_mart"])
        lines.append(f"| {v} (1 - minimum over checks) | {a[0]:.2f} | {b[0]:.2f} |")
    lines += ["", "Chosen after seeing the data; to be pre-registered and re-tested on fresh seeds before any claim.", ""]
    lines += ["", "## Limits of this pilot", "",
              "- Defects and checks were co-designed, so per-defect agreement is partly by construction; the informative comparison is composite vs baselines and the defects that do not hurt.",
              "- Synthetic data only; five replicate ledgers; one forecasting task; no LLM question-answering results yet.",
              "- A Jouseau-style performance-based score is not implemented here; the baselines are completeness-only and a generic-DQ mean (completeness, key integrity, unit/currency)."]
    text = "\n".join(lines) + "\n"
    (Path(out) / "pilot_summary.md").write_text(text)
    _plot(df, out)
    return text


def _plot(df: pd.DataFrame, out: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=False)
    for ax, (v, title) in zip(axes, (("composite", "Finance composite (8 checks)"), ("completeness_only", "Completeness-only baseline"))):
        ax.scatter(1 - df[v], df["deg_gl"].clip(lower=-0.05), s=10, alpha=0.5)
        ax.set_yscale("symlog", linthresh=0.05)
        ax.set_xlabel("1 - score")
        ax.set_title(title)
    axes[0].set_ylabel("forecast degradation (sMAPE increase, symlog)")
    fig.tight_layout()
    fig.savefig(Path(out) / "score_vs_degradation.png", dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--out", default="results")
    ap.add_argument("--procs", type=int, default=2)
    ap.add_argument("--rep-start", type=int, default=0, help="first replicate seed (v1 confirmatory run uses 100)")
    ap.add_argument("--from-csv", action="store_true", help="re-analyze an existing pilot_raw.csv without rerunning")
    a = ap.parse_args()
    d = pd.read_csv(Path(a.out) / "pilot_raw.csv") if a.from_csv else run(a.reps, a.out, a.procs, a.rep_start)
    print(analyze(d, a.out))
