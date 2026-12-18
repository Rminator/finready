"""Question-answering harness for AI-assisted analytics over a (possibly damaged) ledger.

A model gets a prompt plus a natural-language question and must return ONE SQLite query.
The query is executed against the damaged ledger and the result is scored against ground
truth computed from the CLEAN ledger. Two prompt conditions:
  * "schema_only"    : table schemas only
  * "semantic_layer" : schemas + governed metric definitions + the reporting mart table

Bring your own model: pass `model_fn(prompt: str, question: str) -> str` (SQL text).
`reference_model` below is a deterministic, rule-based calibration stand-in. It is NOT
a language model and says nothing about LLM behaviour; it exists to test the harness.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from typing import Callable

import numpy as np
import pandas as pd

from .generator import METRIC_CATALOG, REV_ACCTS, Ledger, compute_metrics

TEMPLATES = ["revenue", "gross_margin_pct", "operating_income", "active_customers",
             "avg_invoice_value", "top_product", "revenue_region", "mom_growth_pct"]
TEXT = {
    "revenue": "What was total revenue in {period}?",
    "gross_margin_pct": "What was the gross margin (as a fraction, not a percentage) in {period}?",
    "operating_income": "What was operating income in {period}?",
    "active_customers": "How many active customers did we have in {period}?",
    "avg_invoice_value": "What was the average invoice value in {period}?",
    "top_product": "Which product (alpha, beta or gamma) had the highest revenue in {period}? Answer with the product name.",
    "revenue_region": "What was revenue in region {region} in {period}?",
    "mom_growth_pct": "What was month-over-month revenue growth in {period}, as a percentage (e.g. 5.0 means 5%)?",
}


@dataclass
class Question:
    qid: str
    template: str
    text: str
    kind: str  # "number" | "label"
    truth: object
    params: dict = field(default_factory=dict)


def build_questions(clean: Ledger, n_periods: int = 15, seed: int = 0) -> list[Question]:
    rng = np.random.default_rng(seed)
    periods = list(clean.calendar["period"])
    chosen = sorted(rng.choice(np.arange(1, len(periods)), n_periods, replace=False))
    met = compute_metrics(clean.gl, clean.invoices, "canonical").pivot(index="period", columns="metric", values="value")
    rev = clean.gl[clean.gl["account_id"].isin(REV_ACCTS)]
    by_prod = rev.groupby(["period", "product"])["amount"].sum()
    by_reg = rev.groupby(["period", "region"])["amount"].sum()
    out = []
    for i in chosen:
        p = periods[i]
        prev = periods[i - 1]
        region = str(rng.choice(["NA", "EU", "APAC"]))
        truths = {
            "revenue": met.loc[p, "revenue"], "gross_margin_pct": met.loc[p, "gross_margin_pct"],
            "operating_income": met.loc[p, "operating_income"], "active_customers": met.loc[p, "active_customers"],
            "avg_invoice_value": met.loc[p, "avg_invoice_value"],
            "top_product": by_prod.loc[p].idxmax(),
            "revenue_region": by_reg.loc[(p, region)],
            "mom_growth_pct": (met.loc[p, "revenue"] / met.loc[prev, "revenue"] - 1) * 100,
        }
        for t in TEMPLATES:
            out.append(Question(f"{t}:{p}", t, TEXT[t].format(period=p, region=region),
                                "label" if t == "top_product" else "number", truths[t],
                                {"period": p, "prev": prev, "region": region}))
    return out


def load_db(L: Ledger) -> sqlite3.Connection:
    con = sqlite3.connect(":memory:")
    for name in ("invoices", "bills", "gl", "accounts", "customers", "calendar"):
        df = getattr(L, name).copy()
        for c in df.columns:
            if str(df[c].dtype).startswith("datetime"):
                df[c] = df[c].dt.strftime("%Y-%m-%d")
        df.to_sql(name, con, index=False)
    L.mart.to_sql("metrics_mart", con, index=False)
    con.execute("PRAGMA query_only = ON")
    return con


def schema_text(L: Ledger, include_mart: bool) -> str:
    parts = []
    names = ["invoices", "bills", "gl", "accounts", "customers", "calendar"] + (["metrics_mart"] if include_mart else [])
    for n in names:
        df = L.mart if n == "metrics_mart" else getattr(L, n)
        cols = ", ".join(f"{c} {'REAL' if pd.api.types.is_numeric_dtype(df[c]) else 'TEXT'}" for c in df.columns)
        parts.append(f"TABLE {n}({cols})")
    return "\n".join(parts)


def build_prompt(L: Ledger, question: Question, condition: str) -> str:
    head = ("You are a finance analytics assistant. Write exactly one SQLite SELECT query that answers the question. "
            "The query must return a single value (a number, or a product name). Return only the SQL.\n\n")
    if condition == "schema_only":
        return head + schema_text(L, False) + f"\n\nQuestion: {question.text}\n"
    if condition == "semantic_layer":
        defs = "\n".join(f"- {m}: {d['definition']}" for m, d in METRIC_CATALOG.items())
        return (head + schema_text(L, True) + "\n\nGoverned metric definitions:\n" + defs
                + "\nThe table metrics_mart(metric, period, value) holds the governed values of these metrics by period."
                + f"\n\nQuestion: {question.text}\n")
    raise ValueError(condition)


def _score(pred, q: Question) -> bool:
    if pred is None:
        return False
    if q.kind == "label":
        return str(pred).strip().lower() == str(q.truth).strip().lower()
    try:
        x = float(pred)
    except (TypeError, ValueError):
        return False
    t = float(q.truth)
    if not np.isfinite(x):
        return False
    return abs(x - t) <= 0.01 * abs(t) if abs(t) > 1e-6 else abs(x - t) <= 0.01


def run_qa(L: Ledger, questions: list[Question], model_fn: Callable[[str, str], str], condition: str) -> pd.DataFrame:
    con = load_db(L)
    rows = []
    for q in questions:
        sql = model_fn(build_prompt(L, q, condition), q.text)
        pred, err = None, None
        try:
            r = con.execute(sql).fetchone()
            pred = None if r is None else r[0]
        except Exception as e:  # malformed or unsafe SQL counts as a miss
            err = str(e)[:120]
        rows.append({"qid": q.qid, "template": q.template, "pred": pred, "truth": q.truth,
                     "correct": _score(pred, q), "error": err})
    con.close()
    return pd.DataFrame(rows)


def reference_model(condition: str, questions: list[Question]) -> Callable[[str, str], str]:
    """Rule-based calibration stand-in (NOT an LLM). Looks up question params by text."""
    by_text = {q.text: q for q in questions}

    def fn(prompt: str, text: str) -> str:
        q = by_text[text]
        p, prev, reg = q.params["period"], q.params["prev"], q.params["region"]
        t = q.template
        if condition == "semantic_layer" and t in ("revenue", "gross_margin_pct", "operating_income",
                                                  "active_customers", "avg_invoice_value"):
            return f"SELECT value FROM metrics_mart WHERE metric='{t}' AND period='{p}'"
        if condition == "semantic_layer" and t == "mom_growth_pct":
            return (f"SELECT (a.value / b.value - 1) * 100 FROM metrics_mart a, metrics_mart b "
                    f"WHERE a.metric='revenue' AND b.metric='revenue' AND a.period='{p}' AND b.period='{prev}'")
        inv = f"FROM invoices WHERE period='{p}'"
        if t == "revenue":
            return f"SELECT SUM(amount) {inv}"
        if t == "gross_margin_pct":
            return (f"SELECT ((SELECT SUM(amount) {inv}) - (SELECT SUM(amount) FROM bills "
                    f"WHERE period='{p}' AND account_id IN (5000,5010))) / (SELECT SUM(amount) {inv})")
        if t == "operating_income":
            return f"SELECT (SELECT SUM(amount) {inv}) - (SELECT SUM(amount) FROM bills WHERE period='{p}')"
        if t == "active_customers":
            return f"SELECT COUNT(DISTINCT customer_id) {inv}"
        if t == "avg_invoice_value":
            return f"SELECT AVG(amount) {inv}"
        if t == "top_product":
            return f"SELECT product FROM invoices WHERE period='{p}' GROUP BY product ORDER BY SUM(amount) DESC LIMIT 1"
        if t == "revenue_region":
            return f"SELECT SUM(amount) {inv} AND region='{reg}'"
        if t == "mom_growth_pct":
            return (f"SELECT ((SELECT SUM(amount) FROM invoices WHERE period='{p}') / "
                    f"(SELECT SUM(amount) FROM invoices WHERE period='{prev}') - 1) * 100")
        raise ValueError(t)

    return fn
