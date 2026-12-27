"""Study v3 tests. Every reply here is fake and only pilot seeds are used: no model or network is involved."""
import datetime as dt
import json
import subprocess

import numpy as np
import pandas as pd
import pytest

from finready import confirmatory_v3 as c3
from finready import generate_ledger, inject
from finready import v3_claude as claude
from finready import v3_design as design
from finready import v3_run as runner
from finready import v3_score as score
from finready.generator import REGIONS
from finready.qa import TEMPLATES, TEXT, Question, build_questions, load_db, reference_model
from finready.v3_claude import MODEL, PlanLimit


@pytest.fixture(scope="module")
def calls():
    return design.build_calls()


@pytest.fixture(scope="module")
def answers(calls):
    """call_id -> SQL from the rule-based stand-in."""
    periods = list(generate_ledger(seed=0).calendar["period"])
    qs = [Question("", t, TEXT[t].format(period=p, region=r), "", None, {"period": p, "prev": periods[i], "region": r})
          for i, p in enumerate(periods[1:]) for t in TEMPLATES for r in REGIONS]
    fns = {c: reference_model(c, qs) for c in design.PROMPTS.values()}
    return {k: fns[c["prompt_name"]]("", c["text"]) for k, c in calls.items()}


class Fake:
    """Stands in for Claude Code and answers from a table. `fail` maps a prompt to how many times it errors first."""

    def __init__(self, calls, answers, fail=None, limit_after=None):
        self.by_prompt = {c["prompt"]: answers[k] for k, c in calls.items()}
        self.fail, self.limit_after, self.asked, self.version = dict(fail or {}), limit_after, 0, "1.0 (Claude Code)"

    def check(self):
        return self.version

    def ask(self, prompt):
        if self.asked == self.limit_after:
            raise PlanLimit("resets later")
        self.asked += 1
        err = self.fail.get(prompt, 0) > 0
        self.fail[prompt] = self.fail.get(prompt, 0) - 1
        return {"status": "error" if err else "ok", "text": "" if err else self.by_prompt[prompt], "model": MODEL,
                "input_tokens": 300, "output_tokens": 50, "detail": ""}


# --- design ---
def test_call_list(calls):
    assert len(calls) == 2100 and len({c["text"] for c in calls.values()}) == 350
    for r in range(3):
        ids = design.call_order(calls, r)
        assert ids == design.call_order(calls, r) and set(ids) == {k for k, c in calls.items() if c["repeat"] == r}


def test_every_ledger_question_is_covered(calls):
    texts = {c["text"] for c in calls.values()}
    for seed in (0, 1):
        assert {q.text for q in build_questions(generate_ledger(seed=seed), 15, seed)} <= texts


def test_conditions_and_seeds():
    c = design.conditions(0)
    assert len(c) == 53 and {x["level"] for x in c if x["kind"] not in ("clean", "combo")} == set(design.LEVELS)
    used = set(range(0, 5)) | set(range(100, 110)) | set(range(200, 230))
    assert len(design.SEEDS) == 20 and not used & set(design.SEEDS)


def test_extract_sql_only_removes_a_wrapping_fence():
    assert design.extract_sql("```sql\nSELECT 1\n```") == "SELECT 1"
    assert design.extract_sql(" SELECT 1; ") == "SELECT 1;"
    chatty = "Here you go:\n```sql\nSELECT 1\n```"
    assert design.extract_sql(chatty) == chatty
    assert design.extract_sql(None) == ""


def test_execute_is_read_only_and_bounded(tmp_path, monkeypatch):
    con = load_db(generate_ledger(seed=0))
    design.guard(con)
    assert design.execute(con, "SELECT COUNT(*) FROM customers;") == 400
    target = tmp_path / "x.db"
    for bad in ("", "DELETE FROM gl", f"ATTACH '{target}' AS x", "PRAGMA query_only = OFF", "SELECT nope", "SELECT 1; SELECT 2"):
        assert design.execute(con, bad) is None
    assert not target.exists()
    monkeypatch.setattr(design, "MAX_VM_STEPS", 1_000_000)
    assert design.execute(con, "WITH RECURSIVE t(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM t) SELECT COUNT(*) FROM t") is None
    assert design.execute(con, "SELECT COUNT(*) FROM customers") == 400  # still usable afterwards


def test_prompts_do_not_depend_on_the_data(calls):
    clean = generate_ledger(seed=1)
    assert design.same_layout(clean, calls)
    assert all(design.same_layout(inject(clean, k, 0.5, seed=1), calls) for k in ("missing", "duplicates", "unit_currency", "metric_drift"))


# --- runner ---
def test_run_resumes_retries_and_finishes(tmp_path, calls, answers):
    first = calls[design.call_order(calls, 0)[0]]["prompt"]
    fake = Fake(calls, answers, fail={first: 2}, limit_after=1000)
    study = runner.Study(tmp_path, fake, calls)
    assert study.go(max_calls=10) is False and fake.asked == 10 and len(study.done) == 8
    with pytest.raises(PlanLimit):
        runner.Study(tmp_path, fake, calls).go(5000)
    fake.limit_after = None
    study = runner.Study(tmp_path, fake, calls)  # as after a restart
    assert study.full_repeats() == 1 and study.go(5000) is True
    assert study.state["repeats"] == 3 and set(study.done) == set(calls)
    assert fake.asked == 2102  # only the failed question is asked again
    assert runner.Study(tmp_path, fake, calls).go(5000) is True and fake.asked == 2102


def test_window_ends_the_study_with_full_repeats_only(tmp_path, calls, answers, monkeypatch):
    late = runner._now() + dt.timedelta(days=runner.DAYS + 1)
    runner.Study(tmp_path / "a", Fake(calls, answers), calls).go(800)
    runner.Study(tmp_path / "b", Fake(calls, answers), calls).go(600)
    monkeypatch.setattr(runner, "_now", lambda: late)
    fake = Fake(calls, answers)
    study = runner.Study(tmp_path / "a", fake, calls)
    assert study.go(5000) is True and study.state["repeats"] == 1 and fake.asked == 0
    with pytest.raises(runner.Pause, match="incomplete"):
        runner.Study(tmp_path / "b", fake, calls).go(5000)


def test_errors_and_version_change_pause(tmp_path, calls, answers):
    broken = Fake(calls, answers, fail={c["prompt"]: 99 for c in calls.values()})
    with pytest.raises(runner.Pause, match="in a row"):
        runner.Study(tmp_path, broken, calls).go(100)
    with pytest.raises(runner.Pause, match="failed 4 times"):
        runner.Study(tmp_path, broken, calls).go(100)
    broken.version = "2.0 (Claude Code)"
    with pytest.raises(runner.Pause, match="claude install 1.0"):
        runner.Study(tmp_path, broken, calls).go(100)


def test_tag_gate(tmp_path):
    def git(*a, cwd):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                        "-c", "tag.gpgsign=false", *a], cwd=cwd, check=True, capture_output=True)
    remote, work = tmp_path / "remote", tmp_path / "work"
    remote.mkdir(), (work / "src/finready").mkdir(parents=True)
    git("init", "--bare", cwd=remote)
    git("init", cwd=work)
    for f in ("PREREGISTRATION_v3.md", "pyproject.toml", "src/finready/a.py"):
        (work / f).write_text("x")
    git("add", ".", cwd=work), git("commit", "-m", "x", cwd=work), git("remote", "add", "origin", str(remote), cwd=work)
    git("tag", "-a", runner.TAG, "-m", "x", cwd=work)
    with pytest.raises(runner.Pause, match="not on GitHub"):
        runner.check_tag(work)
    git("push", "origin", runner.TAG, cwd=work)
    runner.check_tag(work)
    (work / "src/finready/a.py").write_text("y")
    with pytest.raises(runner.Pause, match="differs"):
        runner.check_tag(work)


# --- Claude Code ---
def _reply(**kw):
    return {"stop_reason": "end_turn", "is_error": False, "num_turns": 1, "result": "SELECT 1", "modelUsage": {MODEL: {}},
            "usage": {"input_tokens": 2, "cache_read_input_tokens": 3, "output_tokens": 4}, **kw}


@pytest.mark.parametrize("change, status", [
    ({}, "ok"), ({"result": ""}, "empty"), ({"num_turns": 2}, "continued"),
    ({"stop_reason": "refusal", "is_error": True, "num_turns": 2}, "refusal"),
    ({"api_error": "max_output_tokens", "is_error": True}, "truncated"),
    ({"is_error": True, "api_error_status": 500, "modelUsage": {}}, "error"),
    ({"modelUsage": {MODEL: {}, "another-model": {}}}, "error")])
def test_reply_status(change, status):
    r = claude.parse(_reply(**change))
    assert r["status"] == status and (r["input_tokens"], r["output_tokens"]) == (5, 4)


def test_limit_and_sign_in_problems_are_not_replies():
    with pytest.raises(PlanLimit):
        claude.parse(_reply(is_error=True, api_error="usage_limit_reached", api_error_status=429))
    with pytest.raises(claude.SetupProblem):
        claude.parse(_reply(is_error=True, api_error_status=401))


@pytest.mark.parametrize("paid", [False, True])
def test_paid_credits_are_noticed(paid):
    events = [{"type": "rate_limit_event", "rate_limit_info": {"isUsingOverage": paid}}, _reply(type="result")]
    r = claude.read_events("\n".join(json.dumps(e) for e in events))
    assert r["status"] == "ok" and r["paid_credits"] is paid
    with pytest.raises(ValueError):
        claude.read_events(json.dumps(events[0]))


def test_collection_stops_after_one_paid_reply(tmp_path, calls, answers):
    class Paid(Fake):
        def ask(self, prompt):
            return {**super().ask(prompt), "paid_credits": True}
    study = runner.Study(tmp_path, Paid(calls, answers), calls)
    with pytest.raises(runner.Pause, match="usage credits"):
        study.go(100)
    assert len(study.done) == 1


def test_api_keys_never_reach_claude_code(monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_USE_BEDROCK"):
        monkeypatch.setenv(k, "x")
    assert not any(k.startswith("ANTHROPIC") or "BEDROCK" in k for k in claude.clean_env())


@pytest.mark.parametrize("auth, ok", [
    ({"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty"}, True),
    ({"loggedIn": True, "authMethod": "api_key", "apiProvider": "firstParty"}, False),
    ({"loggedIn": False, "authMethod": "none", "apiProvider": "firstParty"}, False)])
def test_only_a_claude_plan_sign_in_is_accepted(monkeypatch, auth, ok):
    cc = claude.ClaudeCode()
    monkeypatch.setattr(cc, "_run", lambda args, text="": subprocess.CompletedProcess(args, 0, "1.0\n" if args == ["--version"] else json.dumps(auth), ""))
    if ok:
        assert cc.check() == "1.0"
    else:
        with pytest.raises(claude.SetupProblem):
            cc.check()


# --- scoring and analysis ---
def test_scoring_end_to_end_with_the_stand_in(tmp_path, calls, answers, monkeypatch):
    wrong = {k: "SELECT 0" if calls[k]["repeat"] == 1 else v for k, v in answers.items()}
    study = runner.Study(tmp_path, Fake(calls, answers), calls)
    study.go(5000)
    for k, r in study.done.items():
        r["text"] = wrong[k]
    study.replies_path.write_text("\n".join(json.dumps(r) for r in study.done.values()))
    keep = {"clean", "recon_gap@0.5", "metric_drift@0.5", "missing@0.5"}
    monkeypatch.setattr(score, "conditions", lambda rep: [c for c in design.conditions(rep) if c["cond"] in keep])
    _, queries, status = score.load_queries(tmp_path)
    assert status["n"].sum() == 2100
    led, acc, by_q = score.score_ledger(1, calls, queries)
    a = pd.DataFrame(acc).set_index(["prompt", "repeat", "cond"])["accuracy"]
    assert a["schema_only", 0, "clean"] == 1 and a["semantic_layer", 0, "clean"] == 1 and a["schema_only", 1, "clean"] == 0
    assert a["schema_only", 0, "recon_gap@0.5"] == 1 and a["semantic_layer", 0, "recon_gap@0.5"] < 0.6
    assert len(led) == 4 and len(by_q) == 120 * 2 * 3


def test_scoring_refuses_missing_replies(tmp_path, calls, answers):
    runner.Study(tmp_path, Fake(calls, answers), calls).go(5000)
    p = tmp_path / "replies.jsonl"
    p.write_text("\n".join(p.read_text().splitlines()[1:]))
    with pytest.raises(ValueError, match="1 replies are missing"):
        score.load_queries(tmp_path)


def _planted(n_led=6, seed0=300, effect=True, repeats=3):
    """Ledgers and accuracy where all four hypotheses hold (or, with effect=False, where nothing does)."""
    rng = np.random.default_rng(1)
    led, acc = [], []
    for r in range(seed0, seed0 + n_led):
        for c in design.conditions(r - seed0):
            generic = c["kind"] in ("missing", "duplicates", "unit_currency")
            fin = c["kind"] in c3.H10_KINDS
            row = {"rep": r, "cond": c["cond"], "kind": c["kind"], "level": c["level"]}
            row.update({s: rng.uniform(0.7, 1) for s in c3.SCORES})  # noise, apart from the two scores below
            row["generic_dq"] = 1 - c["level"] * (generic or c["kind"] == "combo")
            row["finance_w"] = 1 - c["level"] * fin
            led.append(row)
            for p in ("schema_only", "semantic_layer"):
                sem = p == "semantic_layer"
                a = (0.7 + 0.2 * sem - c["level"] * (0.9 * generic + 0.6 * (fin and sem) + 0.5 * (c["kind"] == "combo"))) if effect else 0.5
                acc += [{"rep": r, "cond": c["cond"], "prompt": p, "repeat": k, "accuracy": a + rng.normal(0, 0.01)} for k in range(repeats)]
    return pd.DataFrame(led), pd.DataFrame(acc)


def _write(folder, led, acc):
    folder.mkdir()
    led.to_csv(folder / "ledgers.csv", index=False)
    acc.to_csv(folder / "accuracy.csv", index=False)
    pd.DataFrame({"prompt": ["x"], "correct": [0.5]}).to_csv(folder / "clean_by_question.csv", index=False)
    pd.DataFrame({"status": ["ok"], "n": [1]}).to_csv(folder / "reply_status.csv", index=False)


def test_analysis_detects_planted_effects_and_is_repeatable(tmp_path, monkeypatch):
    monkeypatch.setattr(c3, "B", 200)
    _write(tmp_path / "a", *_planted())
    text = c3.run(str(tmp_path / "a"), check_seeds=False)
    assert text == c3.run(str(tmp_path / "a"), check_seeds=False)
    tests = [x for x in text.splitlines() if x.startswith("| H")]
    assert len(tests) == 4 and all(x.endswith("| yes |") for x in tests)


def test_analysis_reports_no_effect(tmp_path, monkeypatch):
    monkeypatch.setattr(c3, "B", 200)
    led, acc = _planted(effect=False)
    rows = c3.analyze(c3.Data(led, acc))
    assert not any(r["verdict"] == "yes" for r in rows)
    acc["accuracy"] = 0.5  # nothing varies: correlations are undefined, which must not count as support
    assert all(r["p"] == 1 for r in c3.analyze(c3.Data(led, acc)))


def test_statistics_match_a_direct_calculation():
    led, acc = _planted()
    d = c3.Data(led, acc)
    full = (np.arange(6), np.arange(3))
    m = acc.groupby(["rep", "cond", "prompt"])["accuracy"].mean().unstack().reset_index().merge(led, on=["rep", "cond"])
    clean = m[m["kind"] == "clean"].set_index("rep")
    assert c3.h9(d, *full) == pytest.approx((clean["semantic_layer"] - clean["schema_only"]).mean())
    for p in ("schema_only", "semantic_layer"):
        m[f"loss_{p}"] = m["rep"].map(clean[p]) - m[p]
    k = m[m["kind"].isin(c3.H10_KINDS)]
    assert c3.h10(d, *full) == pytest.approx((k["loss_semantic_layer"] - k["loss_schema_only"]).mean())
    g = m[m["generic_dq"] == 1]
    rho = (1 - g["finance_w"]).corr(g["loss_semantic_layer"], method="spearman")
    assert c3.h12(d, *full) == pytest.approx(rho, abs=1e-6)


def test_analysis_rejects_wrong_seeds(tmp_path):
    _write(tmp_path / "a", *_planted(seed0=0))
    with pytest.raises(ValueError, match="300-319"):
        c3.run(str(tmp_path / "a"))
