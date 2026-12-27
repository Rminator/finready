"""Collect Claude's replies for study v3 through Claude Code, using a Claude plan.

    python -m finready.v3_run plan                  # what will be asked; contacts nobody
    python -m finready.v3_run go --max-calls 100    # ask up to 100 questions, one at a time
    python -m finready.v3_run status                # progress so far; contacts nobody

`go` uses up the plan's usage limits. It refuses to start unless the tag prereg-v3 is on GitHub and the
plan and code still match it. It stops when a plan limit is reached. It is safe to stop with Ctrl-C and
rerun: every reply is saved in results_v3/ as it arrives.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
from pathlib import Path

from .v3_claude import EFFORT, MODEL, ClaudeCode, PlanLimit, SetupProblem
from .v3_design import MAX_REPEATS, build_calls, call_order, prompts_sha256

TAG = "prereg-v3"
MAX_TRIES = 4  # one try plus three more for a call that produced no reply
MAX_ERRORS_IN_A_ROW = 3
DAYS = 14  # collection window, counted from the first question
FROZEN = ["PREREGISTRATION_v3.md", "pyproject.toml", "src/finready"]


class Pause(RuntimeError):
    """The run stops here and needs a person."""


def check_tag(root: Path) -> None:
    def git(*a):
        return subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)
    remote = git("ls-remote", "--tags", "origin", TAG, TAG + "^{}").stdout.split()
    local = git("rev-parse", TAG + "^{commit}")
    if local.returncode or local.stdout.strip() not in remote:
        raise Pause(f"The tag {TAG} is not on GitHub (or not in this copy). Push it before any model is run.")
    if git("diff", "--quiet", TAG, "--", *FROZEN).returncode:
        raise Pause(f"The plan or code differs from {TAG}. Restore it, or register a new version.")


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Study:
    def __init__(self, out: str | Path, claude, calls: dict | None = None):
        self.out, self.claude = Path(out), claude
        self.out.mkdir(parents=True, exist_ok=True)
        self.calls = calls or build_calls()
        self.path, self.replies_path = self.out / "run_state.json", self.out / "replies.jsonl"
        sha = prompts_sha256(self.calls)
        if self.path.exists():
            self.state = json.loads(self.path.read_text())
            if self.state["prompts_sha256"] != sha:
                raise Pause("The prompts differ from the ones already sent.")
        else:
            self.state = {"prompts_sha256": sha, "requested_model": MODEL, "effort": EFFORT, "claude_code": None,
                          "started_at": None, "repeats": None}
        lines = self.replies_path.read_text(encoding="utf-8").splitlines() if self.replies_path.exists() else []
        self.done, self.errors = {}, {}
        for line in lines:
            self._count(json.loads(line))

    def _count(self, r: dict) -> None:
        if r["status"] == "error":
            self.errors[r["call_id"]] = self.errors.get(r["call_id"], 0) + 1
        else:
            self.done[r["call_id"]] = r

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=1))
        tmp.replace(self.path)

    def full_repeats(self) -> int:
        n = 0
        while n < MAX_REPEATS and all(k in self.done for k in call_order(self.calls, n)):
            n += 1
        return n

    def finish_if_due(self) -> bool:
        """The study ends when every repeat is in, or when the window closes. Correctness plays no part."""
        if self.state["repeats"]:
            return True
        n, start = self.full_repeats(), self.state["started_at"]
        closed = start is not None and _now() > dt.datetime.fromisoformat(start) + dt.timedelta(days=DAYS)
        if closed and n == 0:
            raise Pause(f"The {DAYS}-day window closed before one full repeat was in. The study is incomplete and is not scored.")
        if n == MAX_REPEATS or closed:
            self.state["repeats"] = n
            self.save()
            return True
        return False

    def go(self, max_calls: int) -> bool:
        """Ask up to max_calls questions. Returns True when the study has all the replies it will get."""
        if self.finish_if_due():
            return True
        version = self.claude.check()
        if self.state["claude_code"] not in (None, version):
            raise Pause(f"Claude Code changed from {self.state['claude_code']} to {version}. Reinstall the earlier version with "
                        f"`claude install {self.state['claude_code'].split()[0]}`, so every question is asked the same way.")
        self.state["claude_code"] = version
        self.state["started_at"] = self.state["started_at"] or _now().isoformat(timespec="seconds")
        self.save()
        todo = [k for r in range(MAX_REPEATS) for k in call_order(self.calls, r) if k not in self.done]
        asked = in_a_row = 0
        for k in todo:
            while k not in self.done:
                if asked >= max_calls or self.finish_if_due():
                    return self.finish_if_due()
                if self.errors.get(k, 0) >= MAX_TRIES:
                    raise Pause(f"One question failed {MAX_TRIES} times. See replies.jsonl for the errors.")
                r = {"call_id": k, **self.claude.ask(self.calls[k]["prompt"]), "claude_code": version,
                     "at": _now().isoformat(timespec="seconds")}
                asked += 1
                with open(self.replies_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
                self._count(r)
                if r.get("paid_credits"):
                    raise Pause("Stopped: Claude Code reports that paid usage credits, not the plan, covered that question. "
                                "Turn usage credits off in Claude under Settings > Usage, then run this again after the plan's limit resets.")
                in_a_row = in_a_row + 1 if r["status"] == "error" else 0
                if in_a_row >= MAX_ERRORS_IN_A_ROW:
                    raise Pause(f"{in_a_row} technical errors in a row. See replies.jsonl, then run this again.")
        return self.finish_if_due()

    def summary(self) -> str:
        per = len(self.calls) // MAX_REPEATS
        out = sum(r["output_tokens"] for r in self.done.values()) / max(1, len(self.done))
        text = f"{len(self.done)} of {len(self.calls)} questions answered; {self.full_repeats()} full repeat(s) of {per}; about {out:.0f} output tokens each."
        if self.state["started_at"] and not self.state["repeats"]:
            end = dt.datetime.fromisoformat(self.state["started_at"]) + dt.timedelta(days=DAYS)
            text += f" The window closes on {end.astimezone():%d %B %Y at %H:%M}."
        return text


def main() -> None:
    ap = argparse.ArgumentParser(description="Collect Claude's replies for study v3.")
    ap.add_argument("action", choices=["plan", "go", "status"])
    ap.add_argument("--out", default="results_v3")
    ap.add_argument("--max-calls", type=int, default=100, help="stop after this many questions (default 100)")
    a = ap.parse_args()
    if a.action == "plan":
        n = len(build_calls())
        print(f"{MODEL} through Claude Code: {n // MAX_REPEATS} questions per repeat, up to {MAX_REPEATS} repeats ({n} in total), within {DAYS} days.")
        return
    if a.action == "status" and not (Path(a.out) / "run_state.json").exists():
        print("Not started.")
        return
    study = None
    try:
        if a.action == "go":
            check_tag(Path.cwd())
        study = Study(a.out, ClaudeCode())
        if a.action == "go" and study.go(a.max_calls):
            print("All replies are in. Next: python -m finready.v3_score")
        print(study.summary())
    except PlanLimit as e:
        print(study.summary())
        raise SystemExit(f"Your Claude plan's limit is reached: {e} Run this again after it resets.")
    except (Pause, SetupProblem) as e:
        raise SystemExit(f"Paused: {e}")
    except KeyboardInterrupt:
        raise SystemExit("Stopped. Every finished reply is saved; run this again to continue.")


if __name__ == "__main__":
    main()
