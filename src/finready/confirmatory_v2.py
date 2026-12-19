"""Confirmatory analysis exactly as specified in PREREGISTRATION_v2.md.

Data:  python -m finready.experiment --reps 30 --rep-start 200 --out results_v2
Run:   python -m finready.confirmatory_v2 --csv results_v2/pilot_raw.csv --out results_v2
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .checks import FINANCE_SPECIFIC, WEIGHTS_V1
from .confirmatory import _rho
from .experiment import ensure_variants

B = 2000
BOOT_SEED = 2028
ALPHA = 0.05
H1_MIN_RHO = 0.10
H4_THRESHOLD = 0.01
INCONCLUSIVE = (0.03, 0.07)
EXPECTED_SEEDS = list(range(200, 230))


def add_v2_scores(df: pd.DataFrame) -> pd.DataFrame:
    df = ensure_variants(df)
    fin = [f"s_{c}" for c in FINANCE_SPECIFIC]
    df["finance_w"] = sum(WEIGHTS_V1[c] * df[f"s_{c}"] for c in FINANCE_SPECIFIC) / sum(WEIGHTS_V1[c] for c in FINANCE_SPECIFIC)
    df["finance_worst"] = df[fin].min(axis=1)
    return df


def hybrid_badness(d: pd.DataFrame) -> np.ndarray:
    """Dense rank, higher = worse: by generic_dq badness, ties broken by finance_w badness."""
    keys = np.column_stack([(1 - d["generic_dq"]).round(12), (1 - d["finance_w"]).round(12)])
    _, inv = np.unique(keys, axis=0, return_inverse=True)
    return inv.ravel().astype(float)


def badness(d: pd.DataFrame, score: str) -> np.ndarray:
    return hybrid_badness(d) if score == "hybrid_lex" else (1 - d[score]).to_numpy()


def _gen1(d: pd.DataFrame) -> pd.DataFrame:
    return d[d["generic_dq"] > 0.9999]


def _rho_score(d: pd.DataFrame, score: str, view: str) -> float:
    return _rho(badness(d, score), d[f"deg_{view}"].to_numpy())


def _diff(d: pd.DataFrame, a: str, b: str, view: str, subset_gen1: bool) -> float:
    s = _gen1(d) if subset_gen1 else d
    return _rho_score(s, a, view) - _rho_score(s, b, view)


def _bootstrap(df: pd.DataFrame, fn) -> np.ndarray:
    rng = np.random.default_rng(BOOT_SEED)
    reps = df["rep"].unique()
    groups = {r: df[df["rep"] == r] for r in reps}
    out = []
    for _ in range(B):
        pick = rng.choice(reps, len(reps), replace=True)
        out.append(fn(pd.concat([groups[r] for r in pick], ignore_index=True)))
    return np.array(out, float)


def _tests() -> list[tuple]:
    """(id, family, description, statistic function, is_h1)."""
    t = []
    for view, s in (("gl", "a"), ("mart", "b")):
        t.append((f"H1{s}", "primary", f"finance_specific badness vs degradation, gen1 ({view})",
                  lambda d, v=view: _rho_score(_gen1(d), "finance_specific", v), True))
    for view, s in (("gl", "a"), ("mart", "b")):
        t.append((f"H5{s}", "primary", f"rho(finance_w) - rho(finance_specific), gen1 ({view})",
                  lambda d, v=view: _diff(d, "finance_w", "finance_specific", v, True), False))
    for view, s in (("gl", "a"), ("mart", "b")):
        t.append((f"H6{s}", "primary", f"rho(hybrid_lex) - rho(generic_dq), all ({view})",
                  lambda d, v=view: _diff(d, "hybrid_lex", "generic_dq", v, False), False))
    for view, s in (("gl", "a"), ("mart", "b")):
        t.append((f"H7{s}", "secondary", f"rho(worst_check) - rho(composite), all ({view})",
                  lambda d, v=view: _diff(d, "worst_check", "composite", v, False), False))
    for view, s in (("gl", "a"), ("mart", "b")):
        t.append((f"H8{s}", "secondary", f"rho(finance_worst) - rho(finance_specific), gen1 ({view})",
                  lambda d, v=view: _diff(d, "finance_worst", "finance_specific", v, True), False))
    return t


def _holm(rows: list[dict]) -> None:
    for fam in {r["family"] for r in rows}:
        sub = sorted((r for r in rows if r["family"] == fam), key=lambda r: r["p"])
        m, running = len(sub), 0.0
        for rank, r in enumerate(sub):
            running = max(running, min(1.0, (m - rank) * r["p"]))
            r["p_holm"] = running


def run(csv: str, out: str, check_seeds: bool = True) -> str:
    df = add_v2_scores(pd.read_csv(csv))
    if check_seeds and sorted(df["rep"].unique().tolist()) != EXPECTED_SEEDS:
        raise ValueError(f"expected replicate seeds 200-229, got {sorted(df['rep'].unique().tolist())}")
    rows = []
    for tid, fam, desc, fn, is_h1 in _tests():
        point = fn(df)
        boot = _bootstrap(df, fn)
        boot = boot[~np.isnan(boot)]
        p = (1 + int((boot <= 0).sum())) / (len(boot) + 1)
        rows.append({"id": tid, "family": fam, "desc": desc, "point": point, "lo": float(np.percentile(boot, 2.5)),
                     "hi": float(np.percentile(boot, 97.5)), "p": p, "h1": is_h1})
    _holm(rows)
    for r in rows:
        ok = r["p_holm"] < ALPHA and (r["point"] >= H1_MIN_RHO if r["h1"] else True)
        lo, hi = INCONCLUSIVE
        r["verdict"] = "inconclusive" if lo <= r["p_holm"] <= hi else ("yes" if ok else "no")

    h4 = []
    for kind in ("restatement", "lineage_break"):
        s = df[(df["kind"] == kind) & (df["level"] == 0.5)]
        h4.append((kind, float(s["deg_gl"].mean()), float(s["deg_mart"].mean())))
    h4_ok = all(abs(g) < H4_THRESHOLD and abs(m) < H4_THRESHOLD for _, g, m in h4)

    n_rep = df["rep"].nunique()
    lines = ["# Confirmatory results (PREREGISTRATION_v2.md)", "",
             f"{len(df)} conditions from {n_rep} replicate ledgers (seeds {df['rep'].min()} to {df['rep'].max()}). "
             f"Cluster bootstrap over replicates, B={B}, seed {BOOT_SEED}. Holm at alpha {ALPHA} within each family. "
             f"Holm p between {INCONCLUSIVE[0]} and {INCONCLUSIVE[1]} is reported as inconclusive.", ""]
    for fam in ("primary", "secondary"):
        lines += [f"## {fam.capitalize()} family", "",
                  "| Test | Statistic | Point | 95% interval | p (one-sided) | p (Holm) | Supported |", "|---|---|---|---|---|---|---|"]
        for r in rows:
            if r["family"] == fam:
                lines.append(f"| {r['id']} | {r['desc']} | {r['point']:.3f} | [{r['lo']:.3f}, {r['hi']:.3f}] | "
                             f"{r['p']:.4f} | {r['p_holm']:.4f} | {r['verdict']} |")
        lines.append("")
    lines += ["H1 also requires a point estimate of at least 0.10. H7 and H8 were registered with the expectation that they would NOT be supported.", "",
              f"## H4 (descriptive): defects that do not hurt (level 0.5; threshold {H4_THRESHOLD})", "",
              "| Defect | mean degradation gl | mean degradation mart |", "|---|---|---|"]
    lines += [f"| {k} | {g:+.4f} | {m:+.4f} |" for k, g, m in h4]
    lines += ["", f"H4 supported: {'yes' if h4_ok else 'no'}", "",
              "## Overall rho by score (descriptive)", "", "| Score | rho gl (all) | rho mart (all) | rho gl (gen1) | rho mart (gen1) |",
              "|---|---|---|---|---|"]
    g1 = _gen1(df)
    for v in ("composite", "composite_w", "worst_check", "finance_specific", "finance_w", "finance_worst",
              "generic_dq", "completeness_only", "hybrid_lex"):
        lines.append(f"| {v} | {_rho_score(df, v, 'gl'):.2f} | {_rho_score(df, v, 'mart'):.2f} | "
                     f"{_rho_score(g1, v, 'gl'):.2f} | {_rho_score(g1, v, 'mart'):.2f} |")
    text = "\n".join(lines) + "\n"
    Path(out).mkdir(parents=True, exist_ok=True)
    (Path(out) / "confirmatory_v2_summary.md").write_text(text)
    return text


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    print(run(a.csv, a.out))
