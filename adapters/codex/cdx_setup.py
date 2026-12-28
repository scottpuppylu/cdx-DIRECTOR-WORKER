"""Install the project-local Codex adapter and find its active hooks."""

import functools
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from time import strftime

from runtime import HERE, ROOT, Refused, base_common, base_module, git, require, run, tool


# 5.0.0 KI-161 (C4V): PostToolUse only for the tools that can write a file (a patch, or exec / js code holding one):
# cdx_checks adds the base kind=rule_change audit line when one of them wrote a rules file.
EVENTS = {"PreToolUse": ".*", "SessionStart": "^(startup|resume|clear|compact|fork)$",
          "PostCompact": "^(manual|auto)$", "SubagentStart": ".*", "UserPromptSubmit": None, "Stop": None,
          "PostToolUse": "^(apply_patch|Edit|Write|exec|js)$"}
BEGIN = "<!-- cdxdw:begin -->"
END = "<!-- cdxdw:end -->"
PROFILE = "adapters/codex/SETUP.json"
SKILL = "skills/cdx-resume/SKILL.md"
INSTALLED_SKILL = ".agents/" + SKILL
# The host's limit for one hook run. It must stay above the worst case of the timeouts inside one run (PreToolUse:
# checkout 2 + primary 2 + hook_guard and usage_line together 16 (KI-615) + spec_gate 5 = 25 s, and for a deny the action log line
# (5.0.0 KI-198: git common dir 2 + lock wait 3) = 30 s; Stop: 2 + 2 + stop_gate 15 (KI-630) + lang_check 5 = 24 s), with room for Python start-up;
# selftest_cdx locks this. Codex reads it as seconds. It is part of the definition the user trusted: another number would switch
# the hooks off until he trusts them again, so the 60 / 90 s of the base (KI-432) are not taken over; cdx_hook.LIMIT (half of it, counted from the start of the process: KI-556) answers first.
HOOK_TIMEOUT = 40
# 6.0.0 (KI-479): from this version on Codex stops a call whose guard did not start, died or was cut off, when the hook says
# onFailure: block (openai/codex#62831); an older one ignores the word. The word is part of what the user trusted, as the timeout is: written
# into a hook he trusted before, or trusted by an older Codex that did not see it, it would switch the guard off. So only a new hook gets it.
FAILURE_SINCE = (0, 173, 0)
ADAPTER_FILES = (SKILL, "artifacts.py", "cdx_usage.py", "runtime.py", "cdxdw.py", "cdx_setup.py", "cdx_rpc.py", "cdx_review.py",
                 "desktop.py", "cdx_lifecycle.py", "cdx_approval.py", "cdx_consent.py", "cdx_talk.py", "cdx_after.py", "cdx_checks.py",
                 "BASE_SYNC.json", "VARIANT.json", "cdx_hook.py")  # cdx_hook.py starts all the others: written last


def path_at(root, *parts):
    path = root.joinpath(*parts)
    if path != path.resolve():
        raise Refused(f"路徑指向別處：{path}")
    return path


def hook_commands(director):
    hook = director / "adapters" / "codex" / "cdx_hook.py"
    return ("-I", "-B", "-X", "utf8", str(hook), "--director", str(director))


def windows_quote(argv):
    return " ".join("'" + arg.replace("'", "''") + "'" for arg in argv)


def shell_command(argv):
    return "& " + windows_quote(argv) if os.name == "nt" else shlex.join(argv)


def doctor_command(work, director):
    return shell_command((sys.executable, "-I", "-B", "-X", "utf8",
                          str(director / "adapters" / "codex" / "cdxdw.py"),
                          "--repo", str(work), "doctor", "--live"))


@functools.lru_cache(maxsize=None)
def codex_version(program=None):
    """(major, minor, patch) of the Codex that is here, or None: none found, or it does not say."""
    program = program or shutil.which("codex")
    try:
        said = run(program, "--version", timeout=20).stdout if program else ""
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    hit = re.search(r"\b(\d+)\.(\d+)\.(\d+)(-[\w.]+)?", said or "")
    if not hit:
        return None
    number = tuple(map(int, hit.group(1, 2, 3)))
    return None if hit[4] and number == FAILURE_SINCE else number  # an alpha of that very version may not know the word yet


def old_handler(work, director, event="PreToolUse"):
    """The hook of this package that stands in this folder's hooks.json, or None."""
    tail = hook_commands(director)
    try:
        groups = json.loads((work / ".codex" / "hooks.json").read_text(encoding="utf-8-sig"))["hooks"][event]
        return next((item for group in groups for item in group["hooks"]
                     if managed_hook(item, event, (" " + windows_quote(tail), " " + shlex.join(tail)))), None)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def failure_policy(work, director, codex=None):
    """(does a guard that does not start stop the call here, why). A hook that is there stays as it is; a new worktree does as the main folder."""
    old = old_handler(work, director) or old_handler(director.parent, director)
    if old:
        return (True, "寫在這個專案的 Hook 裡") if old.get("onFailure") == "block" else (
            False, "這份 Hook 是以前信任過的，沒有寫；加上去 Codex 會先停用它，要使用者重新信任，所以不自動加")
    version = codex_version(codex)
    if version is None:
        return False, "查不到 Codex 的版本"
    return version >= FAILURE_SINCE, f"Codex {'.'.join(map(str, version))}，{'.'.join(map(str, FAILURE_SINCE))} 起才有這個設定"


def failure_line(work, director, codex=None):
    stops, why = failure_policy(work, director, codex)
    return f"CDX_HOOK_FAILURE: {'STOPS 守門起不來時，Codex 會停下那個動作' if stops else 'GOES_ON 守門起不來時，Codex 會照樣執行'}（{why}）"


def hook_handler(director, event, stops=False):
    argv = (sys.executable, *hook_commands(director))
    if os.name == "nt" and any(any(c in arg for c in "\r\n`") for arg in argv):
        raise Refused("Hook 路徑含控制字元")
    return {"type": "command", "command": shell_command(argv), "commandWindows": "& " + windows_quote(argv),
            "statusMessage": f"cdxdw {event}", "timeout": HOOK_TIMEOUT,
            **({"onFailure": "block"} if stops and event == "PreToolUse" else {})}


def managed_hook(item, event, suffixes):
    return (isinstance(item, dict) and item.get("statusMessage") == f"cdxdw {event}"
            and any(isinstance(item.get(key), str) and item[key].endswith(suffixes)
                    for key in ("command", "commandWindows")))


def settings(work, director, enabled=True, codex=None):
    path = work / ".codex" / "hooks.json"
    if not enabled and (not path.is_file() or path != path.resolve()
                        or git(work, "ls-files", "--", ".codex/hooks.json")):
        return None
    path_at(work, ".codex", "hooks.json")
    if enabled and git(work, "ls-files", "--", ".codex/hooks.json"):
        raise Refused("已追蹤的 .codex/hooks.json 需要由操作者設定本機 Hook")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {"hooks": {}}
    except (OSError, ValueError):
        if enabled:
            raise
        return None
    if not isinstance(data, dict) or not isinstance(data.get("hooks", {}), dict):
        if enabled:
            raise Refused(".codex/hooks.json 需要 hooks 物件")
        return None

    tail = hook_commands(director)
    suffixes = (" " + windows_quote(tail), " " + shlex.join(tail))
    hooks = data.setdefault("hooks", {})
    changed = False
    for event, matcher in EVENTS.items():
        groups = hooks.get(event, [])
        if not isinstance(groups, list) or any(not isinstance(group, dict) or
                                               not isinstance(group.get("hooks"), list) for group in groups):
            if enabled:
                raise Refused(f"{event} 的 Hook 格式有誤")
            continue
        retained = []
        for group in groups:
            handlers = [item for item in group["hooks"] if not managed_hook(item, event, suffixes)]
            if len(handlers) == len(group["hooks"]):
                retained.append(group)
            elif handlers:
                retained.append(dict(group, hooks=handlers))
        if enabled:
            group = {"hooks": [hook_handler(director, event, event == "PreToolUse" and failure_policy(work, director, codex)[0])]}
            if matcher is not None:
                group["matcher"] = matcher
            retained.append(group)
        if retained != groups:
            changed = True
            if retained:
                hooks[event] = retained
            else:
                hooks.pop(event, None)
    return (path, data) if enabled or changed else None


def director_config(director):
    state = path_at(director, "director_work.json")
    if not state.is_file():
        return None
    value = json.loads(state.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise Refused("director_work.json 需要 JSON 物件")
    return value


def hooks_enabled(director):
    profile = path_at(director, PROFILE)
    if profile.is_file():
        value = json.loads(profile.read_text(encoding="utf-8-sig"))
        if not isinstance(value, dict) or type(value.get("hooks")) is not bool:
            raise Refused("Codex 安裝設定中的 hooks 值不正確")
        return value["hooks"]
    return True


def skill_plan(work):
    destination = path_at(work, INSTALLED_SKILL)
    payload = (HERE / SKILL).read_bytes()
    if git(work, "ls-files", "--", INSTALLED_SKILL):
        raise Refused("續接技能已被 Git 追蹤，請先確認專案的版本")
    if destination.exists() and destination.read_bytes() != payload:
        raise Refused("已有不同版本的續接技能，請先備份及確認")
    return destination, payload


def setup_ready(work, director):
    enabled = hooks_enabled(director)
    if enabled or work != director.parent:
        skill, payload = skill_plan(work)
        if not skill.is_file() or skill.read_bytes() != payload:
            raise Refused("Codex 續接技能尚未安裝")
    script = director / "adapters" / "codex"
    for name in ADAPTER_FILES:
        if not path_at(script, name).is_file():
            raise Refused(f"本機轉接檔缺失：{name}")
        if HERE != script and (script / name).read_bytes() != (HERE / name).read_bytes():
            raise Refused(f"本機轉接檔已變更或需要更新：{name}")
    require(tool("install", "check", "--to", director / "tools"), "共用工具驗證", "INSTALL_CHECK: PASS")
    if enabled:
        path, wanted = settings(work, director)
        if not path.is_file() or json.loads(path.read_text(encoding="utf-8-sig")) != wanted:
            raise Refused("專案 Hook 設定尚未安裝或已變更")
    return enabled


def configure_worktree(work, director, enabled=None, codex=None):
    if enabled is None:
        enabled = hooks_enabled(director)
    settings(work, director, enabled, codex)
    common = base_common()
    if enabled or work != director.parent:
        skill, payload = skill_plan(work)
        ignore = ["--add", "/" + INSTALLED_SKILL]
        if enabled:
            ignore += ["--add", "/.codex/hooks.json"]
        result = tool("bootstrap_repo", "--repo", work, *ignore)
        require(result, "本機設定忽略規則", "BOOTSTRAP_REPO: DONE")
        if enabled:
            require(tool_git_ignore(work, ".codex/hooks.json"), "Hook 必須是本機檔案")
        require(tool_git_ignore(work, INSTALLED_SKILL), "續接技能必須是本機檔案")
        if read_existing(skill) != payload:
            common.write_bytes_atomic(skill, payload)
    plan = settings(work, director, enabled, codex)
    if plan:
        path, data = plan
        if not path.is_file() or json.loads(path.read_text(encoding="utf-8-sig")) != data:
            common.write_json_atomic(path, data)


def tool_git_ignore(work, path):
    return run("git", "-C", work, "check-ignore", "--", path)


def read_existing(path):
    return path.read_bytes() if path.is_file() else b""


def language_settings(config):
    base = base_module("lang_check")
    settings, problems = base.settings_from(config)
    if settings is None and not problems:
        settings, problems = base.settings_from({"language": {}})
    if problems:
        raise Refused("專案語言設定有誤：" + "，".join(problems))
    if any("\n" in settings[key] or "\r" in settings[key] for key in ("user", "label")):
        raise Refused("語言設定必須在同一行")
    return settings


def project_agents(repo, language):
    path = path_at(repo, "AGENTS.md")
    original = read_existing(path)
    variant = json.loads((HERE / "VARIANT.json").read_text(encoding="utf-8"))
    source = Path(variant["rules_section"])
    if source.is_absolute() or ".." in source.parts:
        raise Refused("VARIANT.json 的 rules_section 必須是規則包內的相對路徑")
    rule = path_at(ROOT, *source.parts).read_text(encoding="utf-8")
    block = f"{BEGIN}\n{rule.rstrip()}\n\n- 語言：{language['label']}\n{END}\n".encode()
    start, finish = BEGIN.encode(), END.encode()
    if original.count(start) != original.count(finish) or original.count(start) > 1:
        raise Refused("AGENTS.md 有不完整的 cdxdw 標記")
    if start in original:
        prefix, _, previous = original.partition(start)
        body, _, suffix = previous.partition(finish)
        if not body or finish in prefix:
            raise Refused("AGENTS.md 的 cdxdw 標記順序有誤")
        return path, prefix + block.rstrip(b"\n") + suffix
    return path, original + (b"\n\n" if original else b"") + block


def installed_version(director):
    try:
        return str(json.loads((director / "tools" / "INSTALL_MANIFEST.json").read_text(encoding="utf-8-sig"))["version"])
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def save_adapter(repo, director, version):
    """The files of this package that are installed now, and their section of AGENTS.md, beside the backup the base makes of the
    tools: `rollback` puts them back (KI-422)."""
    source = path_at(director, "adapters", "codex")
    names = [path.relative_to(source) for path in source.rglob("*") if path.is_file() and "__pycache__" not in path.parts]
    if not version or not names:
        return
    common = base_common()
    folder = common.free_path(director / f"adapters.bak-{version}-{strftime('%Y%m%d-%H%M%S')}")
    for name in names:
        common.write_bytes_atomic(folder / "codex" / name, (source / name).read_bytes())
    text = read_existing(path_at(repo, "AGENTS.md"))
    if BEGIN.encode() in text and END.encode() in text:
        common.write_bytes_atomic(folder / "AGENTS.section.md", text[text.index(BEGIN.encode()):text.index(END.encode()) + len(END)])


def for_the_user(text, repo, before):
    """What the base installer says that somebody has to act on. It was read here for its last line only, so the question of an
    upgrade was written down as asked and nobody saw it (6.0.0)."""
    out, open_block = [], False
    for line in text.splitlines():
        if line.startswith(("ASK_USER", "~ LOCAL_CHECKS")):
            open_block = True
        elif not line.startswith("  "):
            open_block = False
        if open_block or line.startswith(("~ BACK", "~ CONSENT_STOPPED", "~ NOT_CHECKED", "~ INTERRUPTED", "NEXT")):
            out.append(line + ("（這個數字在 Codex 只給 DW 自己算用量；Codex 真正的壓縮門檻是使用者層的 model_auto_compact_token_limit，DW 不改它）"
                               if line.endswith("[window]") else ""))
    return out


def rollback(repo, director, version, rules, execute):
    """Back to an older version in one command (KI-422): the files of this package first (they run with both versions of the
    tools), then the tools by the base (install.py rollback), then the check of the version that is back. The hooks are the
    same lines in both, so Codex goes on trusting them. Nothing of the project is deleted."""
    tools = path_at(director, "tools")
    if rules:
        rules = Path(rules).resolve()
        version, source = (rules / "VERSION").read_text(encoding="utf-8-sig").strip(), rules / "adapters" / "codex"
    else:
        saved = sorted(director.glob(f"adapters.bak-{version or '*'}-*"), key=lambda p: p.stat().st_mtime)
        saved = [p for p in saved if not p.name.startswith(f"adapters.bak-{installed_version(director)}-")]
        if not saved:
            raise Refused(f"沒有 {version or '舊版'} 的備份（DIRECTOR/adapters.bak-*）：用 --rules 指到那一版的規則包")
        version, source = saved[-1].name[len("adapters.bak-"):].rsplit("-", 2)[0], saved[-1] / "codex"
    if not (source / "cdx_hook.py").is_file():
        raise Refused(f"{source} 沒有這個平台版的檔案")
    command = ["install", "rollback", "--to", tools, "--version", version, "--repo", repo, "--platform-done", *(["--rules", rules] if rules else [])]
    plan = require(tool(*command), "退回預覽")
    if not execute:
        print(plan.strip())
        print(f"CDX_ROLLBACK: PLAN version={version}（加 --execute 才做；專案的檔案和紀錄都不刪）")
        return
    common, deployed = base_common(), path_at(director, "adapters", "codex")
    save_adapter(repo, director, installed_version(director))
    for path in sorted(p for p in source.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        common.write_bytes_atomic(deployed / path.relative_to(source), path.read_bytes())
    done = tool(*command, "--execute", timeout=300)
    print(done.stdout.strip())
    require(done, "共用工具退回")
    section = source.parent / "AGENTS.section.md"
    agents = path_at(repo, "AGENTS.md")
    text = read_existing(agents)
    if not rules and section.is_file() and BEGIN.encode() in text and END.encode() in text:
        common.write_bytes_atomic(agents, text[:text.index(BEGIN.encode())] + section.read_bytes() + text[text.index(END.encode()) + len(END):])
    if rules:  # its own installer writes the rest: the section of AGENTS.md, the skill
        require(run(sys.executable, "-I", "-B", "-X", "utf8", source / "cdxdw.py", "--repo", repo, "install", "--execute", timeout=300), "舊版的安裝")
    checked = require(run(sys.executable, "-I", "-B", "-X", "utf8", deployed / "cdxdw.py", "--repo", repo, "doctor", timeout=120), "退回之後的檢查")
    print(checked.strip())
    print(f"CDX_ROLLBACK: DONE version={version}（檔案、掛鉤和檢查都是那一版的；要再升級就重跑新版的 install --execute）")


def install(repo, director, mode, execute, hooks=None, *, configure_host=True, codex=None):
    director = path_at(repo, "DIRECTOR")
    if git(repo, "ls-files", "--", "DIRECTOR"):
        raise Refused("DIRECTOR 已被 Git 追蹤，請先處理這份紀錄的保存方式")
    config = director_config(director)
    previous_mode = (config or {}).get("mode", "general")
    effective_mode = mode or previous_mode
    enabled = hooks_enabled(director) if hooks is None else hooks
    if configure_host:
        settings(repo, director, enabled, codex)
        if enabled:
            skill_plan(repo)
    defaults = json.loads((ROOT / "director_work.example.json").read_text(encoding="utf-8-sig"))
    if config is None:
        config = defaults.copy()
        config.pop("strength", None)
    config["mode"] = effective_mode
    config["hooks"] = enabled  # KI-524: the example says false; the file says what this install really did
    config.setdefault("language", defaults["language"])
    language = language_settings(config)
    runtime = config.setdefault("runtime", {})
    if not isinstance(runtime, dict):
        raise Refused("runtime 需要 JSON 物件")
    usage = runtime.setdefault("usage", {})
    rules_load = runtime.setdefault("rules_load", {})
    danger = runtime.setdefault("danger", {})
    if not all(isinstance(block, dict) for block in (usage, rules_load, danger)):
        raise Refused("runtime 的 usage、rules_load 與 danger 需要 JSON 物件")
    platform_rules = danger.setdefault("extra_rules", [])
    if not isinstance(platform_rules, list):
        raise Refused("runtime.danger.extra_rules 需要 JSON 清單")
    if not any(isinstance(rule, dict) and rule.get("id") == "CDX_USER_SETTINGS" for rule in platform_rules):
        names = ("config.toml", "*.config.toml", "hooks.json", "requirements.toml")
        paths = [f"~/.codex/{name}" for name in names]
        if os.environ.get("CODEX_HOME"):
            paths += [(Path(os.environ["CODEX_HOME"]).resolve() / name).as_posix() for name in names]
        platform_rules.append({"id": "CDX_USER_SETTINGS", "what": "user-level Codex settings",
                               "match": r"(?!)", "paths": paths, "reason": "由操作者維護使用者層設定"})
    usage.setdefault("file", "usage.json")
    rules_load.setdefault("sessions_log", ".dw_state/codex-sessions.jsonl")
    rules_load.setdefault("log", ".dw_state/codex-rules.jsonl")
    rules_load.setdefault("expect", ["AGENTS.md"])
    agents, rules = project_agents(repo, language)
    path_at(repo, ".gitignore")  # the path check only; the line is written below with ensure_gitignore
    install_args = ("install", "--rules", ROOT, "--to", director / "tools")
    installer = tool("install", *install_args)
    text = require(installer, "共用工具安裝預覽")
    if not text.splitlines() or not text.splitlines()[-1].startswith(("INSTALL: DRY_RUN ", "INSTALL: OK ")):
        raise Refused("共用工具安裝預覽沒有結論")
    if not execute:
        print(text.splitlines()[-1])
        hook_mode = "on" if enabled else "off"
        print(f"CDX_INSTALL: PLAN mode={effective_mode} hooks={hook_mode} DIRECTOR/ AGENTS.md .gitignore")
        return
    common = base_common()
    # 5.0.0 C4V A4 (L4 S9, KI-256): the base _runtime.ensure_gitignore writes the line, as every install path does: it
    # adds only what is missing, at the end, and keeps the file's BOM and its LF or CRLF (this used to append LF).
    ensure_gitignore = base_module("_runtime").ensure_gitignore
    ensure_gitignore(repo, ["/DIRECTOR/"])
    require(tool_git_ignore(repo, "DIRECTOR/INDEX.md"), "DIRECTOR 必須被 Git 忽略")
    before = installed_version(director)
    if before != (ROOT / "VERSION").read_text(encoding="utf-8-sig").strip():
        save_adapter(repo, director, before)
    done = require(tool("install", *install_args, "--execute", timeout=300), "共用工具安裝")
    for line in for_the_user(done, repo, before):
        print(line, flush=True)
    if not done.splitlines() or not done.splitlines()[-1].startswith(("INSTALL: DONE ", "INSTALL: OK ")):
        raise Refused("共用工具安裝沒有結論")
    deployed = path_at(director, "adapters", "codex")
    for name in ADAPTER_FILES:
        common.write_bytes_atomic(path_at(deployed, name), (HERE / name).read_bytes())
    state = path_at(director, "director_work.json")
    before = read_existing(state)
    if not before or json.loads(before.decode("utf-8-sig")) != config:
        common.write_json_atomic(state, config)
    templates = ROOT / "templates"
    contents = {name: (templates / name).read_bytes()
                for name in ("BRIEF.md", "PO_PENDING.md", "DECISION_REGISTER.md", "RESUME_STATE.md")}
    contents["DIRECTOR_LOG.md"] = b"# Director log\n"
    contents["INDEX.md"] = (
        f"# {repo.name}\n\n回報語言：{language['label']}\n\n"
        "- 初衷與驗收：[BRIEF.md](BRIEF.md)\n"
        "- 決定：[DECISION_REGISTER.md](DECISION_REGISTER.md)\n"
        "- 進度與下一步：[RESUME_STATE.md](RESUME_STATE.md)\n"
        "- 待答：[PO_PENDING.md](PO_PENDING.md)\n"
        "- 派工：[DIRECTOR_LOG.md](DIRECTOR_LOG.md) · [orders](orders/)\n"
        "- 交接：[HANDOFF_MANIFEST.md](HANDOFF_MANIFEST.md)（匯出後產生）\n"
    ).encode()
    for name, payload in contents.items():
        target = path_at(director, name)
        if not target.exists():
            common.write_bytes_atomic(target, payload)
    path_at(director, "orders").mkdir(exist_ok=True)
    # 5.0.0 KI-095 sync (base bootstrap_repo): the project's `/DIRECTOR/` line can be missing in another clone, so the
    # folder also ignores itself (`*`); a DIRECTOR/.gitignore already there is left as it is
    own = path_at(director, ".gitignore")
    if not os.path.lexists(own):
        ensure_gitignore(director, ["*"])
    common.write_bytes_atomic(agents, rules)
    policy = failure_line(repo, director, codex) if enabled else ""
    if configure_host:
        configure_worktree(repo, director, enabled, codex)
    common.write_json_atomic(path_at(director, PROFILE), {"hooks": enabled})
    # 6.0.0 (KI-347, KI-374): the table of the user's requests, and where this project keeps its switches. The base installer
    # does it for a project it can recognise; at a first install here the config is written only after it ran.
    for line in base_module("install").request_lines(director / "tools", make=True):
        print(line, flush=True)
    if enabled:
        print(policy, flush=True)
        print("CDX_INSTALL: APPLIED hooks=on (由 Codex 查核 Hook 信任)", flush=True)
    else:
        print("CDX_INSTALL: APPLIED hooks=off (可直接繼續，派工由規格關卡驗證)")
