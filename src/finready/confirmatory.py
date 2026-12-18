"""Confirmatory analysis exactly as specified in PREREGISTRATION.md v1.

Run:  python -m finready.confirmatory --csv results_confirmatory/pilot_raw.csv --out results_confirmatory
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from .experiment import ensure_variants

B = 2000
BOOT_SEED = 2027
ALPHA = 0.05
H1_MIN_RHO = 0.10
H4_THRESHOLD = 0.01


def _rho(x, y) -> float:
    if np.std(x) == 0 or np.std(y) == 0:
        return float("nan")
    return float(spearmanr(x, y).statistic)


def _stat_h1(d: pd.DataFrame, view: str) -> float:
    g = d[d["generic_dq"] > 0.9999]
    return _rho(1 - g["finance_specific"], g[f"deg_{view}"])


def _stat_diff(d: pd.DataFrame, a: str, b: str, view: str) -> float:
    return _rho(1 - d[a], d[f"deg_{view}"]) - _rho(1 - d[b], d[f"deg_{view}"])


def _bootstrap(df: pd.DataFrame, fn) -> np.ndarray:
    rng = np.random.default_rng(BOOT_SEED)
    reps = df["rep"].unique()
    groups = {r: df[df["rep"] == r] for r in reps}
    out = []
    for _ in range(B):
        pick = rng.choice(reps, len(reps), replace=True)
        v = fn(pd.concat([groups[r] for r in pick], ignore_index=True))
        out.append(v)
    return np.array(out, float)


def run(csv: str, out: str) -> str:
    df = ensure_variants(pd.read_csv(csv))
    tests = []
    for view in ("gl", "mart"):
        tests.append((f"H1{'a' if view == 'gl' else 'b'}", f"finance_specific badness vs degradation among generic_dq==1 ({view})",
                      lambda d, v=view: _stat_h1(d, v), "rho", True))
    for view in ("gl", "mart"):
        tests.append((f"H2{'a' if view == 'gl' else 'b'}", f"rho(composite_w) - rho(generic_dq) ({view})",
                      lambda d, v=view: _stat_diff(d, "composite_w", "generic_dq", v), "diff", False))
    for view in ("gl", "mart"):
        tests.append((f"H3{'a' if view == 'gl' else 'b'}", f"rho(composite_w) - rho(completeness_only) ({view})",
                      lambda d, v=view: _stat_diff(d, "composite_w", "completeness_only", v), "diff", False))
    rows = []
    for name, desc, fn, _, is_h1 in tests:
        point = fn(df)
        boot = _bootstrap(df, fn)
        boot = boot[~np.isnan(boot)]
        p = (1 + int((boot <= 0).sum())) / (len(boot) + 1)
        rows.append({"id": name, "desc": desc, "point": point, "lo": float(np.percentile(boot, 2.5)),
                     "hi": float(np.percentile(boot, 97.5)), "p": p, "h1": is_h1})
    order = sorted(range(len(rows)), key=lambda i: rows[i]["p"])
    m = len(rows)
    running = 0.0
    for rank, i in enumerate(order):
        adj = min(1.0, (m - rank) * rows[i]["p"])
        running = max(running, adj)
        rows[i]["p_holm"] = running
    for r in rows:
        ok = r["p_holm"] < ALPHA and (r["point"] >= H1_MIN_RHO if r["h1"] else True)
        r["supported"] = bool(ok)

    h4 = []
    for kind in ("restatement", "lineage_break"):
        s = df[(df["kind"] == kind) & (df["level"] == 0.5)]
        h4.append((kind, float(s["deg_gl"].mean()), float(s["deg_mart"].mean())))
    h4_ok = all(abs(g) < H4_THRESHOLD and abs(m_) < H4_THRESHOLD for _, g, m_ in h4)

    lines = ["# Confirmatory results (PREREGISTRATION.md v1)", "",
             f"{len(df)} conditions from {df['rep'].nunique()} replicate ledgers (seeds {df['rep'].min()} to {df['rep'].max()}). "
             f"Cluster bootstrap over replicates, B={B}, Holm across six tests at alpha {ALPHA}. Ten clusters: intervals are approximate.", "",
             "| Test | Statistic | Point | 95% interval | p (one-sided) | p (Holm) | Supported |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['id']} | {r['desc']} | {r['point']:.3f} | [{r['lo']:.3f}, {r['hi']:.3f}] | {r['p']:.4f} | {r['p_holm']:.4f} | {'yes' if r['supported'] else 'no'} |")
    lines += ["", "H1 also requires a point estimate of at least 0.10. H2 was registered with the expectation that it would NOT be supported.", "",
              f"## H4: defects that do not hurt (level 0.5; threshold {H4_THRESHOLD})", "",
              "| Defect | mean degradation gl | mean degradation mart |", "|---|---|---|"]
    lines += [f"| {k} | {g:+.4f} | {m_:+.4f} |" for k, g, m_ in h4]
    lines += ["", f"H4 supported: {'yes' if h4_ok else 'no'}", "",
              "## Overall rho by score (descriptive, all conditions)", "", "| Score | rho gl | rho mart |", "|---|---|---|"]
    for v in ("composite", "composite_w", "worst_check", "finance_specific", "generic_dq", "completeness_only"):
        lines.append(f"| {v} | {_rho(1 - df[v], df['deg_gl']):.2f} | {_rho(1 - df[v], df['deg_mart']):.2f} |")
    text = "\n".join(lines) + "\n"
    Path(out).mkdir(parents=True, exist_ok=True)
    (Path(out) / "confirmatory_summary.md").write_text(text)
    return text


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    print(run(a.csv, a.out))
