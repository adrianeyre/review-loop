"""AI providers, models and agent tools for review-loop, all through the AI Office gateway.

Every model call goes through AI Office's AI Gateway, which routes a request
to an AI Account by the model's name (`gpt-*` to ChatGPT, `claude-*` to
Claude, `grok-*` to Grok, …). A subscription serves only its own agent
tool's requests, so each provider is reached with the tool that works for
it:

- Claude models: Claude Code (`claude -p`), the only client a Claude
  subscription serves.
- Every other model: Codex (`codex exec`), the only client a ChatGPT
  subscription serves. For API-key providers the gateway translates Codex's
  Responses requests to the provider's own format.

The gateway refuses structured-output formats when it translates, so the
JSON answer is enforced with Codex's --output-schema only for ChatGPT;
elsewhere the schema is in the prompt and the answer is parsed and checked.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_URL = "https://ai-office.home"
TIMEOUT = 20 * 60

# name: (display name, model-name prefixes, default model or None to pick from the gateway)
PROVIDERS = {
    "chatgpt": ("ChatGPT", ("gpt-", "codex-", "chatgpt-", "o1", "o3", "o4"), "gpt-6.2-sol"),
    "claude": ("Claude", ("claude-", "anthropic.claude-"), "claude-opus-5-5"),
    "grok": ("Grok", ("grok-",), None),
    "gemini": ("Gemini", ("gemini-", "gemma-"), None),
    "deepseek": ("DeepSeek", ("deepseek-",), None),
    "zai": ("Z.ai", ("glm-",), None),
    "minimax": ("MiniMax", ("minimax-",), None),
    "kimi": ("Kimi", ("kimi-", "moonshot-"), None),
    "qwen": ("Qwen", ("qwen", "qwq-", "coder-model"), None),
    "openrouter": ("OpenRouter", (), None),  # vendor/model
    "ollama": ("Ollama", (), None),          # model:tag
}
ALIASES = {"openai": "chatgpt", "gpt": "chatgpt", "codex": "chatgpt", "anthropic": "claude",
           "xai": "grok", "google": "gemini", "glm": "zai", "z.ai": "zai", "moonshot": "kimi"}


class ProviderError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# configuration

# Settings the skill reads from a Claude Code settings file's `env` block.
SKILL_VARS = re.compile(r"^(REVIEW_LOOP_\w+|AI_OFFICE_\w+|REVIEWER_GH_TOKEN|CODEX_BIN|CLAUDE_BIN|GH_HOST)$")


def claude_settings_env():
    """The `env` block of the user's Claude Code settings ($CLAUDE_CONFIG_DIR or ~/.claude)."""
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    merged = {}
    for name in ("settings.json", "settings.local.json"):
        try:
            env = json.loads((home / name).read_text()).get("env") or {}
        except (OSError, ValueError):
            continue
        merged.update({k: str(v) for k, v in env.items() if isinstance(k, str)})
    return merged


def load_env_file():
    """Load the skill's settings. In order, first wins (command options win over all of these):

    1. the `env` block of ~/.claude/settings.json (and settings.local.json), for the skill's own
       settings (REVIEW_LOOP_*, AI_OFFICE_*, …), read from the file so a change made with
       `review.py config` applies at once;
    2. the environment;
    3. $REVIEW_LOOP_ENV_FILE (default ~/.config/review-loop/env), KEY=VALUE lines;
    4. Claude Code's own gateway: when ANTHROPIC_BASE_URL points at AI Office and
       ANTHROPIC_AUTH_TOKEN is a Gateway Key (`aio_gk_…`), they stand in for AI_OFFICE_URL and
       AI_OFFICE_GATEWAY_KEY, so a Claude Code already set up for AI Office needs nothing more.
    """
    # The skill's own settings in ~/.claude/settings.json win over the inherited environment:
    # Claude Code exports that block when a session starts, so after `review.py config` changes
    # a value the environment still holds the old one until a new session.
    settings = claude_settings_env()
    for k, v in settings.items():
        if SKILL_VARS.match(k):
            os.environ[k] = v
    path = Path(os.environ.get("REVIEW_LOOP_ENV_FILE") or Path.home() / ".config/review-loop/env")
    if path.is_file():
        for raw in path.read_text().splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.removeprefix("export ").strip()
            if k not in settings:
                os.environ.setdefault(k, v.strip().strip("'\""))
    base = os.environ.get("ANTHROPIC_BASE_URL") or settings.get("ANTHROPIC_BASE_URL") or ""
    token = os.environ.get("ANTHROPIC_AUTH_TOKEN") or settings.get("ANTHROPIC_AUTH_TOKEN") or ""
    if token.startswith("aio_gk_") and base and "anthropic.com" not in base:
        os.environ.setdefault("AI_OFFICE_URL", base)
        os.environ.setdefault("AI_OFFICE_GATEWAY_KEY", token)


def claude_settings_path():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"


def default_settings():
    """The defaults `setup` saves. Never a secret: the Gateway Key is the user's to add."""
    base = claude_settings_env().get("ANTHROPIC_BASE_URL") or ""
    token = claude_settings_env().get("ANTHROPIC_AUTH_TOKEN") or ""
    url = base.rstrip("/") if token.startswith("aio_gk_") and base and "anthropic.com" not in base else DEFAULT_URL
    return {
        "AI_OFFICE_URL": url,
        "REVIEW_LOOP_REVIEWER": ROLE_DEFAULTS["reviewer"],
        "REVIEW_LOOP_REVIEWER_MODEL": PROVIDERS["chatgpt"][2],
        "REVIEW_LOOP_REVIEWER_EFFORT": "high",
        "REVIEW_LOOP_CODER": ROLE_DEFAULTS["coder"],
        # Empty means "this Claude Code session's model / effort" for the Claude coder, and the
        # provider's default for any other; saved empty so they're there to edit.
        "REVIEW_LOOP_CODER_MODEL": "",
        "REVIEW_LOOP_CODER_EFFORT": "",
        "REVIEW_LOOP_MAX_ROUNDS": "10",
        "REVIEW_LOOP_PARALLEL": "5",
        "REVIEW_LOOP_OUTDATED": "changed",
        "REVIEW_LOOP_INCLUDE_DEPENDABOT": "false",
    }


def missing_settings():
    have = claude_settings_env()
    return [k for k in default_settings() if k not in have]


def _edit_settings_env(change, dry_run=False):
    """Apply `change(env) -> dict of what changed` to ~/.claude/settings.json's `env` block.

    Keeps every other setting, backs the file up first (settings.json.review-loop.bak) and
    writes atomically with the file's own permissions. Nothing is written on a dry run or when
    nothing changes."""
    path = claude_settings_path()
    try:
        data = json.loads(path.read_text()) if path.is_file() else {}
    except ValueError as e:
        raise ProviderError(f"{path} is not valid JSON ({e}); fix it first, nothing was changed")
    if not isinstance(data, dict) or not isinstance(data.get("env", {}), dict):
        raise ProviderError(f"{path} has an unexpected shape; nothing was changed")
    env = data.setdefault("env", {})
    changed = change(env)
    backup = None
    if changed and not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        mode = path.stat().st_mode & 0o777 if path.is_file() else 0o600
        if path.is_file():
            backup = path.with_name(path.name + ".review-loop.bak")
            backup.write_text(path.read_text())
            backup.chmod(mode)
        tmp = path.with_name(path.name + ".review-loop.tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        tmp.chmod(mode)
        os.replace(tmp, path)
    return {"file": str(path), "backup": str(backup) if backup else None, "dry_run": dry_run}, env


def gateway_key_status():
    if config_source().startswith("Claude"):
        return "from Claude Code's ANTHROPIC_AUTH_TOKEN"
    return "set" if os.environ.get("AI_OFFICE_GATEWAY_KEY") else \
        "MISSING: add AI_OFFICE_GATEWAY_KEY to the env block yourself"


def save_default_settings(dry_run=False):
    """Add the defaults that are missing; never overwrite a value that is there."""
    added = {}

    def add(env):
        added.update({k: v for k, v in default_settings().items() if k not in env})
        env.update(added)
        return added
    info, _ = _edit_settings_env(add, dry_run)
    return {**info, "added": added, "gateway_key": gateway_key_status()}


OUTDATED_MODES = ("changed", "all", "off")
EFFORTS = ("minimal", "low", "medium", "high", "xhigh", "max")
CLAUDE_ALIASES = ("opus", "sonnet", "haiku", "fable")


def update_settings(changes, dry_run=False):
    """Set review-loop settings in ~/.claude/settings.json, checked and kept consistent.

    `changes` maps a setting (reviewer, reviewer_model, reviewer_effort, coder, coder_model,
    coder_effort, max_rounds, parallel, url, outdated, include_dependabot) to a value; "" or "default" clears it back to the
    default. A model of another provider switches the role's provider with it, and a new
    provider drops a saved model that isn't its own."""
    current = claude_settings_env()
    out, notes = {}, []
    for role in ("reviewer", "coder"):
        up = role.upper()
        p_key, m_key, e_key = f"REVIEW_LOOP_{up}", f"REVIEW_LOOP_{up}_MODEL", f"REVIEW_LOOP_{up}_EFFORT"
        provider = changes.get(role)
        model = changes.get(f"{role}_model")
        effort = changes.get(f"{role}_effort")
        saved_p = normalise(current.get(p_key) or "") or ROLE_DEFAULTS[role]
        if provider is not None:
            provider = "" if provider in ("", "default") else normalise(provider)
            out[p_key] = provider
        new_p = provider or (saved_p if provider is None else ROLE_DEFAULTS[role])
        if model is not None:
            model = "" if model in ("", "default") else model.strip()
            if model:
                mp = provider_of(model)
                is_alias = model.lower() in CLAUDE_ALIASES
                if is_alias:
                    mp = "claude"
                    if role == "reviewer":
                        raise ProviderError(f"'{model}' is a Claude Code alias, which only the coder takes; "
                                            "give the reviewer a full model ID such as claude-sonnet-5-5")
                if mp and mp != new_p:
                    if provider:
                        raise ProviderError(f"model '{model}' is {display(mp)}'s, not {display(provider)}'s")
                    out[p_key] = mp
                    notes.append(f"{role} provider set to {display(mp)} to match {model}")
                    new_p = mp
            out[m_key] = model
        elif provider is not None:
            saved_m = current.get(m_key) or ""
            if saved_m and (provider_of(saved_m) or ("claude" if saved_m.lower() in CLAUDE_ALIASES else "")) \
                    not in ("", new_p):
                out[m_key] = ""
                notes.append(f"saved {role} model {saved_m} cleared: it isn't {display(new_p)}'s")
        if effort is not None:
            effort = "" if effort in ("", "default") else effort.strip().lower()
            if effort and effort not in EFFORTS:
                raise ProviderError(f"effort must be one of {', '.join(EFFORTS)}")
            if effort == "max" and new_p != "claude":
                raise ProviderError("effort 'max' is Claude's only; use xhigh")
            if effort == "minimal" and new_p == "claude":
                raise ProviderError("Claude has no 'minimal' effort; use low")
            out[e_key] = effort
    for name, key in (("max_rounds", "REVIEW_LOOP_MAX_ROUNDS"), ("parallel", "REVIEW_LOOP_PARALLEL")):
        v = changes.get(name)
        if v is not None:
            if not str(v).isdigit() or int(v) < 1:
                raise ProviderError(f"{name.replace('_', ' ')} must be a whole number of 1 or more")
            out[key] = str(int(v))
    if changes.get("outdated") is not None:
        v = changes["outdated"].strip().lower()
        v = "changed" if v in ("", "default") else v
        if v not in OUTDATED_MODES:
            raise ProviderError(f"outdated must be one of {', '.join(OUTDATED_MODES)}")
        out["REVIEW_LOOP_OUTDATED"] = v
    if changes.get("include_dependabot") is not None:
        v = str(changes["include_dependabot"]).strip().lower()
        if v in ("", "default", "false", "no", "off", "0"):
            out["REVIEW_LOOP_INCLUDE_DEPENDABOT"] = "false"
        elif v in ("true", "yes", "on", "1"):
            out["REVIEW_LOOP_INCLUDE_DEPENDABOT"] = "true"
        else:
            raise ProviderError("include dependabot must be true or false")
    if changes.get("url") is not None:
        url = changes["url"].strip().rstrip("/").removesuffix("/v1")
        if url and not url.startswith(("http://", "https://")):
            raise ProviderError("the AI Office URL must start with http:// or https://")
        out["AI_OFFICE_URL"] = url or DEFAULT_URL

    def apply(env):
        diff = {k: {"from": env.get(k), "to": v} for k, v in out.items() if env.get(k) != v}
        env.update(out)
        return diff
    info, _ = _edit_settings_env(apply, dry_run)
    diff = {k: {"from": current.get(k), "to": v} for k, v in out.items() if current.get(k) != v}
    return {**info, "changed": diff, "notes": notes}


def saved_settings():
    """The review-loop settings saved in ~/.claude/settings.json (never a key)."""
    env = claude_settings_env()
    return {k: env[k] for k in sorted(env) if SKILL_VARS.match(k) and "KEY" not in k and "TOKEN" not in k}


def config_source():
    """Where the gateway settings came from, for preflight (never the key itself)."""
    key = os.environ.get("AI_OFFICE_GATEWAY_KEY")
    if key and key in (os.environ.get("ANTHROPIC_AUTH_TOKEN"), claude_settings_env().get("ANTHROPIC_AUTH_TOKEN")):
        return "Claude Code's settings (ANTHROPIC_BASE_URL / ANTHROPIC_AUTH_TOKEN)"
    return "AI_OFFICE_URL / AI_OFFICE_GATEWAY_KEY"


def gateway():
    url = (os.environ.get("AI_OFFICE_URL") or DEFAULT_URL).rstrip("/").removesuffix("/v1")
    return url, os.environ.get("AI_OFFICE_GATEWAY_KEY", "")


def normalise(provider):
    p = (provider or "").strip().lower()
    p = ALIASES.get(p, p)
    if p and p not in PROVIDERS:
        raise ProviderError(f"unknown AI provider '{provider}'. Known: {', '.join(PROVIDERS)}")
    return p


def provider_of(model):
    m = model.lower()
    for name, (_, prefixes, _) in PROVIDERS.items():
        if prefixes and m.startswith(prefixes):
            return name
    if "/" in m:
        return "openrouter"
    if ":" in m:
        return "ollama"
    return ""


def display(provider):
    return PROVIDERS.get(provider, (provider.title(),))[0] if provider else "AI"


def resolve(provider, model, available):
    """(provider, model) from what was asked: a provider, a model, or both."""
    provider = normalise(provider)
    if model:
        inferred = provider_of(model)
        if provider and inferred and inferred != provider:
            raise ProviderError(f"model '{model}' belongs to {display(inferred)}, not {display(provider)}")
        return provider or inferred or "openrouter", model
    provider = provider or "chatgpt"
    default = PROVIDERS[provider][2]
    if default:
        return provider, default
    matching = [m for m in available if provider_of(m) == provider]
    if not matching:
        raise ProviderError(f"AI Office lists no {display(provider)} models. Add a {display(provider)} AI Account "
                            f"in AI Office, or name a model with --reviewer-model / --coder-model.")
    return provider, matching[0]


ROLE_DEFAULTS = {"reviewer": "chatgpt", "coder": "claude"}


def role_settings(role, provider=None, model=None, effort=None):
    """(provider, model, effort) for 'reviewer' or 'coder': the flags given, else the settings
    (REVIEW_LOOP_<ROLE>, _MODEL, _EFFORT), else the defaults.

    A provider given as a flag outranks a model from the settings: with
    REVIEW_LOOP_REVIEWER_MODEL=gpt-6.2-sol saved, `--reviewer gemini` reviews with Gemini's
    default rather than failing on the ChatGPT model.
    """
    up = role.upper()
    saved_provider = normalise(os.environ.get(f"REVIEW_LOOP_{up}") or "")
    saved_model = os.environ.get(f"REVIEW_LOOP_{up}_MODEL") or None

    def fits(m, p):  # a model of no known provider fits any provider
        return provider_of(m) in ("", p)

    if model:  # a model flag: its provider unless one is given too
        provider = normalise(provider) or provider_of(model) or saved_provider or ROLE_DEFAULTS[role]
    elif provider:  # a provider flag: keep the saved model only if it is that provider's
        provider = normalise(provider)
        model = saved_model if saved_model and fits(saved_model, provider) else None
    else:  # all from the settings
        provider = saved_provider or (provider_of(saved_model) if saved_model else "") or ROLE_DEFAULTS[role]
        model = saved_model if saved_model and fits(saved_model, provider) else None
    effort = effort or os.environ.get(f"REVIEW_LOOP_{up}_EFFORT") or "high"
    return provider, model, effort


def tool_for(provider):
    return "claude-code" if provider == "claude" else "codex"


# ---------------------------------------------------------------------------
# preflight

def gateway_models():
    url, key = gateway()
    if not key:
        raise ProviderError("No AI Office Gateway Key. Make an Owner-tool Gateway Key in AI Office "
                            "(AI Settings → Gateway Keys) and set AI_OFFICE_GATEWAY_KEY in the `env` block of "
                            "~/.claude/settings.json (or ~/.config/review-loop/env, or the environment). If Claude "
                            "Code itself runs through AI Office (ANTHROPIC_BASE_URL and an aio_gk_ "
                            "ANTHROPIC_AUTH_TOKEN), that is picked up with no extra setting.")
    req = urllib.request.Request(f"{url}/v1/models", headers={"Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        raise ProviderError(f"AI Office at {url} answered {e.code}: {e.read()[:300].decode(errors='replace')}")
    except Exception as e:  # noqa: BLE001
        raise ProviderError(f"AI Office is not reachable at {url} ({e}). Start it (see "
                            f"https://ai-office.adrianeyre.co.uk) or set AI_OFFICE_URL.")
    return [m.get("id") for m in data.get("data", data.get("models", [])) if m.get("id")]


def check_tool(tool):
    binary = os.environ.get("CLAUDE_BIN" if tool == "claude-code" else "CODEX_BIN") or \
        ("claude" if tool == "claude-code" else "codex")
    try:
        ok = subprocess.run([binary, "--version"], capture_output=True).returncode == 0
    except FileNotFoundError:
        ok = False
    if not ok:
        name = "Claude Code" if tool == "claude-code" else "the Codex CLI"
        env = "CLAUDE_BIN" if tool == "claude-code" else "CODEX_BIN"
        raise ProviderError(f"`{binary}` not found: install {name} or set {env}.")
    return binary


# ---------------------------------------------------------------------------
# answers

def parse_json(text, required):
    raw = (text or "").strip()
    # The object's outermost braces, never a fenced block: a finding's comment can hold a
    # ```suggestion block, and taking the first fence would parse that instead of the answer.
    s, e = raw.find("{"), raw.rfind("}")
    if s == -1 or e == -1:
        raise ProviderError(f"the model did not answer with JSON: {text[:400]!r}")
    try:
        obj = json.loads(raw[s:e + 1])
    except json.JSONDecodeError as err:
        raise ProviderError(f"could not parse the model's JSON ({err}): {raw[:400]!r}")
    missing = [k for k in required if k not in obj]
    if missing:
        raise ProviderError(f"the model's JSON lacks {', '.join(missing)}")
    return obj


def schema_instruction(schema):
    return ("\n\n## Your answer\n\nReply with ONE JSON object matching this JSON Schema, and nothing else "
            "(no prose, no markdown fences):\n\n" + json.dumps(schema, indent=2))


# ---------------------------------------------------------------------------
# running a model

def run(prompt, *, provider, model, effort, schema, workdir=None, code=False, pr=None):
    """Run one turn of `model` and return its parsed JSON answer.

    code=False (review): no tools at all, in an empty directory.
    code=True (fix): the agent works in `workdir` with a shell and file edits.
    """
    tool = tool_for(provider)
    binary = check_tool(tool)
    native_schema = provider == "chatgpt" and tool == "codex"
    full = prompt if native_schema else prompt + schema_instruction(schema)
    last = ""
    for attempt in range(3):
        try:
            if tool == "codex":
                text = _codex(binary, full, model, effort, schema if native_schema else None, workdir, code, pr)
            else:
                text = _claude(binary, full, model, effort, workdir, code, pr)
            return parse_json(text, schema.get("required", []))
        except ProviderError as e:
            last = str(e)
            print(f"review-loop: {display(provider)} attempt {attempt + 1} failed: {last[-500:]}", file=sys.stderr)
            if "did not answer with JSON" in last or "parse" in last or "lacks" in last:
                full = full + "\n\nYour previous answer was not valid JSON for the schema. Answer with the JSON object only."
    raise ProviderError(f"{display(provider)} ({model}) via AI Office did not give a usable answer: {last}")


def _codex(binary, prompt, model, effort, schema, workdir, code, pr):
    url, key = gateway()
    p = "model_providers.ai_office"
    cfg = [
        'model_provider="ai_office"', f'{p}.name="AI Office"', f'{p}.base_url="{url}/v1"',
        f'{p}.env_key="AI_OFFICE_GATEWAY_KEY"', f'{p}.wire_api="responses"',
        f'{p}.env_http_headers={{ "x-ai-office-pull-request" = "AI_OFFICE_PULL_REQUEST" }}',
        f'model_reasoning_effort="{effort}"',
        # None of Codex's extras: no ChatGPT apps/connectors, plugins, goals, sub-agents, image
        # tools or hosted web search. The job needs none of them, and AI Office refuses hosted
        # tools on a request it translates for another provider.
        'web_search="disabled"',
        *(f"features.{f}=false" for f in ("apps", "plugins", "remote_plugin", "goals", "multi_agent",
                                          "image_generation", "tool_suggest", "skill_search", "sleep_tool")),
    ]
    if code:
        # Edits and commands inside the PR's working copy only; network for installing dependencies.
        cfg += ['approval_policy="never"', "sandbox_workspace_write.network_access=true"]
        sandbox = "workspace-write"
    else:
        cfg += ["features.shell_tool=false", "features.unified_exec=false", "features.view_image=false"]
        sandbox = "read-only"
    with tempfile.TemporaryDirectory(prefix="review-loop-") as tmp:
        out = Path(tmp) / "answer.txt"
        cmd = [binary, "exec", "--ephemeral", "--skip-git-repo-check", "--ignore-user-config", "--ignore-rules",
               "--sandbox", sandbox, "--color", "never", "-C", str(workdir or tmp), "-m", model, "-o", str(out)]
        if schema:
            sf = Path(tmp) / "schema.json"
            sf.write_text(json.dumps(schema))
            cmd += ["--output-schema", str(sf)]
        for v in cfg:
            cmd += ["-c", v]
        cmd.append("-")
        env = {**os.environ, "AI_OFFICE_GATEWAY_KEY": key, "AI_OFFICE_PULL_REQUEST": str(pr or "")}
        try:
            r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, env=env, timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            raise ProviderError(f"codex timed out after {TIMEOUT}s")
        if r.returncode != 0 or not out.is_file():
            raise ProviderError((r.stderr or r.stdout or "codex failed with no output").strip()[-1500:])
        return out.read_text()


def _claude(binary, prompt, model, effort, workdir, code, pr):
    url, key = gateway()
    with tempfile.TemporaryDirectory(prefix="review-loop-") as tmp:
        cmd = [binary, "-p", "--bare", "--no-session-persistence", "--strict-mcp-config", "--output-format", "json",
               "--model", model, "--effort", effort]
        if code:
            cmd += ["--tools", "default", "--permission-mode", "acceptEdits",
                    "--allowedTools", "Bash,Read,Edit,Write,Glob,Grep"]
        else:
            cmd += ["--tools", ""]
        # The gateway goes in --settings as well as the environment: a user's own Claude Code
        # settings can set ANTHROPIC_BASE_URL / ANTHROPIC_AUTH_TOKEN in their `env`, which beats the
        # process environment, while --settings beats user settings.
        # NODE_USE_SYSTEM_CA: trust the system's certificates too, so an AI Office behind a home
        # or company CA (https://ai-office.home) works as it does for curl and Codex.
        gw = {"ANTHROPIC_BASE_URL": url, "ANTHROPIC_API_KEY": key, "ANTHROPIC_AUTH_TOKEN": key,
              "NODE_USE_SYSTEM_CA": "1", "ANTHROPIC_CUSTOM_HEADERS": f"x-ai-office-pull-request: {pr or ''}"}
        # A 0600 file, never the command line, so the key isn't visible in `ps`.
        sf = Path(tmp) / "settings.json"
        sf.touch(mode=0o600)
        sf.write_text(json.dumps({"env": gw}))
        cmd += ["--settings", str(sf)]
        env = {**os.environ, **gw}
        try:
            r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, env=env,
                               cwd=str(workdir or tmp), timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            raise ProviderError(f"claude timed out after {TIMEOUT}s")
        if r.returncode != 0:
            raise ProviderError((r.stderr or r.stdout or "claude failed with no output").strip()[-1500:])
        try:
            out = json.loads(r.stdout)
        except json.JSONDecodeError:
            return r.stdout
        if out.get("is_error"):
            raise ProviderError(str(out.get("result") or out)[:1500])
        return out.get("result") or ""
