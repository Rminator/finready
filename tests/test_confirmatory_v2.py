import numpy as np
import pandas as pd
import pytest

from finready import confirmatory_v2 as v2
from finready.checks import CHECKS, FINANCE_SPECIFIC, WEIGHTS_V1


def _fake(n_rep=6, seed=0, rep_start=200):
    """Synthetic rows where degradation tracks finance_w (built from the s_ columns)."""
    rng = np.random.default_rng(seed)
    rows = []
    for r in range(rep_start, rep_start + n_rep):
        for i in range(40):
            row = {"rep": r, "cond": f"c{i}", "kind": rng.choice(["recon_gap", "restatement", "lineage_break", "clean"]),
                   "level": float(rng.choice([0.05, 0.5]))}
            for c in CHECKS:
                row[f"s_{c}"] = float(rng.uniform(0.7, 1.0))
            row["generic_dq"] = float(rng.choice([1.0, 0.9]))
            row["finance_specific"] = float(rng.uniform(0.7, 1.0))
            row["composite"] = float(rng.uniform(0.7, 1.0))
            row["completeness_only"] = float(rng.uniform(0.9, 1.0))
            fw = sum(WEIGHTS_V1[c] * row[f"s_{c}"] for c in FINANCE_SPECIFIC) / sum(WEIGHTS_V1[c] for c in FINANCE_SPECIFIC)
            row["deg_gl"] = float(1 - fw + rng.normal(0, 0.01))
            row["deg_mart"] = row["deg_gl"]
            rows.append(row)
    return pd.DataFrame(rows)


def test_hybrid_ranks_generic_first_then_finance():
    d = pd.DataFrame({"generic_dq": [1.0, 1.0, 0.9, 0.8], "finance_w": [1.0, 0.7, 1.0, 1.0]})
    assert list(v2.hybrid_badness(d)) == [0.0, 1.0, 2.0, 3.0]


def test_runs_deterministically_and_detects_planted_h5(tmp_path):
    v2.B = 200
    p = tmp_path / "x.csv"
    _fake().to_csv(p, index=False)
    a = v2.run(str(p), str(tmp_path / "a"), check_seeds=False)
    b = v2.run(str(p), str(tmp_path / "b"), check_seeds=False)
    assert a == b
    for tid in ("H1a", "H5a", "H6a", "H7a", "H8b"):
        assert f"| {tid} |" in a
    h5 = [l for l in a.splitlines() if l.startswith("| H5a")][0]
    assert h5.rstrip().endswith("| yes |")
    assert "Primary family" in a and "Secondary family" in a and "H4 supported" in a


def test_rejects_wrong_seeds(tmp_path):
    p = tmp_path / "x.csv"
    _fake(rep_start=100).to_csv(p, index=False)
    with pytest.raises(ValueError):
        v2.run(str(p), str(tmp_path / "o"))
