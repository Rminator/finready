"""Ask Claude one question through Claude Code, signed in with a Claude plan (study v3).

Every call is a new, separate session with no tools, no project files, no saved memory and no custom
settings. Claude Code still adds a one-line identity and a short note about the computer and the date;
see PREREGISTRATION_v3.md. API keys are removed from the environment, so nothing is billed to an API account.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile

MODEL = "claude-sonnet-5-6"
EFFORT = "medium"
MAX_OUTPUT_TOKENS = 16000
TIMEOUT_S = 900
FLAGS = ["-p", "--model", MODEL, "--effort", EFFORT, "--output-format", "stream-json", "--verbose", "--system-prompt", "", "--tools", "",
         "--safe-mode", "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"]
KEEP_ENV = {"PATH", "HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "TEMP", "TMP", "LANG", "LC_ALL", "TERM", "SYSTEMROOT", "USERPROFILE",
            "APPDATA", "LOCALAPPDATA", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy",
            "NODE_EXTRA_CA_CERTS", "SSL_CERT_FILE", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN"}


class PlanLimit(RuntimeError):
    """The Claude plan's usage limit is reached; the same call can be made later."""


class SetupProblem(RuntimeError):
    """Claude Code is missing, not signed in with a Claude plan, or rejects the sign-in."""


def clean_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k in KEEP_ENV}
    return {**env, "CLAUDE_CODE_MAX_OUTPUT_TOKENS": str(MAX_OUTPUT_TOKENS), "DISABLE_AUTOUPDATER": "1",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}


def parse(d: dict) -> dict:
    """Turn Claude Code's JSON into a record. Status: "ok"; "refusal", "truncated", "continued" or "empty"
    (final, scored as wrong); or "error" (no reply because of a technical fault, so the call is made again)."""
    text, usage, models = d.get("result") or "", d.get("usage") or {}, sorted(d.get("modelUsage") or {})
    if d.get("api_error") == "usage_limit_reached" or d.get("api_error_status") == 429:
        raise PlanLimit(text)
    if d.get("api_error_status") in (401, 403):
        raise SetupProblem(text)
    if d.get("stop_reason") == "refusal":
        status = "refusal"
    elif d.get("api_error") == "max_output_tokens":
        status = "truncated"
    elif d.get("is_error") or models != [MODEL]:
        status = "error"
    elif d.get("num_turns") != 1:
        status = "continued"  # Claude Code asked again by itself; only a first answer counts
    else:
        status = "ok" if text.strip() else "empty"
    tokens_in = sum(usage.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    return {"status": status, "text": text, "model": ",".join(models), "input_tokens": tokens_in,
            "output_tokens": usage.get("output_tokens") or 0, "detail": "" if status == "ok" else str(d.get("api_error_type") or d.get("stop_reason") or "")}


def read_events(stdout: str) -> dict:
    """Read Claude Code's output, one JSON event per line. paid_credits is True if it says that paid usage
    credits, rather than the plan itself, covered the call."""
    events = [json.loads(line) for line in stdout.splitlines() if line.strip()]
    results = [e for e in events if e.get("type") == "result"]
    if not results:
        raise ValueError("no result")
    limits = [e.get("rate_limit_info") or {} for e in events if e.get("type") == "rate_limit_event"]
    return {**parse(results[-1]), "paid_credits": any(i.get("isUsingOverage") for i in limits)}


class ClaudeCode:
    model = MODEL

    def __init__(self, command: str = "claude"):
        self.command = command

    def _run(self, args: list[str], text: str = "") -> subprocess.CompletedProcess:
        with tempfile.TemporaryDirectory(prefix="work") as empty:  # so no project files or instructions are picked up
            return subprocess.run([self.command, *args], input=text, cwd=empty, env=clean_env(), capture_output=True,
                                  text=True, encoding="utf-8", timeout=TIMEOUT_S)

    def check(self) -> str:
        """Confirm the sign-in is a Claude plan, not an API key. Returns the Claude Code version."""
        try:
            version = self._run(["--version"]).stdout.strip()
            auth = json.loads(self._run(["auth", "status"]).stdout)
        except (OSError, ValueError, subprocess.TimeoutExpired) as e:
            raise SetupProblem(f"Claude Code did not answer. Install it, or run `claude update`. ({e})") from e
        if not auth.get("loggedIn") or auth.get("authMethod") not in ("claude.ai", "oauth_token") or auth.get("apiProvider") != "firstParty":
            raise SetupProblem("Claude Code is not signed in with a Claude plan. Run `claude auth login` and choose your Claude account.")
        return version

    def ask(self, prompt: str) -> dict:
        try:
            return read_events(self._run(FLAGS, prompt).stdout)
        except (ValueError, subprocess.TimeoutExpired) as e:
            return {"status": "error", "text": "", "model": "", "input_tokens": 0, "output_tokens": 0, "detail": type(e).__name__}
