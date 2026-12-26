"""A first look at finready: make a ledger, damage it, see which checks notice.

Run from the repository root, after `pip install -e .`:

    python examples/first_look.py

All data is synthetic, and the fixed seed gives you the same numbers every time.
"""
from finready import generate_ledger, inject_combined, readiness_report

# 1. Make a clean, fake ledger. Every check should score 1.0 (ready).
clean = generate_ledger(seed=0)
before = readiness_report(clean)

# 2. Make a damaged copy. Each number is the approximate share of records affected.
damaged = inject_combined(
    clean,
    {
        "recon_gap": 0.2,     # general ledger lines lost or changed
        "late_posting": 0.3,  # entries posted after the books closed
    },
    seed=0,
)
after = readiness_report(damaged)

# 3. Compare the scores, and show what each failing check found.
print(f"{'check':<20}{'clean':>7}{'damaged':>9}  what it found")
for check, score in after["scores"].items():
    found = after["detail"][check] if score < 1 else ""
    print(f"{check:<20}{before['scores'][check]:>7.3f}{score:>9.3f}  {found}")
print(f"{'average (composite)':<20}{before['composite']:>7.3f}{after['composite']:>9.3f}")

# Next: change the numbers above, or try another kind of damage.
# `from finready import KINDS` lists all eight.
