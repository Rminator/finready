"""Seeded, graded defect injectors. Each defect maps to one readiness check.

`level` is the approximate share of affected records (0 = clean). Data-level defects
are applied first, then the reporting mart is rebuilt from the damaged ledger (as a
real pipeline would), then mart-level defects (definition drift, lineage breaks).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .generator import Ledger, compute_metrics, rebuild_mart

KINDS = [
    "recon_gap", "metric_drift", "late_posting", "restatement",
    "lineage_break", "duplicates", "unit_currency", "missing",
]
# which readiness check each defect is designed to trip
KIND_TO_CHECK = {
    "recon_gap": "reconciliation", "metric_drift": "metric_consistency", "late_posting": "timeliness",
    "restatement": "restatement", "lineage_break": "lineage", "duplicates": "key_integrity",
    "unit_currency": "unit_currency", "missing": "completeness",
}
DATA_ORDER = ["missing", "unit_currency", "duplicates", "recon_gap", "restatement", "late_posting"]
MART_ORDER = ["metric_drift", "lineage_break"]
OPEN_PERIODS = 2


def _rng(seed: int, kind: str) -> np.random.Generator:
    return np.random.default_rng([seed, KINDS.index(kind)])


def _recon_gap(L: Ledger, level: float, rng) -> None:
    """GL lines lost or mis-posted relative to the sub-ledgers."""
    pick = rng.random(len(L.gl)) < level
    drop = pick & (rng.random(len(L.gl)) < 0.5)
    perturb = pick & ~drop
    gl = L.gl.copy()
    factor = rng.uniform(0.6, 1.4, len(gl))
    gl.loc[perturb, "amount"] = gl.loc[perturb, "amount"] * factor[perturb]
    L.gl = gl.loc[~drop].reset_index(drop=True)


def _late_posting(L: Ledger, level: float, rng) -> None:
    """Postings after the close deadline, more likely for late-month activity."""
    gl = L.gl.copy()
    pend = L.calendar.set_index("period")["period_end"]
    day = gl["posting_date"].dt.day.to_numpy() / 31.0
    pick = rng.random(len(gl)) < np.clip(level * 2 * day, 0, 1)
    shift = pd.to_timedelta(rng.integers(6, 26, len(gl)), unit="D")
    new = gl["period"].map(pend) + shift
    gl.loc[pick, "posting_date"] = new[pick]
    L.gl = gl


def _restatement(L: Ledger, level: float, rng) -> None:
    """Closed-period amounts changed with no change-log entry."""
    gl = L.gl.copy()
    closed = set(L.calendar["period"].iloc[:-OPEN_PERIODS])
    pick = gl["period"].isin(closed).to_numpy() & (rng.random(len(gl)) < level)
    gl.loc[pick, "amount"] = gl.loc[pick, "amount"] * rng.uniform(0.7, 1.3, int(pick.sum()))
    gl.loc[pick, "revision"] = 1
    L.gl = gl


def _duplicates(L: Ledger, level: float, rng) -> None:
    """Duplicated invoices and their GL lines (reconciles, but keys collide)."""
    pick = rng.random(len(L.invoices)) < level
    dup_inv = L.invoices.loc[pick]
    ids = set("GL-" + dup_inv["invoice_id"])
    dup_gl = L.gl[L.gl["entry_id"].isin(ids)]
    L.invoices = pd.concat([L.invoices, dup_inv], ignore_index=True)
    L.gl = pd.concat([L.gl, dup_gl], ignore_index=True)


def _unit_currency(L: Ledger, level: float, rng) -> None:
    """Half the affected invoices loaded in cents (x100); half left in EUR, unconverted."""
    inv = L.invoices.copy()
    gl = L.gl.copy()
    pick = rng.random(len(inv)) < level
    cents = pick & (rng.random(len(inv)) < 0.5)
    eur = pick & ~cents
    inv.loc[cents, "amount"] = inv.loc[cents, "amount"] * 100
    inv.loc[eur, "amount"] = inv.loc[eur, "amount"] * 0.92
    inv.loc[eur, "currency"] = "EUR"
    cents_ids = set("GL-" + inv.loc[cents, "invoice_id"])
    eur_ids = set("GL-" + inv.loc[eur, "invoice_id"])
    gl.loc[gl["entry_id"].isin(cents_ids), "amount"] *= 100
    gl.loc[gl["entry_id"].isin(eur_ids), "amount"] *= 0.92
    L.invoices, L.gl = inv, gl


def _missing(L: Ledger, level: float, rng) -> None:
    """Null amounts (carried to the GL), customer ids or regions on affected invoices."""
    inv = L.invoices.copy()
    gl = L.gl.copy()
    pick = rng.random(len(inv)) < level
    which = rng.integers(0, 3, len(inv))
    amt = pick & (which == 0)
    cus = pick & (which == 1)
    reg = pick & (which == 2)
    inv.loc[amt, "amount"] = np.nan
    inv.loc[cus, "customer_id"] = None
    inv.loc[reg, "region"] = None
    gl.loc[gl["entry_id"].isin(set("GL-" + inv.loc[amt, "invoice_id"])), "amount"] = np.nan
    gl.loc[gl["entry_id"].isin(set("GL-" + inv.loc[reg, "invoice_id"])), "region"] = None
    L.invoices, L.gl = inv, gl


def _metric_drift(L: Ledger, level: float, rng) -> None:
    """From some period onward the mart uses drifted definitions; `level` = share of periods affected."""
    periods = list(L.calendar["period"])
    k = int(round(level * len(periods)))
    if k <= 0:
        return
    affected = set(periods[-k:])
    alt = compute_metrics(L.gl, L.invoices, "drifted")
    mart = L.mart.copy()
    key = mart["period"].isin(affected)
    alt_idx = alt.set_index(["metric", "period"])["value"]
    mart.loc[key, "value"] = [alt_idx.get((m, p), np.nan) for m, p in zip(mart.loc[key, "metric"], mart.loc[key, "period"])]
    L.mart = mart


def _lineage_break(L: Ledger, level: float, rng) -> None:
    """Lineage rows dropped, and some surviving rows pointing at accounts that do not exist."""
    lin = L.lineage.copy()
    lin = lin.loc[rng.random(len(lin)) >= level].reset_index(drop=True)
    bad = rng.random(len(lin)) < level / 2
    lin.loc[bad, "account_id"] = 9999
    L.lineage = lin


_FUNCS = {
    "recon_gap": _recon_gap, "late_posting": _late_posting, "restatement": _restatement,
    "duplicates": _duplicates, "unit_currency": _unit_currency, "missing": _missing,
    "metric_drift": _metric_drift, "lineage_break": _lineage_break,
}


def inject_combined(ledger: Ledger, spec: dict[str, float], seed: int = 0) -> Ledger:
    """Return a damaged copy. spec maps defect kind -> level (share of affected records)."""
    unknown = set(spec) - set(KINDS)
    if unknown:
        raise ValueError(f"unknown defect kinds: {sorted(unknown)}")
    L = ledger.copy()
    for kind in DATA_ORDER:
        if spec.get(kind, 0) > 0:
            _FUNCS[kind](L, spec[kind], _rng(seed, kind))
    rebuild_mart(L)
    for kind in MART_ORDER:
        if spec.get(kind, 0) > 0:
            _FUNCS[kind](L, spec[kind], _rng(seed, kind))
    return L


def inject(ledger: Ledger, kind: str, level: float, seed: int = 0) -> Ledger:
    return inject_combined(ledger, {kind: level}, seed)
