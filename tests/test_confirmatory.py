import numpy as np
import pandas as pd

from finready import confirmatory
from finready.checks import CHECKS


def _fake(n_rep=4, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for r in range(n_rep):
        for i in range(40):
            row = {"rep": r, "cond": f"c{i}", "kind": rng.choice(["recon_gap", "restatement", "lineage_break", "clean"]),
                   "level": float(rng.choice([0.05, 0.5]))}
            for c in CHECKS:
                row[f"s_{c}"] = float(rng.uniform(0.7, 1.0))
            row["generic_dq"] = float(rng.choice([1.0, 0.9]))
            row["finance_specific"] = float(rng.uniform(0.7, 1.0))
            row["composite"] = float(rng.uniform(0.7, 1.0))
            row["completeness_only"] = float(rng.uniform(0.9, 1.0))
            row["deg_gl"] = float(1 - row["finance_specific"] + rng.normal(0, 0.02))
            row["deg_mart"] = row["deg_gl"]
            rows.append(row)
    return pd.DataFrame(rows)


def test_confirmatory_runs_and_is_deterministic(tmp_path):
    confirmatory.B = 100
    p = tmp_path / "x.csv"
    _fake().to_csv(p, index=False)
    a = confirmatory.run(str(p), str(tmp_path / "a"))
    b = confirmatory.run(str(p), str(tmp_path / "b"))
    assert a == b and "H1a" in a and "H4 supported" in a


def test_h1_detects_planted_signal(tmp_path):
    confirmatory.B = 200
    p = tmp_path / "x.csv"
    _fake(n_rep=6).to_csv(p, index=False)
    txt = confirmatory.run(str(p), str(tmp_path / "o"))
    line = [l for l in txt.splitlines() if l.startswith("| H1a")][0]
    assert line.rstrip().endswith("| yes |")
