"""Synthetic finance ledger with known ground truth.

Everything here is generated from a random seed: no real company data is used.
The clean ledger is internally consistent by construction (sub-ledgers reconcile
to the general ledger, the reporting mart equals the canonical metric
definitions, every posting lands inside the close window), so any departure
measured later is a known, injected defect.
"""
from __future__ import annotations

from dataclasses import dataclass, fields

import numpy as np
import pandas as pd

PRODUCTS = {"alpha": (4000, 1.0), "beta": (4010, 1.6), "gamma": (4020, 0.7)}
PRODUCT_P = [0.5, 0.3, 0.2]
REGIONS = ["NA", "EU", "APAC"]
REGION_P = [0.55, 0.25, 0.20]
REV_ACCTS = [4000, 4010, 4020]
COGS_ACCTS = [5000, 5010]
OPEX_ACCTS = [6000, 6010, 6020]
ACCOUNT_NAMES = {
    4000: "revenue_alpha", 4010: "revenue_beta", 4020: "revenue_gamma",
    5000: "hosting", 5010: "support",
    6000: "payroll", 6010: "marketing", 6020: "general_admin",
}
CLOSE_DAYS = 5  # books close this many days after period end

# Governed metric definitions (the "semantic layer"): text plus the accounts each metric reads.
METRIC_CATALOG = {
    "revenue": {
        "definition": "Sum of general-ledger revenue accounts (4000, 4010, 4020) for the period.",
        "accounts": REV_ACCTS,
    },
    "cogs": {
        "definition": "Sum of general-ledger cost-of-revenue accounts (5000, 5010) for the period.",
        "accounts": COGS_ACCTS,
    },
    "opex": {
        "definition": "Sum of general-ledger operating-expense accounts (6000, 6010, 6020) for the period.",
        "accounts": OPEX_ACCTS,
    },
    "gross_margin_pct": {
        "definition": "(revenue - cogs) / revenue for the period.",
        "accounts": REV_ACCTS + COGS_ACCTS,
    },
    "operating_income": {
        "definition": "revenue - cogs - opex for the period.",
        "accounts": REV_ACCTS + COGS_ACCTS + OPEX_ACCTS,
    },
    "avg_invoice_value": {
        "definition": "revenue divided by the number of distinct invoices posted to revenue accounts in the period.",
        "accounts": REV_ACCTS,
    },
    "active_customers": {
        "definition": "Count of distinct customer_id with at least one invoice dated in the period.",
        "accounts": [],
    },
}
METRICS = list(METRIC_CATALOG)


@dataclass
class Ledger:
    accounts: pd.DataFrame
    customers: pd.DataFrame
    invoices: pd.DataFrame   # revenue sub-ledger
    bills: pd.DataFrame      # expense sub-ledger
    gl: pd.DataFrame         # general ledger
    change_log: pd.DataFrame  # documented restatements
    mart: pd.DataFrame       # reporting mart: metric, period, value
    lineage: pd.DataFrame    # metric -> account_id
    calendar: pd.DataFrame   # period, period_start, period_end, close_deadline

    def copy(self) -> "Ledger":
        return Ledger(**{f.name: getattr(self, f.name).copy() for f in fields(self)})


def compute_metrics(gl: pd.DataFrame, invoices: pd.DataFrame, variant: str = "canonical") -> pd.DataFrame:
    """Compute the metric catalog by period. variant='drifted' applies plausible-but-wrong
    definitions (the kind that creep in after a metric change) and is used only by the injector."""
    drifted = variant == "drifted"
    periods = sorted(set(gl["period"].dropna().unique()) | set(invoices["period"].dropna().unique()))

    def by_period(mask_accts):
        s = gl[gl["account_id"].isin(mask_accts)].groupby("period")["amount"].sum()
        return s.reindex(periods).fillna(0.0)

    rev = by_period([4000, 4010] if drifted else REV_ACCTS)
    cogs = by_period(COGS_ACCTS + ([6010] if drifted else []))
    opex = by_period([a for a in OPEX_ACCTS if not (drifted and a == 6010)])
    rev_entries = gl[gl["account_id"].isin(REV_ACCTS)]
    n_inv = rev_entries.groupby("period")["source_id"].nunique().reindex(periods).fillna(0.0)
    full_rev = by_period(REV_ACCTS)
    cust = invoices.groupby("period")["customer_id"].nunique().reindex(periods).fillna(0.0)
    n_invoice_rows = invoices.groupby("period")["invoice_id"].size().reindex(periods).fillna(0.0)

    with np.errstate(divide="ignore", invalid="ignore"):
        gm = ((rev - cogs) / rev).replace([np.inf, -np.inf], np.nan).fillna(0.0)
        if drifted:
            avg_inv = (full_rev / cust).replace([np.inf, -np.inf], np.nan).fillna(0.0)  # per customer, mislabeled
            active = n_invoice_rows  # counts invoices, not distinct customers
        else:
            avg_inv = (full_rev / n_inv).replace([np.inf, -np.inf], np.nan).fillna(0.0)
            active = cust
    out = {
        "revenue": rev, "cogs": cogs, "opex": opex, "gross_margin_pct": gm,
        "operating_income": rev - cogs - opex, "avg_invoice_value": avg_inv, "active_customers": active,
    }
    frames = [pd.DataFrame({"metric": m, "period": periods, "value": out[m].values}) for m in METRICS]
    return pd.concat(frames, ignore_index=True)


def make_lineage() -> pd.DataFrame:
    rows = [(m, a) for m, d in METRIC_CATALOG.items() for a in d["accounts"]]
    return pd.DataFrame(rows, columns=["metric", "account_id"])


def rebuild_mart(ledger: Ledger) -> Ledger:
    ledger.mart = compute_metrics(ledger.gl, ledger.invoices, "canonical")
    return ledger


def generate_ledger(seed: int = 0, months: int = 36, start: str = "2023-01", n_customers: int = 400) -> Ledger:
    rng = np.random.default_rng(seed)
    periods = pd.period_range(start, periods=months, freq="M")
    cal = pd.DataFrame({
        "period": periods.astype(str),
        "period_start": periods.start_time.normalize(),
        "period_end": periods.end_time.normalize(),
    })
    cal["close_deadline"] = cal["period_end"] + pd.Timedelta(days=CLOSE_DAYS)

    acct_rows = []
    prod_of = {v[0]: k for k, v in PRODUCTS.items()}
    for aid, name in ACCOUNT_NAMES.items():
        typ = "revenue" if aid < 5000 else ("cogs" if aid < 6000 else "opex")
        acct_rows.append((aid, name, typ, prod_of.get(aid)))
    accounts = pd.DataFrame(acct_rows, columns=["account_id", "name", "type", "product"])
    customers = pd.DataFrame({"customer_id": [f"C{i:04d}" for i in range(n_customers)]})

    inv_parts, bill_parts = [], []
    inv_n = bill_n = 0
    for t, p in enumerate(periods):
        season = 1 + 0.18 * np.sin(2 * np.pi * (p.month - 3) / 12)
        n = max(20, int(round(100 * (1 + 0.012 * t) * season * (1 + rng.normal(0, 0.03)))))
        day = rng.integers(1, p.days_in_month + 1, n)
        prod = rng.choice(list(PRODUCTS), n, p=PRODUCT_P)
        mult = np.array([PRODUCTS[x][1] for x in prod])
        amt = np.round(rng.lognormal(np.log(2500), 0.5, n) * mult, 2)
        inv_parts.append(pd.DataFrame({
            "invoice_id": [f"INV-{inv_n + i:07d}" for i in range(n)],
            "customer_id": customers["customer_id"].to_numpy()[rng.integers(0, n_customers, n)],
            "product": prod,
            "region": rng.choice(REGIONS, n, p=REGION_P),
            "invoice_date": pd.to_datetime(p.start_time.normalize()) + pd.to_timedelta(day - 1, unit="D"),
            "amount": amt,
            "currency": "USD",
            "period": str(p),
        }))
        inv_n += n
        month_rev = amt.sum()
        spec = {
            5000: (0.22 * month_rev * (1 + rng.normal(0, 0.03)), 12),
            5010: (0.15 * month_rev * (1 + rng.normal(0, 0.03)), 10),
            6000: (120000 * (1 + 0.008 * t) * (1 + rng.normal(0, 0.01)), 2),
            6010: (40000 * (1 + rng.normal(0, 0.15)), 6),
            6020: (25000 * (1 + 0.005 * t) * (1 + rng.normal(0, 0.03)), 8),
        }
        for acct, (total, k) in spec.items():
            shares = rng.dirichlet(np.full(k, 8.0))
            bday = rng.integers(1, p.days_in_month + 1, k)
            bill_parts.append(pd.DataFrame({
                "bill_id": [f"BILL-{bill_n + i:07d}" for i in range(k)],
                "vendor_id": [f"V{rng.integers(0, 60):03d}" for _ in range(k)],
                "account_id": acct,
                "bill_date": pd.to_datetime(p.start_time.normalize()) + pd.to_timedelta(bday - 1, unit="D"),
                "amount": np.round(total * shares, 2),
                "currency": "USD",
                "period": str(p),
            }))
            bill_n += k
    invoices = pd.concat(inv_parts, ignore_index=True)
    bills = pd.concat(bill_parts, ignore_index=True)

    pend = cal.set_index("period")["period_end"]

    def posting(dates, periods_):
        lag = pd.to_timedelta(rng.integers(0, 3, len(dates)), unit="D")
        cap = periods_.map(pend) + pd.Timedelta(days=CLOSE_DAYS - 1)
        return pd.concat([dates + lag, cap], axis=1).min(axis=1)

    acct_of_prod = {k: v[0] for k, v in PRODUCTS.items()}
    gl_inv = pd.DataFrame({
        "entry_id": "GL-" + invoices["invoice_id"],
        "source_id": invoices["invoice_id"],
        "source_type": "invoice",
        "account_id": invoices["product"].map(acct_of_prod),
        "period": invoices["period"],
        "posting_date": posting(invoices["invoice_date"], invoices["period"]),
        "amount": invoices["amount"],
        "product": invoices["product"],
        "region": invoices["region"],
        "revision": 0,
    })
    gl_bill = pd.DataFrame({
        "entry_id": "GL-" + bills["bill_id"],
        "source_id": bills["bill_id"],
        "source_type": "bill",
        "account_id": bills["account_id"],
        "period": bills["period"],
        "posting_date": posting(bills["bill_date"], bills["period"]),
        "amount": bills["amount"],
        "product": None,
        "region": None,
        "revision": 0,
    })
    gl = pd.concat([gl_inv, gl_bill], ignore_index=True)
    change_log = pd.DataFrame({"entry_id": pd.Series(dtype="object"), "old_amount": pd.Series(dtype="float64"),
                               "new_amount": pd.Series(dtype="float64")})
    ledger = Ledger(accounts, customers, invoices, bills, gl, change_log,
                    pd.DataFrame(), make_lineage(), cal)
    return rebuild_mart(ledger)


def revenue_series(ledger: Ledger) -> pd.Series:
    """Monthly revenue from the full general ledger (use on the clean ledger for ground truth)."""
    g = ledger.gl[ledger.gl["account_id"].isin(REV_ACCTS)]
    s = g.groupby("period")["amount"].sum()
    return s.reindex(ledger.calendar["period"]).fillna(0.0)
