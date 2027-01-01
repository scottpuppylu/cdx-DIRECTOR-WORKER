"""What the hook answers to each Codex event: it translates the event for the shared checks. Codex starts cdx_hook.py, which
loads this file and answers in its place when that fails."""

import argparse
from functools import lru_cache
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cdx_after
import cdx_approval
import cdx_consent
import cdx_hook
from cdx_setup import director_config, doctor_command, hooks_enabled
from cdx_lifecycle import (UNSENT, Delivery, box_failed, hear, keep, resume_failure, resume_told, tell, waiting_notices,
                           CODE_TOOLS, PATCH_PATH, PATCH_TOOLS, PATH_FIELDS, READ_TOOLS, SHELL_TOOLS, STEP_TIMEOUT,
                           code_text, js_string, language, language_line, nested_tools, patch_in_code, patch_targets, pre_tool,
                           record_rules, shell_commands, shell_view, stopping)
from runtime import TOOLS, Refused, base_module, checkout, contained, git, primary, specification, tool

READ_COMMANDS = {"ls", "pwd", "rg", "grep", "cat", "get-location", "get-content",
                 "get-item", "get-childitem", "select-string", "test-path"}
# 6.0.0 KI-441: what may stand behind a | in a line of reads. They change nothing whatever their arguments (`sort -o`, `uniq IN OUT` and
# `tee` write, so they are not here), and a script block or a calculated property needs a sign reads() does not let through.
READ_FILTERS = {"select-object", "measure-object", "sort-object", "format-table", "format-list", "format-hex", "out-string", "head", "tail", "wc"}
PURE_WORDS = {"join-path", "split-path", "resolve-path", "get-date"}  # KI-473: they only build a value; a read inside a bracket
PRINTS = {"write-output", "echo"}  # KI-523: they only print; the one place where the exit code of the command before may stand
EXIT_CODE = re.compile(r"\$(?:LASTEXITCODE\b|\?)", re.I)
# KI-473: quoted text as bash and as PowerShell read it (\" and typed curly quotes differ); what is left can be an operator there
BASH_TEXT = re.compile(r"""\\.|"(?:[^"\\`$]|\\.)*"|'[^']*'""")
PS_TEXT = re.compile("[\"\u201c-\u201e](?:[^\"\u201c-\u201e`]|`.)*[\"\u201c-\u201e]|['\u2018-\u201b][^'\u2018-\u201b]*['\u2018-\u201b]")
SINGLE_QUOTES = "'\u2018\u2019\u201a\u201b"
GIT_BRACES = re.compile(r"@\{[\w.:/+-]*\}|\{[\w.*/-]*(?:,[\w.*/-]*)+\}")  # HEAD@{1}, @{u}, a.{txt,md}: no command in it for either shell
# AGENTS.md is not here since 5.0.0 KI-217: it is CDX_AGENTS_MD below, as strong as the base G40 for CLAUDE.md.
PROTECTED = {".git", ".codex", ".github", ".gitignore"}
STATE_PROTECTED = {"adapters", "tools", "brief-history", "director_work.json"}
# Operator-only commands are matched on the command itself (its program, its subcommand, a script run by
# `<runner> run`, its flags), never on quoted text: `git commit -m "release notes"` is not a release.
OPERATOR_WORDS = {"push", "publish", "deploy", "release", "clean", "stash", "remove-item", "rm", "rmdir", "del"}
GIT_OPERATOR_WORDS = OPERATOR_WORDS | {"reset", "tag", "config"}
GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}
GATE_SCRIPTS = {"spec_gate.py", "gate_check.py"}
# 4.0.0 cdx.14: git subcommands with read forms the base hook_guard knows (B9a git_change: stash list / show, tag -l,
# config --get / --list / one key, clean -n). Their read forms are not operator-only; every write form still is.
# push stays operator-only even as a dry run: it still reaches the remote with the user's credentials.
GIT_READ_FORMS = {"stash", "tag", "config", "clean"}
# 5.0.0 KI-024: the action a word of an operator-only command stands for.
ACTION_OF = {"rm": "delete", "rmdir": "delete", "del": "delete", "remove-item": "delete"}
# 5.0.0 KI-021: tools that neither write nor reach outside (waiting, talking to the user, a note to a subagent the
# agent already runs) pass like the reading tools; tools that start or steer other agents or worktrees, or type into
# a running process, wait for the approved spec like a write; any other tool name passes and is written to
# DIRECTOR/.dw_state/codex-unlisted.jsonl (ALLOW_UNLISTED), so a new tool is seen without stopping work.
QUIET_TOOLS = {"wait", "sleep", "send_message_to_user_async", "followup_task"}
DISPATCH_TOOLS = {"Agent", "spawn_agent", "send_input", "send_message", "EnterWorktree", "create_worktree",
                  "write_stdin"}
CONTEXT_EVENTS = {"PreToolUse", "PostToolUse", "SessionStart", "SubagentStart", "UserPromptSubmit"}  # additionalContext
# MCP tools (mcp__server__tool) by the first word of the tool's name: reading verbs pass; sending, publishing,
# deleting and paying need the user's words on record (KI-024, KI-372); anything else waits for the approved spec.
MCP_READ = {"get", "list", "read", "search", "find", "query", "fetch", "describe", "show", "view", "lookup", "count",
            "check", "inspect", "preview", "resolve", "explain", "validate", "whoami", "status", "info", "analyze",
            "aggregate", "summarize"}
MCP_CONSENT = {"send": "send", "post": "send", "share": "send", "forward": "send", "reply": "send", "invite": "send",
               "upload": "send", "publish": "publish", "release": "publish", "deploy": "deploy", "push": "push",
               "merge": "push", "delete": "delete", "remove": "delete", "trash": "delete", "destroy": "delete",
               "drop": "delete", "purge": "delete", "pay": "pay", "purchase": "pay", "buy": "pay", "transfer": "pay",
               "charge": "pay", "refund": "pay"}
# 6.0.0 KI-449: what the messages of DW themselves tell the agent to run, so no check may stop it: {tool: (its first words, its options)}.
# They read, or keep a record in DIRECTOR; `pause_ctl.py stop` ends only processes of this project. An option not named here, or a
# short form of one, waits for the brief as before. `name=` takes a value, `name+` the words after it. test_b20_suggested.py asks for each.
# The one list of them: a new reading action (KI-536: `have_it.py told`; one of dw.py too) gets its word here and nowhere else, after somebody
# read in its code that it writes nothing, or only a record in DIRECTOR (6.1.0: `have_it.py again` counts what he had to say twice; `rule_hints.py approve`
# keeps an approval only with --message, which it looks up in the conversation). A line of this table runs only alone: told_to_run and command_words see to that.
TOLD_TO_RUN = {
    "stop_gate.py": ("check wake leftovers timers timer-add timer-done", "config= window= reset= from-usage write no-os-wake margin= id= at= what= by= message= strict"),
    "wake_os.py": ("wakes list", "config="), "pause_ctl.py": ("procs stop", "director= root= pause settle="), "_runtime.py": ("", "config= check"),
    "dw.py": ("start have list health", "repo="), "safe_hook_guard.py": ("", "restore"), "have_it.py": ("find stopped siblings lessons decisions told again", "director= max= files+ about= foundation"), "notices.py": ("report answer", "text= until= item= repo="), "rule_hints.py": ("approve", "action= message="),
    "loop_guard.py": ("scan", "audit= transcript= no-subagents session= json out="), "poll_hint.py": ("report", "log= since= days= window= times= json"),
    "worktree.py": ("status cwd same merged", ""), "audit_log.py": ("verify head cite", "log="), "handoff.py": ("export verify", "director="),
    "request_ledger.py": ("later waits mentions handover", "director= on= key= answer="), "spec_gate.py": ("check", "brief="),
    "gate_check.py": ("", "brief= final= hash+ match+ evidence-dir="), "safety_gate.py": ("", "lock-tests+ plan-hash= order= repo="), "round_check.py": ("", "across+"),
    "dispatch_check.py": ("", "dup= order="), "memory_size_check.py": ("", "chain+ must-read= rules-file= max-bytes="), "pack_check.py": ("check", ""),
    "transcript_audit.py": ("blind", "pack= transcript="), "doctor.py": ("", "local-checks"), "cdxdw.py": ("doctor", "repo="), "cdx_consent.py": ("", ""),
}
WORKDIR_LITERAL = re.compile(r"""\bworkdir["']?\s*:\s*(?:"((?:[^"\\\r\n]|\\.)*)"|'((?:[^'\\\r\n]|\\.)*)')""")
COMPOUND = "看不出實際動作的複合命令：請拆成單一命令分次執行。"
# 5.0.0 common rule 3: every stop this hook makes, why a reminder is not enough, the way out, and calls that must
# pass (`negatives`, at least 3). 5.0.0 KI-251 (C4V CDX1): the field is `negatives` as in the base modules, this file
# is listed in VARIANT.json block_rule_modules, so the base rules_purpose_check reads this table too and runs each
# negative through false_block_probe below; selftest_cdx test_ki_021 also runs each one through the installed hook.
# `refines`: the base guard_rules.json rule this one is the Codex form of (hook_guard.first puts it first).
BLOCK_RULES = [
    {"id": "CDX_SPEC_BEFORE_LOCK",
     "purpose": "產品寫入、開工作樹、派工、在 Codex 跑非唯讀命令前，初衷卡要先由使用者在對話裡確認（R6）；DW 的訊息自己叫代理跑的檢查和紀錄（TOLD_TO_RUN）照跑",
     "why_not_remind": "還沒談定就動手，做出來的東西要整批重做；提醒擋不住已經跑掉的寫入和派工",
     "way_out": "把初衷卡給使用者看；使用者在對話裡說確認，原話寫進卡，代理跑 approve，Hook 自動核准",
     "negatives": [{"tool_name": "Bash", "tool_input": {"command": "git status"}},
               {"tool_name": "exec", "tool_input": 'await tools.exec_command({cmd: "rg -n \\"a|b\\" docs"})'},
               {"tool_name": "apply_patch", "tool_input": {"command": "*** Add File: DIRECTOR/NOTES.md\n+x"}},
               {"tool_name": "wait", "tool_input": {"cell_id": "1"}},
               {"tool_name": "mcp__files__list_files", "tool_input": {}},
               {"tool_name": "future_tool", "tool_input": {}}]},
    {"id": "CDX_IRREVERSIBLE",
     "purpose": "push、tag、發布、部署、刪除、reset、強制、對外發送、付款這類收不回來的動作，要對得到使用者說過的話",
     "why_not_remind": "動作一跑就收不回來（遠端、別人的信箱、錢）；提醒在動作之後才看得到",
     "way_out": "使用者說過了：代理讀懂那則，用 cdx_consent.py grant 記下來再跑一次，使用者不用多做；還沒說過：在對話裡說要做什麼，問他",
     "negatives": [{"tool_name": "Bash", "tool_input": {"command": 'git commit -m "release notes"'}, "locked": True},
               {"tool_name": "Bash", "tool_input": {"command": "git stash list"}, "locked": True},
               {"tool_name": "Bash", "tool_input": {"command": "git push origin topic"}, "locked": True,
                "said": "那個分支就照你講的處理吧"},
               {"tool_name": "mcp__mail__send_message", "tool_input": {}, "said": "內容沒問題，就這樣"}]},
    {"id": "CDX_PROTECTED_PATHS",
     "purpose": "閘門程式、快照、核准紀錄和 .git／.codex 等設定不由代理改",
     "why_not_remind": "改了閘門就等於沒有閘門；事後提醒時紀錄已經被換掉",
     "way_out": "要改閘門或設定，在對話裡說明原因，交給總監的工單處理；一般產品檔照常改",
     "negatives": [{"tool_name": "apply_patch", "tool_input": {"command": "*** Update File: product.txt\n+x"},
                "locked": True},
               {"tool_name": "apply_patch", "tool_input": {"command": "*** Add File: DIRECTOR/RESUME_STATE.md\n+x"}},
               {"tool_name": "Write", "tool_input": {"file_path": "DIRECTOR/INDEX.md"}}]},
    {"id": "CDX_AGENTS_MD",
     "purpose": "Codex 每次都讀的規則檔（任何一層的 AGENTS.md、AGENTS.override.md、Codex 全域的那兩個，以及 config.toml 的 "
                "project_doc_fallback_filenames 列的檔名）由使用者或總監定，"
                "代理不自己改；地位同 Claude 的 CLAUDE.md，強度照基板 G40",
     "why_not_remind": "代理改掉自己的規則檔，就能拿掉其他所有護欄；提醒出現時規則已經換掉，下一輪起就照新規則走",
     "way_out": "使用者自己改這個檔；總監的對話裡，使用者說過要改，總監用 cdx_consent.py grant 記下那則就放行（Codex 沒有確認視窗）；"
                "讀、搜尋、寫別的檔照常",
     "refines": "G40",
     "negatives": [{"tool_name": "Bash", "tool_input": {"command": "cat AGENTS.md"}},
               {"tool_name": "Bash", "tool_input": {"command": 'rg -n "rule" AGENTS.md'}},
               {"tool_name": "Bash", "tool_input": {"command": "git diff AGENTS.md"}},
               {"tool_name": "apply_patch", "tool_input": {"command": "*** Add File: docs/AGENTS-notes.md\n+x"},
                "locked": True},
               {"tool_name": "Write", "tool_input": {"file_path": "docs/agents_guide.md"}, "locked": True},
               {"tool_name": "Bash", "tool_input": {"command": "Get-Content TEAM_GUIDE.md"}}]},
    {"id": "CDX_COMPOUND",
     "purpose": "看不出實際動作的串接命令（; && | 重導向、$() ）不猜，請拆開；每一段都確定只是讀取的串接照跑",
     "why_not_remind": "串接裡可以藏 push 或刪除，Hook 讀不出來就等於沒檢查",
     "way_out": "拆成一個一個的命令；搜尋字串裡的 | 放在引號裡照常可用",
     "negatives": [{"tool_name": "Bash", "tool_input": {"command": 'rg -n "foo|bar" docs'}},
               {"tool_name": "Bash", "tool_input": {"command": "Select-String -Pattern 'a;b' notes.md"}},
               {"tool_name": "Bash", "tool_input": {"command": "Get-Content README.md; git status --short | Select-Object -First 5"}},
               {"tool_name": "Bash", "tool_input": {"command": 'git status --short; Write-Output "exit=$LASTEXITCODE"'}},
               {"tool_name": "Bash", "tool_input": {"command": "python -I -c \"from pathlib import Path; print(Path('a.md').read_text(encoding='utf-8'))\""}},
               {"tool_name": "Bash", "tool_input": {"command": 'git log --grep "fix (a)"'}},
               {"tool_name": "Bash", "tool_input": {"command": "Get-Content (Get-ChildItem docs)"}},
               {"tool_name": "Bash", "tool_input": {"command": "git log --oneline -3"}}]},
    {"id": "CDX_CANNOT_CHECK",
     "purpose": "Hook 讀不出這個呼叫（內容讀不到、看不出命令或檔案）或檢查本身出錯時，先停下這一步（逾時記成基板的 HOOK_BUSY）",
     "why_not_remind": "讀不出來就等於沒檢查，push 或刪除可能夾在裡面溜過去；提醒時動作已經跑完",
     "way_out": "改用一般寫法重送：一次一個命令、寫明檔名；檢查出錯就照訊息修好或跑 cdxdw doctor，不必關 Hook",
     "negatives": [{"tool_name": "Bash", "tool_input": {"command": "git diff --stat"}},
               {"tool_name": "Write", "tool_input": {"file_path": "DIRECTOR/NOTES.md"}},
               {"tool_name": "apply_patch", "tool_input": {"command": "*** Update File: product.txt\n+x"},
                "locked": True}]},
]
WAYS = {rule["id"]: rule["way_out"] for rule in BLOCK_RULES}
# A stop of a base check run first (hook_guard runtime.danger / DW6, usage_line) keeps the base rule's own id
# (DANGER_BLOCKED [D04] -> D04, USAGE_STOP: -> USAGE_STOP) and the base rule's own "Allowed: " way when it gives one.
BASE_RULE = re.compile(r"([A-Z][A-Z0-9_]*)(?::| \[([A-Za-z0-9_-]+)\])")
ASKED_WAY = "照上面印的做：先問使用者（他說過了就由代理記一筆，不用他多做一步），再照原樣跑一次"
BASE_WAY = "照上面原因寫的做法改；這條基板規則不適用這個專案時，請總監調整 director_work.json 的 runtime 設定（不必關 Hook）"
# 5.0.0 KI-198: every deny this hook gives is also a decision line in the base action log: the fields, the hash
# chain and the lock of tools/audit_log.py (decision_entry / append_entry), in the file the base runtime guard uses
# (setup_project_settings.py: director_work.json audit_log, else <git common dir>/director-audit/{worktree}-
# {container}.jsonl). The log is a record: when it cannot be written the deny stays a deny (one warning line on
# stderr), and an allowed call is never logged or stopped because of it. It is written in main(), not in denial():
# cdxdw check-tool previews a call with check_tool and must not log it. The lock wait is cut to AUDIT_LOCK_WAIT so
# the hook stays inside its limit. 5.0.0 C2W: the default file is the base formula (audit_log.default_log_path), not a
# copy of it here.
AUDIT_LOCK_WAIT = 3
DENY_RULE = re.compile(r"^\[([^\]\s]+)\] ")


def denial(reason, rule="CDX_CANNOT_CHECK", way=None):
    """5.0.0 (KI-042 sync, C1A ruling 13): a deny names its rule and ends with the allowed way; the default rule is
    the one for a call this hook cannot read or check. 5.0.0 C2W: the form is the base one, hook_guard.denial
    (`[RULE] text. Allowed: way`), shared by every adapter; written here only when hook_guard cannot be loaded."""
    way = way or WAYS[rule]
    guard = base_guard()
    if guard is not None and hasattr(guard, "denial"):
        return guard.denial(reason, rule, way)
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": f"[{rule}] {str(reason).rstrip()}. Allowed: {way}"}}


def base_denial(reason):
    """A stop given by a base check (pre_tool): under the base rule it names, else as a call that cannot be checked."""
    text = str(reason).strip()
    if text.startswith("HINT H-"):  # 6.1.0 (KI-540): held once for a second look; its own words say how to go on
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": text}}
    found = BASE_RULE.match(text)
    if not found:
        return denial(text)
    rule = found.group(2) or found.group(1)
    if text.startswith("ASK_FIRST"):  # 6.0.0 (KI-418): the base says how the user's yes is recorded; no setting has to change
        text = text.replace(" Allowed: ", "；")
        return denial(f"{cdx_consent.plain_delete(text).rstrip('。')}。{cdx_consent.NO_FORCE}" if rule == "G10" else text, rule, ASKED_WAY)
    head, said, way = text.rpartition(" Allowed: ")
    return denial(head, rule, way.strip()) if said and way.strip() else denial(text, rule, BASE_WAY)


# 5.0.0 KI-217: the rules files Codex loads every turn (learn.chatgpt.com/docs/agent-configuration/agents-md: in the
# Codex home AGENTS.override.md, else AGENTS.md; in each folder from the project root down AGENTS.override.md, then
# AGENTS.md). Writing, moving or deleting one, by a write tool, a patch or a shell line (> , mv, rm, sed -i,
# Set-Content ...), is matched by the base hook_guard's own path-rule matcher (shell_write), with the decision of the
# base rule G40 (CLAUDE.md) read from guard_rules.json: worker deny, director ask. Codex fails open on a hook "ask"
# (it reports the hook as failed and runs the call), so an ask here is the KI-024 route: the user's words
# on record (cdx_consent.py) cover the change of that file. The installer's own AGENTS.md block (cdx_setup) is written by Python, not by a tool call.
# KI-218: the names in project_doc_fallback_filenames (read where Codex reads it: the Codex home config.toml and each
# project .codex/config.toml from the project root down to the cwd, learn.chatgpt.com/docs/config-file/config-advanced)
# are rules files too, at any depth. A config that is missing, cannot be read or lists nothing keeps the scope above;
# it never stops a call by itself. 5.0.0 C2W: the key is read with the base _runtime.toml_key (tomllib on 3.11+, its
# own top-level reader on 3.9 / 3.10); no TOML reader of its own here. No new dependency.
RULES_FILE_NAMES = ("AGENTS.md", "AGENTS.override.md")
FALLBACK_KEY = "project_doc_fallback_filenames"
CONFIG_LIMIT = 1 << 20
RULES_FILE_TOOLS = ["Write", "Edit", "MultiEdit", "NotebookEdit"]
RULES_FILE_MIRRORS = "G40"
RULES_FILE_TEXT = ("AGENTS.md／AGENTS.override.md（以及 config.toml 的 project_doc_fallback_filenames 列的檔名）是 Codex "
                   "每輪都讀的規則檔（等同 Claude 的 CLAUDE.md），由使用者或總監維護，代理不寫、不搬、不刪。")


def toml_names(text):
    """The file names of project_doc_fallback_filenames in one config.toml text; [] when unreadable or absent."""
    try:
        value = base_module("_runtime").toml_key(text, FALLBACK_KEY)
    except (ImportError, AttributeError):
        return []
    if not isinstance(value, list):
        return []
    return [name for name in value if isinstance(name, str) and name and name == name.strip() and len(name) <= 255
            and name not in (".", "..") and not re.search(r'[\\/*?\x00-\x1f]', name)]


def config_files(start):
    """The config.toml files Codex reads project_doc_fallback_filenames from: the Codex home one, and .codex/config.toml
    in each folder from START up to the project root (a folder with .git), as Codex walks it."""
    files = [Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser() / "config.toml"]
    try:
        here = Path(start).resolve()
    except (OSError, RuntimeError, ValueError):
        return files
    for _ in range(64):
        files.append(here / ".codex" / "config.toml")
        if (here / ".git").exists() or here.parent == here:
            break
        here = here.parent
    return files


def fallback_names(start):
    names = []
    for path in config_files(start):
        try:
            if path.is_file() and path.stat().st_size <= CONFIG_LIMIT:
                names += toml_names(path.read_bytes().decode("utf-8"))
        except (OSError, UnicodeDecodeError):
            continue
    return [name for name in dict.fromkeys(names) if name.lower() not in {n.lower() for n in RULES_FILE_NAMES}]


def rules_file_globs(start=None):
    globs = [f"**/{name}" for name in RULES_FILE_NAMES] + [f"~/.codex/{name}" for name in RULES_FILE_NAMES]
    if os.environ.get("CODEX_HOME"):
        globs += [(Path(os.environ["CODEX_HOME"]).expanduser().resolve() / name).as_posix() for name in RULES_FILE_NAMES]
    if start is not None:
        globs += [f"**/{name}" for name in fallback_names(start)]
    return globs


def rules_file_probes(call, work):
    """The calls the base matcher reads: an Edit for each file a write tool or patch changes, and the shell commands
    as hook_guard sees them (Bash or PowerShell, one per command of a code tool)."""
    name, data = call.get("tool_name"), call.get("tool_input")
    cwd = call.get("cwd") or str(work)
    paths = []
    if name in PATCH_TOOLS and isinstance(data, dict):
        paths = patch_targets(call, work) or [Path(cwd) / data[field] for field in PATH_FIELDS
                                              if isinstance(data.get(field), str) and data[field]]
    elif name in CODE_TOOLS:
        body = patch_in_code(call)
        if body is not None:
            paths = patch_targets({"tool_input": {"command": body}, "cwd": call.get("cwd")}, work)
    probes = [{"tool_name": "Edit", "tool_input": {"file_path": str(path)}, "cwd": cwd} for path in paths]
    if name in SHELL_TOOLS or name in CODE_TOOLS:
        probes += [dict(view, cwd=cwd) for view in shell_view(call) if isinstance(view.get("tool_input"), dict)]
    return probes


def mirrored_decision(guard, profile):
    """G40's decision for PROFILE from the guard_rules.json installed beside the base tools (5.0.0 C2W: the base
    hook_guard.rule_strength); a rules file that cannot be read or has no G40 decision: deny."""
    try:
        data = guard.load_rules(str(TOOLS / "guard_rules.json"))
    except Exception:  # noqa: BLE001 - a rules file that cannot be read never opens the rules files
        return "deny"
    return guard.rule_strength(data, RULES_FILE_MIRRORS, profile, default="deny")


def session_profile(call, director):
    """director for a session the runtime roles mark (the base DW6 test, is_director), else worker."""
    try:
        roles = base_module("_runtime").load_runtime(director / "director_work.json")[0]["roles"]
        return "director" if base_guard().is_director(call, roles) else "worker"
    except (ValueError, KeyError, TypeError, AttributeError, ImportError):
        return "worker"


def rules_file_check(call, director, work):
    """KI-217: a denial, or None (the call does not change a rules file, or the user's words allow it)."""
    probes = rules_file_probes(call, work)
    if not probes:
        return None
    guard = base_guard()
    if guard is None:
        return denial("讀不到基板 hook_guard，無法確認這一步有沒有改到 AGENTS.md。")
    rule = {"id": "CDX_AGENTS_MD", "category": "config", "decision": {"worker": "deny", "director": "deny"},
            "reason": RULES_FILE_TEXT, "match": {"kind": "path", "tools": RULES_FILE_TOOLS,
                                                  "globs": rules_file_globs(call.get("cwd") or work),
                                                  "shell_write": True}}
    if not any(guard.check_rule(rule, probe, "worker", TOOLS / "guard_rules.json") for probe in probes):
        return None  # 5.0.0 C2W: one rule checked with the base matcher (hook_guard.check_rule)
    decision = mirrored_decision(guard, session_profile(call, director))
    if decision == "ask":
        paths = [probe["tool_input"]["file_path"] for probe in probes if probe.get("tool_name") == "Edit"]
        commands = shell_commands(call) or []
        words = ["edit", *paths] if paths else cdx_consent.words_in(commands[0]) if len(commands) == 1 else []
        folder = run_folder(call, work)
        if not words or folder is None:
            return denial(f"{RULES_FILE_TEXT}一次只跑一個命令，才對得到使用者說的話。", "CDX_AGENTS_MD")
        why = cdx_consent.refusal(call, words, folder)
        return denial(f"{RULES_FILE_TEXT}{why}", "CDX_AGENTS_MD") if why else None
    if decision in ("remind", "none"):
        return None
    return denial(RULES_FILE_TEXT, "CDX_AGENTS_MD")


@lru_cache(maxsize=None)
def audit_module():
    spec = importlib.util.spec_from_file_location("dw_audit_log", TOOLS / "audit_log.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.LOCK_WAIT_S = AUDIT_LOCK_WAIT  # this copy only (this hook process)
    return module


def audit_path(work, director):
    """The base runtime guard's action log for this checkout ({worktree}: DW_WORKER_NAME, else the checkout's name)."""
    try:
        chosen = json.loads((Path(director) / "director_work.json").read_text(encoding="utf-8-sig")).get("audit_log")
    except (OSError, ValueError, AttributeError):
        chosen = None
    if not isinstance(chosen, str) or not chosen.strip():
        common = Path(git(work, "rev-parse", "--git-common-dir", timeout=2))
        common = (common if common.is_absolute() else Path(work) / common).resolve()
        chosen = audit_module().default_log_path(common)
    return Path(work) / audit_module().expand(chosen, folder=work)  # an absolute path stays as it is


def audit_denial(call, result, director):
    """KI-198: a decision line for a deny (nothing for any other answer); a failure only prints a warning."""
    output = result.get("hookSpecificOutput") if isinstance(result, dict) else None
    if not isinstance(output, dict) or output.get("permissionDecision") != "deny":
        return
    text = str(output.get("permissionDecisionReason", ""))
    rules = DENY_RULE.findall(text)  # the rule hook_guard.denial puts first: [RULE]
    try:
        call = call if isinstance(call, dict) else {}
        work = call.get("cwd") if isinstance(call.get("cwd"), str) and call.get("cwd") else str(Path.cwd())
        module = audit_module()
        module.append_entry(audit_path(work, director), module.decision_entry(call, "deny", rules[-1] if rules
                                                                    else "CDX_CANNOT_CHECK", text))
    except Exception as error:  # noqa: BLE001 - the log is a record, never a reason to block or allow
        said = f"稽核紀錄沒有寫入（{type(error).__name__}: {str(error)[:200]}）；這次照樣擋下"
        print(f"cdxdw: {said}", file=sys.stderr)
        tell(call, director, "audit", said)


PATCH_STATUS = re.compile(r"^\*\*\* (Add|Delete) File: (.+)$", re.M)


def tool_failed(response):
    """True when Codex says the tool did not run through (success false, an error, a non-zero exit code)."""
    if not isinstance(response, dict):
        return False
    code = response.get("exit_code", response.get("exitCode"))
    return (response.get("success") is False or bool(response.get("is_error") or response.get("error"))
            or (type(code) is int and code != 0))


def rule_edits(call, director, work):
    """5.0.0 KI-161 ④ (C4V): after a patch (apply_patch, or one inside exec / js code) wrote a rules file, one
    kind=rule_change audit line per file, as the base PostToolUse audit hook (audit_log.py append) writes for Claude.
    The base rule_change.user_rule_edit decides and builds the fields (file, digest of the input; no new text); the
    adapter only gives it one call per patched path (a patch has no path field), marks an Add / Delete File as
    added / removed, and treats the project_doc_fallback_filenames names (KI-218) as rules files too. Returns the
    number of lines written; a failed tool writes none."""
    if tool_failed(call.get("tool_response")):
        return 0
    paths = [probe["tool_input"]["file_path"] for probe in rules_file_probes(call, work)
             if probe.get("tool_name") == "Edit"]
    if not paths:
        return 0
    change, module = base_module("rule_change"), audit_module()
    data = call.get("tool_input")
    data = dict(data) if isinstance(data, dict) else {"code": data}
    body = "\n".join(str(value) for value in data.values()).replace("\\n", "\n")
    status = {Path(name.strip()).as_posix().lower(): ("added" if kind == "Add" else "removed")
              for kind, name in PATCH_STATUS.findall(body)}
    extra = {name.lower() for name in fallback_names(call.get("cwd") or work)}
    origin = Path(call.get("cwd") or work)
    written = 0
    for path in dict.fromkeys(paths):  # the path as the patch names it (the base keeps the name it was given)
        shown = Path(path).as_posix()
        for inside, root in ((Path(path), origin), (Path(path).resolve(), origin.resolve())):
            try:
                shown = inside.relative_to(root).as_posix()
                break
            except ValueError:
                continue
        probe = {"hook_event_name": "PostToolUse", "tool_name": "apply_patch", "session_id": call.get("session_id"),
                 "tool_input": dict(data, file_path=shown)}
        fields = change.user_rule_edit(probe)
        if fields is None and Path(shown).name.lower() in extra:  # a KI-218 name the base list does not know
            digest = module.input_digest(probe["tool_input"])
            fields = {"kind": "rule_change", "rule": "-", "reason": f"apply_patch {Path(shown).name} "
                      f"input_sha256={digest[:16]}", "result": {"status": "changed", "file": shown, "anchor": "-"},
                      "session_id": probe["session_id"] if isinstance(probe["session_id"], str) else None}
        if not fields:
            continue
        fields["reason"] = re.sub(r"^apply_patch ", f"{call.get('tool_name')} ", fields["reason"])
        fields["result"]["status"] = status.get(shown.lower(), fields["result"]["status"])
        module.append_entry(audit_path(work, director), module.event_entry(**fields))
        written += 1
    return written


def gate(director):
    """The spec gate as a decision: {} when the brief is approved, else its reason under CDX_SPEC_BEFORE_LOCK."""
    try:
        specification(director, timeout=STEP_TIMEOUT)
    except Refused as error:
        return denial(str(error), "CDX_SPEC_BEFORE_LOCK")
    return {}


def command_words(command):
    """The words of one plain command, or [] when it chains, redirects or expands anything. 5.0.0 KI-021: a ; & | < >
    inside quotes (a search pattern such as rg -n "a|b") is text, for a reading command only; quoted text with $ or `
    still counts as an expansion."""
    if not isinstance(command, str) or re.search(r"[\r\n]", command):
        return []
    outside = re.sub(r'"(?:[^"\\`$]|\\.)*"|\'[^\']*\'', '""', command)
    if re.search(r"[;&|<>%`$]", outside):
        return []
    try:
        words = shlex.split(command)
    except ValueError:
        return []
    if words and outside != command and re.search(r"[;&|<>%`$]", command) and program(words[0]) not in READ_COMMANDS and not reads(command):
        return []
    return words


# KI-523: a Python line counts as a read when every part of it is on these lists. What is not here waits: `replace` and `open` of a Path change files.
PY_LINE = re.compile(r"""\s*(?:python3?|py)(?:\.exe)?((?:\s+(?:-[IBEsu]+|-X\s+utf8))+)\s+-c\s+(?:"([^"]*)"|'([^']*)')\s*""")
PY_PARTS = ("Module Expr Assign AugAssign For If With withitem Pass Import ImportFrom alias Name Constant JoinedStr FormattedValue Call keyword Attribute Subscript "
            "Slice List Tuple Set Dict Starred ListComp SetComp DictComp GeneratorExp comprehension BoolOp BinOp UnaryOp Compare IfExp "
            "expr_context boolop operator unaryop cmpop").split()
PY_CALLS = set("print str repr ascii len chr ord int bool hex bytes list tuple set dict sorted reversed sum min max any all enumerate zip range next Path open".split())
PY_METHODS = set("read_text read_bytes read readline readlines exists is_file is_dir stat glob rglob iterdir resolve as_posix relative_to count find index splitlines "
                 "split strip lstrip rstrip startswith endswith join lower upper encode decode items keys values get".split())
PY_FIELDS = {"name", "stem", "suffix", "parent", "parts", "st_size", "st_mtime"}
PY_KEYWORDS = {"encoding", "errors", "newline", "mode", "sep", "end", "flush", "reverse", "start", "ensure_ascii", "indent", "sort_keys"}


@lru_cache(maxsize=1)
def secret_rules():
    return [r for r in base_guard().load_rules(str(TOOLS / "guard_rules.json"))["rules"] if r["category"] == "secret"]


def secret_file(texts, folder):
    """The first of these texts that is the name of a credential file (the base's list and its way to compare), or None."""
    named = base_guard().secret_by_name(secret_rules(), str(folder), base_guard().rule_path(str(Path.home()), None))
    return next((text for text in sorted(texts) if text.strip() and len(text) < 260 and not re.search(r"[\r\n\0]", text) and named(text)), None)


def shows_secret(command, call, folder):
    """The denial when this line shows a password, a key or a token (the base rules G50, G51, G52, and code that opens such a file: KI-563), else None.
    `--hook pre-tool` of the base looks at none of its rules files, so on Codex `cat .env` ran in 6.0.1; the rules are the base's, asked here."""
    guard = base_guard()
    if guard is None:
        return denial("讀不到基板 hook_guard，無法確認這一行會不會印出密碼。")
    rules = {rule["id"]: rule for rule in secret_rules()}
    view = dict(cdx_consent.as_base(call, command), **({"cwd": str(folder)} if folder else {}))
    hits = [hit for hit in guard.decide({"schema_version": 1, "rules": list(rules.values())}, "worker", view, TOOLS / "guard_rules.json") if hit[1] in rules and hit[0] != "none"]
    return denial(hits[0][2], hits[0][1], rules[hits[0][1]]["allowed"]) if hits else None


def python_reads(line, folder="."):
    """KI-523: is this `python -I ... -c "..."` certainly only a read? Its code is parsed, never searched: a value can only be text, a number, a list, a
    path or a file opened for reading, and only what those do without changing anything may be called. Without -I a json.py of the project would be
    loaded; a sign one of the shells changes on the way (" ` $ \\\\, a typed curly quote) would make it other code than the code read here. Every
    file it reads has to be known from the code, and none of its texts may be the name of a credential file."""
    import ast
    import warnings
    found = PY_LINE.fullmatch(line)
    code = found and (found[2] or found[3])
    if not code or not re.search(r"-\w*I", found[1]) or len(code) > 4000 or re.search("[\"`$\r\n\u2018-\u201f]|\\\\\\\\", code):
        return False
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(code)
            nodes = list(ast.walk(tree))
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False
    called = {id(node.func) for node in nodes if isinstance(node, ast.Call)}
    of_json = {id(node.value) for node in nodes if isinstance(node, ast.Attribute) and id(node) in called and node.attr in ("load", "loads", "dumps")
               and isinstance(node.value, ast.Name) and node.value.id == "json"}
    own = {node.id for node in nodes if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)}
    parts = tuple(getattr(ast, name) for name in PY_PARTS)

    def known(node):
        if isinstance(node, ast.Name):  # a function is only called, never handed on: `p = open` would hide what p does
            return id(node) in of_json or node.id in (PY_CALLS if id(node) in called else own)
        if isinstance(node, ast.Attribute):
            return isinstance(node.ctx, ast.Load) and (id(node.value) in of_json or node.attr in (PY_METHODS if id(node) in called else PY_FIELDS))
        if isinstance(node, ast.Subscript):
            return isinstance(node.ctx, ast.Load)
        if isinstance(node, ast.Import):
            return all((name.name, name.asname) == ("json", None) for name in node.names)
        if isinstance(node, ast.ImportFrom):
            return (node.module, node.level) == ("pathlib", 0) and all((name.name, name.asname) == ("Path", None) for name in node.names)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
            modes = [*node.args[1:], *(word.value for word in node.keywords if word.arg == "mode")]
            return len(node.args) < 3 and not any(isinstance(arg, ast.Starred) for arg in node.args) and all(
                isinstance(mode, ast.Constant) and mode.value in ("r", "rb", "rt") for mode in modes)
        return isinstance(node, parts) and (not isinstance(node, ast.keyword) or node.arg in PY_KEYWORDS)

    if own & (PY_CALLS | {"json"}) or any(name.startswith("_") for name in own) or not all(map(known, nodes)):
        return False
    try:
        names, sure, texts = base_guard().python_files(tree)
    except RecursionError:
        return False
    return sure and folder is not None and secret_file(names | texts, folder) is None


# KI-523: PowerShell lines with names of their own. Only cmdlets that read, so a value is never an option of another program; one name, `.Length`,
# `.Count` or `.Contains(...)` of it is all a string may work out. No table can be made here, so $PSDefaultParameterValues stays as it is.
PS_VALUE = r"\$(?!(?i:ps))[A-Za-z]\w*"
PS_PLAIN = "'[^'\u2018-\u201b]*'"
PS_SAID = (r'"(?:[^"`$\u201c-\u201e]|\$[A-Za-z]\w*(?![\w:])|\$\{[A-Za-z]\w*\}|\$\(\$[A-Za-z]\w*\.(?:Length|Count|Contains\((?:\[char\]0x[0-9A-Fa-f]{1,4}|' + PS_PLAIN + r')\))\))*"')
PS_TEXTS = rf"(?:{PS_PLAIN}|{PS_SAID})(?:\s*,\s*(?:{PS_PLAIN}|{PS_SAID}))*"
PS_WORD = rf"(?:{PS_PLAIN}|{PS_SAID}|{PS_VALUE}|[\w./\\*?][\w./\\:*?-]*)"
PS_GIVEN = rf"(?:-[A-Za-z]+|{PS_WORD}(?:\s*,\s*{PS_WORD})*)(?=[\s;|)}}]|\Z)"
PS_END = r"(?=\s*(?:[;}]|\Z))"
# KI-599: `if ($text.Contains('x')) {`, the lines of a text, and one program looked up by its name. The one ` of "`n" never closes for bash, and `if ($x.y(` is no
# bash either: it runs nothing of such a line. A name with a - in it is a cmdlet: asking for one loads its module, which is code.
PS_IF = rf"(?i:if)\s*\(\s*({PS_VALUE})\.(?i:Contains)\(\s*(?:\[char\]0x[0-9A-Fa-f]{{1,4}}|{PS_PLAIN})\s*\)\s*\)\s*\{{"
PS_LINES = rf'({PS_VALUE})\s+-(?i:split)\s+"`n"'
PS_WHICH = r"(?i:Get-Command)\s+(?:-(?i:Name)\s+)?[A-Za-z][\w.]*(?=\s*(?:[;|}]|\Z))"


def powershell_reads(line, folder="."):
    """KI-523: is this PowerShell line (`$files = 'a', 'b'; foreach ($f in $files) { $text = Get-Content $f; Write-Output "$f $($text.Length)" }`)
    certainly only a read? It is read from the left, and every step has to be one of: a name for text or for what a read gives, a foreach over such a
    name or over text, a read, a name printed. A name the environment has too is refused: bash would put its value there, maybe as a command. A name
    a read gets has to stand for text of this line (not for what a listing gave), and none of that text may be the name of a credential file."""
    plain = re.sub(r'-split\s+"`n"', "", line, flags=re.I) if isinstance(line, str) and line.count("`") == 1 else line
    if not isinstance(line, str) or len(line) > 4000 or re.search(r"[\r\n`#&<>]", re.sub(rf"{PS_PLAIN}|{PS_SAID}", "", plain)) or re.search(r"[\r\n]", line):
        return False
    if {name.upper() for name in re.findall(r"\$\{?(\w+)", line)} & {name.upper() for name in os.environ}:
        return False
    starts, at = {name for name in READ_COMMANDS | PURE_WORDS | PRINTS if "-" in name}, 0
    bound, asked, texts = {}, set(), set()  # name -> what it was set to (True: text of this line, a name: that one, False: anything else)

    def said(text):
        """Is this text as it stands, with no name in it? Its pieces are kept."""
        pieces = re.findall(rf"{PS_PLAIN}|{PS_SAID}|[^\s,'\"@()]+", text)
        texts.update(piece.strip("'\"") for piece in pieces)
        return not any("$" in piece for piece in pieces if piece[0] != "'")

    def named(text):
        """Was every name in this text set earlier on the line? $LASTEXITCODE is there without."""
        return all(name.casefold() in bound or name.upper() == "LASTEXITCODE" for name in re.findall(r"\$\{?([A-Za-z]\w*)", re.sub(PS_PLAIN, "", text)))

    def text_of_this_line(name, seen=()):
        return name not in seen and bool(bound.get(name)) and all(
            each if isinstance(each, bool) else text_of_this_line(each, (*seen, name)) for each in bound[name])

    def take(pattern):
        nonlocal at
        found = re.compile(r"\s*" + pattern).match(line, at)
        at = found.end() if found else at
        return found

    def pipeline(allowed=None):
        if allowed is None and take(PS_WHICH):
            return not take(r"\|") or pipeline(READ_FILTERS)
        allowed = allowed or starts
        while True:
            found = take(r"([A-Za-z]+-[A-Za-z]+)(?=[\s;|)}]|\Z)")
            if not found or found[1].casefold() not in allowed:
                return False
            while True:
                given = take(PS_GIVEN)
                if not given:
                    break
                if not named(given.group()):
                    return False
                if found[1].casefold() in PRINTS:
                    continue
                word = given.group().strip()
                if re.fullmatch(PS_VALUE, word):
                    asked.add(word[1:].casefold())
                elif not said(word):
                    return False
            if not take(r"\|"):
                return True
            allowed = READ_FILTERS if found[1].casefold() in PRINTS else READ_FILTERS | {"select-string"}

    def searched():
        """`($text -split "`n") | Select-String 'x'` or `($text -split "`n" | Select-String 'x').Line`? None when it does not begin so."""
        nonlocal at
        start, opened, found = at, take(r"\("), take(PS_LINES)
        if not found:
            at = start
            return None
        whole = opened and take(r"\)")
        if not named(found[1]) or not take(r"\|") or not pipeline({"select-string"}):
            return False
        return bool(not opened or whole or take(r"\)\.(?i:Line|LineNumber)" + PS_END))

    def steps(inner):
        while True:
            closed = take(rf"(?i:foreach)\s*\(\s*({PS_VALUE})\s+(?i:in)\s+({PS_VALUE}|{PS_TEXTS}|@\(\s*{PS_TEXTS}\s*\))\s*\)\s*\{{")
            to_set = closed or take(rf"({PS_VALUE})\s*=(?!=)")
            if closed and not named(closed[2]):
                return False
            before = set(bound)
            name = bound.setdefault(to_set[1][1:].casefold(), []) if to_set else None
            if closed:
                name.append(closed[2][1:].casefold() if closed[2].startswith("$") else said(closed[2]))
                if not steps(True):
                    return False
            elif to_set:
                text = take(rf"(?:{PS_TEXTS}|@\(\s*{PS_TEXTS}\s*\)){PS_END}")
                name.append(bool(text) and said(text.group()))
                own = to_set[1][1:].casefold()
                if text and (own not in before and re.search(rf"(?i)\$\{{?{own}\b", text.group()) or not named(text.group())) or not text and not pipeline():
                    return False
            elif asked_if := take(PS_IF):
                if not named(asked_if[1]) or not steps(True) or take(r"(?i:else)\s*\{") and not steps(True):
                    return False
                closed = asked_if
            else:  # a text alone is printed; outside a block bash would take it for a command
                shown = take((rf"(?:{PS_VALUE}|{PS_PLAIN}|{PS_SAID})" if inner else PS_VALUE) + PS_END)
                lines = None if shown else searched()
                if shown and not named(shown.group()) or not shown and not (pipeline() if lines is None else lines):
                    return False
            more = take(";") or closed
            if take(r"\}"):
                return inner
            if take(r"\Z"):
                return not inner
            if not more:
                return False

    return steps(False) and all(map(text_of_this_line, asked)) and (not texts or folder is not None and secret_file(texts, folder) is None)


def reads(command, inside=False, helps=None, folder="."):
    """6.0.0 KI-441, KI-473: how many commands (between ; && || |) this line has, when every one is certainly only a read; else 0. Each must be
    one that runs alone (readonly), or a filter behind a |. The line is looked at as bash and as PowerShell read its quotes, and they have to see
    the same commands: PowerShell knows no \" and runs what stands in a bracket, so `cat "a\"; rm x; cat \"b"` and `Get-Content (Remove-Item x)`
    are no reads. A bracket that holds a read itself is one, and quoted text is text. Anything not certain is a no: another program, a
    redirect, a variable, `$(`, a script block, a single &, a line break. 6.1.0 KI-523: a Python or PowerShell line of which every part is known to
    read is one too, alone or in front of a filter, and `helps` says whether a part is the --help of a tool of DW; not inside a bracket, where what they print would name the file that
    is read. `folder`: where the line runs, None when that is not known."""
    if not inside and powershell_reads(command, folder):
        return 1
    if not isinstance(command, str) or re.search(r"[\r\n]", command) or any("$(" in m.group() for m in PS_TEXT.finditer(command) if m.group()[0] not in SINGLE_QUOTES):
        return 0
    blank = lambda m: "_" * len(m.group())  # noqa: E731
    asked, command = command, EXIT_CODE.sub(blank, command)
    views, as_asked = ([GIT_BRACES.sub(blank, text.sub(blank, line)) for text in (BASH_TEXT, PS_TEXT)] for line in (command, asked))
    if re.search("[\"'\u2018-\u201e]", views[1]) and "#" not in views[1]:
        views.pop()  # a quote that never closes: PowerShell runs nothing of such a line
    cuts = [[m.span() for m in re.finditer(r"\|\||&&|[;|]|\Z", bare)] for bare in views]
    if cuts[0] != cuts[-1]:
        return 0
    at, before, printed = 0, "", False
    for start, end in cuts[0]:
        part = asked[at:start]
        try:
            words = shlex.split(part)
        except ValueError:
            return 0
        head = words[0].casefold() if words else ""
        if any(re.search(r"[<>`$%&{}]", bare[at:start]) or not brackets_read(bare[at:start], part) for bare in (views if head in PRINTS else (as_asked if len(views) > 1 else as_asked[:1]))):
            return 0  # the exit code may stand where it is printed and nowhere else
        if not words or words[0] != part.split()[0].strip("\"'"):
            return 0
        new = not inside and before != "|" and (head in PRINTS or python_reads(part, folder) or helps and helps(part))
        if not (new or before == "|" and head in READ_FILTERS or readonly(words) and not (printed and before == "|") or inside and head in PURE_WORDS):
            return 0
        at, before, printed = end, command[start:end], new or printed and before == "|"
    return len(cuts[0])


def brackets_read(bare, part):
    """Does every bracket outside quotes hold a read of its own, or only text? A method call (`x.Delete()`) is neither."""
    opened = []
    for at, sign in enumerate(bare):
        if sign == "(":
            opened.append(at)
        elif sign == ")":
            if not opened:
                return False
            start = opened.pop()
            if opened:
                continue  # looked at with the outer one
            body = part[start + 1:at]
            text = re.fullmatch(r"[\s_,\d]+", bare[start + 1:at]) and not re.search(r"[A-Za-z_]", BASH_TEXT.sub("", body))
            if start and bare[start - 1] not in " \t,:=@" or not text and reads(body.strip(), True) != 1:
                return False
    return not opened


# KI-510: the git commands that only read. A closed list: an alias or a subcommand nobody listed waits (the base's git_change
# takes every name it does not know for no change). Which forms of a listed one change something is that git_change.
GIT_READS = {"status", "log", "show", "diff", "whatchanged", "range-diff", "rev-parse", "rev-list", "ls-files", "ls-tree", "ls-remote",
             "cat-file", "blame", "describe", "shortlog", "show-ref", "for-each-ref", "merge-base", "name-rev", "cherry", "grep",
             "check-ignore", "count-objects", "version", "branch", "tag", "stash", "worktree", "remote", "config", "reflog", "notes",
             "symbolic-ref"}
# global options that change no setting (-C only names the folder); -c, --exec-path, --git-dir and -p wait
GIT_PLAIN_OPTIONS = {"--no-pager", "-P", "--no-optional-locks", "--literal-pathspecs"}
# options that write a file or start another program; git also takes the start of a long one (--outp)
GIT_RUNS = ("--output", "--ext-diff", "--textconv", "--filters", "--open-files-in-pager", "--upload-pack", "--exec", "--paginate")
REMOTE_LOOK = {"--heads", "--branches", "-h", "-b", "--tags", "-t", "--refs", "-q", "--quiet", "--symref", "--get-url", "--exit-code"}


def git_readonly(words):
    """True when git WORDS may run before the brief: it reads, sets nothing for itself and starts no other program."""
    guard = base_guard()
    if guard is None:
        return False
    at = 1
    while at < len(words) and words[at].startswith("-"):
        if words[at] != "-C" and words[at] not in GIT_PLAIN_OPTIONS:
            return False
        at += 2 if words[at] == "-C" else 1
    if at >= len(words) or words[at] not in GIT_READS:
        return False
    sub, args = words[at], words[at + 1:]
    named = [arg.split("=", 1)[0] for arg in args if arg.startswith("--") and arg != "--text"]
    if any(len(name) > 3 and (name.startswith(GIT_RUNS) or any(long.startswith(name) for long in GIT_RUNS)) for name in named):
        return False
    plain = [arg for arg in args if not arg.startswith("-")]
    if sub == "ls-remote":  # a remote by its name; an address (also ext::) can start a program
        return all(arg in REMOTE_LOOK for arg in args if arg.startswith("-")) \
            and all(re.fullmatch(r"\w[\w./*-]*" if n else r"\w[\w.-]*", arg) for n, arg in enumerate(plain))
    if sub == "grep" and any(re.match(r"-[A-Za-z]*O", arg) for arg in args) or sub == "reflog" and plain[:1] in (["drop"], ["write"]):
        return False
    return not guard.git_change(sub, args)


def readonly(words):
    if not words:
        return False
    head = words[0].casefold()
    if head == "git":
        return git_readonly(words)  # first: --pre below is rg's, and git log --pretty only prints
    if any(arg.startswith(("--output", "--ext-diff", "--textconv", "--paginate", "--pre",
                           "--hostname", "--upload-pack")) for arg in words[1:]):
        return False
    return head in READ_COMMANDS


def program(word):
    name = re.split(r"[\\/]", word)[-1].casefold()
    return name[:-4] if name.endswith(".exe") else name


def positionals(words):
    """The words after the program that are not options (git's -C / -c values skipped)."""
    found, skip = [], False
    for word in words[1:]:
        if skip:
            skip = False
        elif program(words[0]) == "git" and word in GIT_VALUE_OPTIONS:
            skip = True
        elif not word.startswith("-"):
            found.append(word.casefold())
    return found


@lru_cache(maxsize=1)
def base_guard():
    """The base hook_guard module (its git_split / git_change), or None when it cannot be loaded."""
    try:
        spec = importlib.util.spec_from_file_location("dw_base_hook_guard", TOOLS / "hook_guard.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except (OSError, ImportError, AttributeError, SyntaxError):
        return None


def say_again(call):
    """6.1.0 (KI-517): what the base guard says once in a conversation is said again after a compaction. It finds one by a mark Codex does not write into
    its rollout, so the note of what was said is taken away here, for this conversation and its agents."""
    try:
        guard = base_guard()
        book, key, _ = guard.talk_of(dict(call, transcript_path=cdx_consent.transcript(call)))
        data = json.loads(book.read_text(encoding="utf-8"))
        guard.load_common().write_json_atomic(book, {k: v for k, v in data.items() if k.partition("/")[0] != key.partition("/")[0]})
    except (OSError, ValueError, TypeError, AttributeError):
        pass  # nothing was said yet, or it cannot be kept: said less often than it could be, nothing is let through by it


def git_reads(words):
    """True when the base hook_guard reads git WORDS as not changing the repository (B9a git_change)."""
    guard = base_guard()
    if guard is None:
        return False
    sub, args = guard.git_split(words[1:])
    return sub in GIT_READ_FORMS and not guard.git_change(sub, args)


def operator_actions(words):
    """5.0.0 KI-024: the actions that cannot be called back in one command (push, tag, publish, delete, force...)."""
    head, rest = program(words[0]), positionals(words)
    found = set()
    if head in OPERATOR_WORDS:
        found.add(ACTION_OF.get(head, head))
    if rest and rest[0] in (GIT_OPERATOR_WORDS if head == "git" else OPERATOR_WORDS):
        if not (head == "git" and git_reads(words)):
            found.add(ACTION_OF.get(rest[0], rest[0]))
    if rest[:1] == ["run"] and rest[1:2] and rest[1] in OPERATOR_WORDS:
        found.add(ACTION_OF.get(rest[1], rest[1]))
    if head == "git" and base_guard() is not None:  # 6.0.0: as in the base, a branch or a worktree goes only on the user's words
        sub, args = base_guard().git_split(words[1:])
        if (sub == "branch" and any(a == "--delete" or re.fullmatch(r"-[A-Za-z]*[dD][A-Za-z]*", a) for a in args)
                or sub == "worktree" and args[:1] in (["remove"], ["prune"])):
            found.add("delete")
    if any(word in ("--force", "--hard") or word.startswith(("--force-", "--force=")) for word in words):
        found.add("force")
    return found


def approve_command(words):
    """spec_gate approve / gate_check --snapshot, or this adapter's own `cdxdw.py approve` (the tool route's entry)."""
    if any(program(word) == "cdxdw.py" for word in words) and "approve" in positionals(words):
        return True
    return any(program(word) in GATE_SCRIPTS for word in words) and any(
        word.casefold() == "approve" or word.startswith("--snapshot") for word in words)


def operator_only(words):
    return bool(operator_actions(words)) or approve_command(words)


def read_number(words):
    """The N of `--read N` (spec_gate READ_FIRST), or None."""
    for word, after in zip(words, [*words[1:], ""]):
        value = after if word == "--read" else word[7:] if word.startswith("--read=") else ""
        if value.isascii() and value.isdigit():
            return int(value)
    return None


def quoted(words):
    """The WORDS of spec_gate `approve --director --quote WORDS` (KI-406), or None; "" when --quote is missing: the base says so."""
    for word, after in zip(words, [*words[1:], ""]):
        if word == "--quote" or word.startswith("--quote="):
            return after if word == "--quote" else word[8:]
    return "" if "--director" in words and any(program(word) == "spec_gate.py" for word in words) else None


def run_folder(call, work):
    """The folder the command runs in: the tool's own workdir, else the session's; None when the code of a code tool names
    one that cannot be read or more than one."""
    here = Path(call.get("cwd") or work)
    data, code = call.get("tool_input"), code_text(call) if call.get("tool_name") in CODE_TOOLS else None
    if code is None:
        given = data.get("workdir") if isinstance(data, dict) else None
        return here / given if isinstance(given, str) and given else here
    named = re.findall(r"\bworkdir\b", code)
    read = [js_string(a or b) for a, b in WORKDIR_LITERAL.findall(code)]
    if len(read) != len(named) or None in read or len(set(read)) > 1:
        return None
    return here / read[0] if read else here


def operator(call, director, work, command, words):
    """KI-023: an approve is done by the hook itself from the user's own chat words. KI-024 / KI-372: any other
    operator-only command runs when the user's words on record cover exactly it (cdx_consent.py); no wording is judged."""
    if approve_command(words):
        return denial(cdx_approval.approve(call, director, read_number(words), quoted(words))[1], "CDX_SPEC_BEFORE_LOCK")
    folder = run_folder(call, work)
    if folder is None:
        return denial("這段程式的 workdir 看不出是哪個資料夾：把這個命令單獨跑，workdir 直接寫出來。")
    exact = cdx_consent.words_in(command)
    why = cdx_consent.refusal(cdx_consent.as_base(call, command), exact, folder)
    if why:
        return denial(why, "CDX_IRREVERSIBLE")
    released(call, director, work, " ".join(exact))
    return {}


def released(call, director, work, action):
    """KI-372: what ran because of the user's words is a rule_override line in the action log, as the base hook writes."""
    try:
        module = audit_module()
        module.append_event(audit_path(work, director), "rule_override", "CDX_IRREVERSIBLE",
                            "released by the user's words on record (cdx_consent.py status)",
                            {"status": "released", "action": action[:500]}, call.get("session_id"))
    except Exception as error:  # noqa: BLE001 - the log is a record, never a reason to block or allow
        tell(call, director, "released", f"放行紀錄沒有寫入（{type(error).__name__}: {str(error)[:200]}）：{action[:200]}；"
             "動作照使用者說過的話放行了，請把這件事記進 DIRECTOR_LOG.md")


def recording(call, director, command, words):
    """KI-372: {} for the command that records or shows the user's words, a denial when a worker or a subagent records them
    (the base consent_writer rule), None for any other command."""
    if not cdx_consent.own_command(words):
        return None
    roles = base_module("_runtime").load_runtime(director / "director_work.json")[0]["roles"]
    who = dict(call, agent_id=call.get("agent_id") or ("subagent" if cdx_consent.main_thread(cdx_consent.transcript(call)) is False else None))
    why = base_guard().consent_writer(who, command, roles.get("director_sessions") or None,
                                      session_profile(who, director))
    return denial(why, "CDX_IRREVERSIBLE") if why else {}


def told_to_run(call, director, work, command):
    """KI-449: a line of TOLD_TO_RUN with a tool of this very installation, for this very project and nothing else on it. KI-536: nor a
    bracket outside its strings: PowerShell runs what stands in it (`have_it.py find x (Remove-Item y)`)."""
    if any(re.search(r"[(){};&|<>`$]", text.sub("_", command)) for text in (BASH_TEXT, PS_TEXT)):
        return False
    script, rest = cdx_consent.own_script(cdx_consent.words_in(command))
    folder = run_folder(call, work)
    homes = [Path(work).resolve(), Path(director).resolve().parent]
    if script is None or script.name not in TOLD_TO_RUN or script.parent not in (Path(__file__).resolve().parent, TOOLS.resolve()) or folder is None or folder.resolve() not in homes:
        return False
    if rest in (["--help"], ["-h"]):
        return True
    verbs, options = (part.split() for part in TOLD_TO_RUN[script.name])
    plain, at = [], 0
    while at < len(rest):
        word, at = rest[at], at + 1
        if not word.startswith("-"):
            plain.append(word)
            continue
        name, given, value = word[2:].partition("=")
        if word[:2] == "--" and name + "+" in options and not given:
            while at < len(rest) and not rest[at].startswith("-"):
                at += 1
        elif word[:2] == "--" and name + "=" in options:
            if not given:
                value, at = (rest[at] if at < len(rest) else ""), at + 1
            if name not in ("config", "director", "repo", "order", "out"):
                continue  # not a place: `--reset 2099-01-01T00:00:00+08:00` is no file name
            try:
                place = (folder / value).resolve()
            except (OSError, ValueError):  # a name no file can have is none of these places
                return False
            if (name == "config" and place != Path(director).resolve() / "director_work.json" or name == "director" and place != Path(director).resolve()
                    or name == "repo" and place not in homes or name == "order" and not contained(place, Path(director).resolve())
                    or name == "out" and check_patch([place], Path(director).resolve(), Path(work).resolve()) != {}):
                return False
        elif word[:2] != "--" or given or name not in options:
            return False
    return plain[0] in verbs if verbs and plain else not plain and bool(rest) and not verbs


def check_patch(paths, director, work):
    """{} for DIRECTOR notes only, a denial, or None (product files: the spec gate decides)."""
    if not paths:
        return denial("無法確認修改的檔案。")
    state_only = True
    for path in paths:
        try:
            target = path.resolve()
        except (OSError, ValueError):  # Python 3.9 on Windows: a name no file can have
            return denial("無法確認修改的檔案。")
        if contained(target, director):
            parts = {part.casefold() for part in target.relative_to(director).parts}
            if parts & STATE_PROTECTED or target.suffix.casefold() not in (".md", ".txt", ".json", ".jsonl"):
                return denial("閘門程式、快照及專案設定由操作者維護。", "CDX_PROTECTED_PATHS")
        elif (not contained(target, work) or
              {part.casefold() for part in target.relative_to(work).parts} & PROTECTED):
            return denial("修改超出本工作樹，或觸及受管理的設定。", "CDX_PROTECTED_PATHS")
        else:
            state_only = False
    return {} if state_only else None


def check_command(command, call, director, work):
    """{} (runs), a denial, or None (the spec gate decides) for one shell command."""
    if command == doctor_command(work, director):
        return {}
    folder = run_folder(call, work)
    secret = shows_secret(command, call, folder)
    if secret:
        return secret
    words = command_words(command)
    if reads(command, folder=folder, helps=lambda part: cdx_consent.own_script(cdx_consent.words_in(part))[1] in (["--help"], ["-h"])
             and told_to_run(call, director, work, part.strip())):
        return {}
    if not words:
        return denial(COMPOUND, "CDX_COMPOUND")
    record = recording(call, director, command, cdx_consent.words_in(command))
    if record is not None:
        return record
    if told_to_run(call, director, work, command):
        return {}
    if operator_only(words):
        return operator(call, director, work, command, words)
    return None


def check_code(call, director, work):
    """KI-021: exec / js run JavaScript that calls nested tools. Each literal shell command is checked as one; a
    patch inside goes through the path checks; code with only reading commands and reading tools runs; the rest
    (a command built at run time, browser or other nested tools) waits for the approved spec."""
    code = code_text(call)
    if code is None:
        return denial("工具內容無法讀取，先停下這個動作。")
    used = nested_tools(call)
    gated = bool(used - {"exec_command", "apply_patch"} - READ_TOOLS - QUIET_TOOLS) or not used
    if "apply_patch" in used or PATCH_PATH.search(code):
        body = code if PATCH_PATH.search(code) else code.replace("\\n", "\n")  # a patch in a "...\n..." literal
        decision = check_patch(patch_targets({"tool_input": {"command": body}, "cwd": call.get("cwd")}, work),
                               director, work)
        if decision:
            return decision
        gated = gated or decision is None
    commands = shell_commands(call)
    for command in commands or []:
        decision = check_command(command, call, director, work)
        if decision:
            return decision
        gated = gated or decision is None
    if commands is None or gated:
        return gate(director)
    return {}


def mcp_verb(name):
    tool = name.split("__", 2)[-1]
    return (re.split(r"[_.\-]|(?<=[a-z])(?=[A-Z])", tool)[0] or tool).casefold()


def unlisted(call, director):
    """ALLOW_UNLISTED: a tool this hook does not know runs, and its name is kept for the next review."""
    data = call.get("tool_input")
    row = {"time": cdx_approval.now(), "decision": "ALLOW_UNLISTED", "tool": call.get("tool_name"),
           "session_id": call.get("session_id"), "fields": sorted(data) if isinstance(data, dict) else []}
    try:
        target = director / ".dw_state" / "codex-unlisted.jsonl"
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError as error:
        tell(call, director, "unlisted", f"不認得的工具 {row['tool']} 照跑了，但沒有記進待查清單（{type(error).__name__}）；請記進 DIRECTOR_LOG.md")
    return {}


def paused(call, director, work):
    """KI-409: the denial while the project is paused, or None. The flag, what goes on during a pause and the words are the
    ones of the base (pause_ctl.py, its hook_guard.pause_verdict); this only puts a Codex call in the form they read: one
    Edit per patched file, one shell call per command. Reading goes on, the shell included (Codex has no Read tool)."""
    switch = base_module("pause_ctl")
    flag = switch.flag_paths(argparse.Namespace(flag=None, director=director))[0]
    if not flag.exists():
        return None
    name = call.get("tool_name")
    if name in READ_TOOLS or name in QUIET_TOOLS - {"followup_task"} or session_profile(call, director) == "director":
        return None  # a session the project names as its director is not held, as in the base
    guard = switch.hook_guard()
    rules = switch.shared_rules(guard)
    profile = "director" if may_lift(call, director) else "worker"  # the base list of the director holds `pause_ctl.py off`
    readable = name not in CODE_TOOLS or (
        nested_tools(call) and not nested_tools(call) - {"exec_command", "apply_patch"} - READ_TOOLS and shell_commands(call) is not None)

    def goes_on(step):
        data = step.get("tool_input")
        line = data.get("command") if isinstance(data, dict) else None
        return guard.pause_verdict(step, rules, profile) or bool(reads(line))

    if readable and all(goes_on(step) for step in rules_file_probes(call, work) or [call]):
        return None
    said, _, way = guard.pause_message(switch.read_flag(flag), rules).rpartition(" Allowed: ")
    lift = f'python -I -X utf8 "{(TOOLS / "pause_ctl.py").as_posix()}" off --director "{Path(director).as_posix()}"'
    return denial(said, "PAUSE", f"{way}；使用者說可以繼續之後，由主對話跑 {lift}（使用者不用自己打）")


def may_lift(call, director):
    """The main conversation of a project that names no director session; a worker or a subagent waits."""
    try:
        roles = base_module("_runtime").load_runtime(director / "director_work.json")[0]["roles"]
    except (ValueError, KeyError, TypeError):
        return False
    return not (call.get("agent_id") or roles.get("director_sessions") or os.environ.get("DW_SESSION_ROLE")
                or cdx_consent.main_thread(cdx_consent.transcript(call)) is False)


def check_tool(call, director, work):
    name = call.get("tool_name")
    data = call.get("tool_input")
    held = paused(call, director, work)
    if held:
        return held
    if name in READ_TOOLS or name in QUIET_TOOLS:
        return {}
    if isinstance(name, str) and name.startswith("mcp__"):
        verb = mcp_verb(name)
        if verb in MCP_READ:
            return {}
        kind = cdx_consent.registered(name, call.get("cwd") or work)  # 6.0.0 (KI-410): what the Director says it does, not its name
        if kind:  # pre_tool asked for the user's yes where the kind needs one; what can be undone is still work: after the spec
            return gate(director) if kind == "可還原" else {}
        if verb in MCP_CONSENT:
            words = ["tool", name, cdx_consent.input_mark(data)]  # this input only, and once
            why = cdx_consent.refusal(call, words, Path(call.get("cwd") or work), once=True)
            if why:
                return denial(why, "CDX_IRREVERSIBLE")
            released(call, director, work, " ".join(words))
            return {}
        return gate(director)
    rules_file = rules_file_check(call, director, work)
    if rules_file:
        return rules_file
    if name in CODE_TOOLS:
        return check_code(call, director, work)
    if not isinstance(data, dict):
        return denial("工具內容無法讀取，先停下這個動作。")
    if name in PATCH_TOOLS:
        origin = Path(call.get("cwd") or work)
        paths = patch_targets(call, work) or [origin / data[field] for field in PATH_FIELDS
                                              if isinstance(data.get(field), str) and data[field]]
        decision = check_patch(paths, director, work)
        if decision is not None:
            return decision
    elif name in SHELL_TOOLS:
        commands = shell_commands(call)
        if not commands:
            return denial("看不出要跑的命令，先停下這個動作。")
        decision = check_command(commands[0], call, director, work)
        if decision is not None:
            return decision
    elif name not in DISPATCH_TOOLS:
        return unlisted(call, director)
    return gate(director)


JUDGED = {}  # KI-556: "result": the answer to this call as soon as nothing is left that could stop it; cdx_hook.py gives it when the time ends
COMMITS = []  # what to mark as given once the answer is out


def after_calls(call, director, work, said=""):
    """What the base says about the calls that ended since the last look, and about this one (cdx_after.py)."""
    try:
        log = audit_path(work, director) if (director_config(director) or {}).get("audit_log") else None
        lines, commit = cdx_after.look(call, director, log)
        COMMITS.append(commit)
        return [line for line in lines if line not in said.splitlines()]
    except Exception as error:  # noqa: BLE001 - a reminder never changes what was decided
        tell(call, director, "after", f"上一步之後的提醒沒有看成（{type(error).__name__}: {str(error)[:200]}）")
        return []


def opening(call, director):
    """What the base gives a conversation that starts: where the work stood (resume, compact: resume_inject.py), or what the
    handover to this new one leaves open (KI-394, B14: handoff.py takeover); and that compactions come too often (KI-360)."""
    given, out = dict(input_text=json.dumps(call, ensure_ascii=False), cwd=call.get("cwd"), timeout=2 * STEP_TIMEOUT), []
    state = director / "RESUME_STATE.md"
    try:
        if call.get("source") in ("resume", "compact"):
            if state.is_file():
                out.append(tool("resume_inject", "--file", state, "--config", director / "director_work.json", **given).stdout.strip())
        else:
            out.append(tool("handoff", "takeover", "--hook", "--director", director, **given).stdout.strip())
        if call.get("source") == "compact":
            out.append(cdx_after.compacted(call))
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        out.append(f"~ NOT_CHECKED 接續／換手的檢查沒有做完（{type(error).__name__}）：自己讀 DIRECTOR/RESUME_STATE.md，再跑 handoff.py verify")
    return [text for text in out if text]


# A command a hook prints for the agent to run, however it is written: the bare name, a path, quoted or not.
PRINTED_COMMAND = re.compile(r"""((?:cdx_)?consent\.py["']? (?:messages|show|read|grant|status|ready|done|judged|small|tool|checked))(?![\w-])"""
                             r"""(?! --(?:session|transcript))""")


def name_thread(value, thread):
    """value with --session THREAD on every consent command in it: the hook knows which conversation it is, the command
    does not, and with several open in one folder a line without it is refused and the agent went through the others."""
    if isinstance(value, str):
        return PRINTED_COMMAND.sub(lambda m: f"{m[1]} --session {thread}", cdx_consent.short_names(value))
    if isinstance(value, dict):
        return {key: name_thread(item, thread) for key, item in value.items()}
    return [name_thread(item, thread) for item in value] if isinstance(value, list) else value


def respond(call, director):
    result = answer(call, director)
    thread = call.get("session_id")
    path = cdx_consent.thread_file(thread)
    # a subagent records nothing and its rollout holds no words of the user: its id is not offered
    return name_thread(result, thread) if path and cdx_consent.main_thread(path) else result


def own_memory(call):
    """Is this Codex tidying its own memory? It does so in a conversation of its own, which starts beside the user's, runs in <Codex home>/memories (a git
    folder) and takes the hooks of the project along. 6.0.1 took it for a hook of the wrong project: every command of it was stopped, and the project got a
    line about a check that did not end. Seen in the logs of a real Codex 0.180.0, 2026-12-27. A call that works in another folder is not this."""
    roots = [cdx_consent.codex_home() / name for name in ("memories", "memories_v2")]
    here = Path(call["cwd"])
    root = next((root for root in roots if root.is_dir() and contained(here, root)), None)
    if root is None or call.get("hook_event_name") != "PreToolUse":
        return root is not None
    body = patch_in_code(call)
    paths = patch_targets(call if body is None else {"tool_input": {"command": body}, "cwd": call["cwd"]}, here)
    data = call.get("tool_input")
    paths += [here / data[field] for field in PATH_FIELDS if isinstance(data, dict) and isinstance(data.get(field), str) and data[field]]
    folder = run_folder(call, here)
    return folder is not None and all(contained(path, root) for path in (folder, *paths))


def memory_call(call, director):
    """What is checked there: what no work may do (the base guard: a push, a delete git cannot bring back, the dangerous commands; and showing a password).
    Not the brief, the quota or the reminders of the project, and nothing said there is taken for words of the user."""
    if call.get("hook_event_name") != "PreToolUse":
        return {}
    blocked, _ = pre_tool(call, director, usage=False)
    if blocked:
        return base_denial(blocked)
    commands = (shell_commands(call) if call.get("tool_name") in (*SHELL_TOOLS, *CODE_TOOLS) else []) or []
    return next(filter(None, (shows_secret(command, call, call["cwd"]) for command in commands)), {})


def answer(call, director):
    event = call.get("hook_event_name")
    if event not in ("PreToolUse", "PostToolUse", "SessionStart", "SubagentStart", "PostCompact", "UserPromptSubmit",
                     "Stop"):
        return {}
    if own_memory(call):
        return memory_call(call, director) if hooks_enabled(director) else {}
    # KI-637: a turn that ends in a folder of no project belongs to the project whose hook this is. It was an error of git there: open work was not looked at, no
    # reminder was kept. Only a Stop, which looks and says; a tool call in such a folder is stopped as before
    at_home = event == "Stop" and director.name == "DIRECTOR" and base_module("notices").home(call["cwd"]) is None
    work = director.parent if at_home else checkout(call["cwd"], timeout=2)
    if not at_home and primary(work, timeout=2) != director.parent or director.name != "DIRECTOR":
        raise Refused("這個 Hook 和目前專案的 DIRECTOR 不相符")
    if not hooks_enabled(director):
        return {}
    if event == "PreToolUse":
        held = paused(call, director, work)  # KI-409: first, so a pause is told as a pause and nothing is asked before it
        blocked, note = ("", "") if held else pre_tool(call, director)
        result = held or (base_denial(blocked) if blocked else check_tool(call, director, work))
        # 5.0.0 C4S (KI-260): rule_hints reminders, H-182 for spawn_agent included (VARIANT.json agent_tools), come in
        # `note` from the base hook_guard: they are handed on whatever this hook decides.
        # 6.0.0 (KI-359): as additionalContext, which the Codex hooks page calls model-visible context. It was a
        # systemMessage until +cdx.19: that is a warning in the UI, so the agent never got it.
        if result.get("hookSpecificOutput", {}).get("permissionDecision") != "deny":
            JUDGED["result"] = dict(result, **({"hookSpecificOutput": {"hookEventName": event, "additionalContext": note}} if note else {}))
            # after a deny they wait for the next call
            note = "\n".join(filter(None, [note, *after_calls(call, director, work, note)]))
        if note:
            result.setdefault("hookSpecificOutput", {"hookEventName": event})["additionalContext"] = note
        return result
    if event == "PostToolUse":  # 5.0.0 KI-161 ④: the tool already ran; the record never changes anything
        try:
            rule_edits(call, director, work)
        except Exception as error:  # noqa: BLE001 - a record that cannot be written is a warning, never a stop
            tell(call, director, "rules", f"規則檔改動紀錄沒有寫入（{type(error).__name__}: {str(error)[:200]}）；請記進 DIRECTOR_LOG.md")
        return {}
    if event == "Stop":
        def decided(blocked, *notes):  # 6.1.0 (KI-620): what the launcher gives when the time ends while reminders are looked for
            JUDGED["result"] = dict({"decision": "block", "reason": blocked} if blocked else {}, systemMessage="\n".join(filter(None, notes)))
        late = "cdxdw [REMINDERS_LATE]：電腦忙，收工檢查做完了，其他提醒沒來得及看"
        blocked, note = stopping(call, director, lambda blocked, note: decided(blocked, note, late))
        decided(blocked, note, late)
        try:
            last = after_calls(call, director, work)  # what ended since the last call has no PreToolUse after it: told at the next step
            if last and not keep(call, director, "after", "\n".join(last)):
                COMMITS.clear()
        except Exception as error:  # noqa: BLE001 - it is said; the reminder comes again
            COMMITS.clear()
            box_failed("寫不進去", error)
        result = {"decision": "block", "reason": blocked} if blocked else {}
        if note:
            result["systemMessage"] = note
        return result
    if event == "UserPromptSubmit":
        try:
            cdx_approval.record(call, director)  # KI-023 / KI-024: the user's own words, for approval and consent
        except OSError as error:
            tell(call, director, "said", f"對話紀錄沒有寫入（{type(error).__name__}）；核准規格時可能對不到使用者這一則")
        hear(call, director, skip=call.get("prompt"))  # KI-375, with the real rollout: the base step below gets a short copy
        note = language(call, director, "prompt")
        before, _, last = note.rpartition("\n")
        note = before if last in before.splitlines() else note  # the same reminder waited from the stop before
        return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": note}} if note else {}
    if event in ("SessionStart", "SubagentStart") and call.get("session_id"):
        if event == "SessionStart" or call.get("agent_id"):
            record_rules(director, call["session_id"], call.get("agent_id"))
    again = "" if call.get("source") == "startup" else f"{director.parent / 'AGENTS.md'} 和 "  # Codex has loaded it by then; ten of ten runs read it twice
    message = f"{language_line(director)}\n讀 {again}{director / 'INDEX.md'}。照專案語言續接。不要重問已確認的需求。"
    if event == "PostCompact" or call.get("source") == "compact":
        say_again(call)
    if event == "PostCompact":  # KI-405: SessionStart (source compact) gives the model this text; here only the UI showed it
        return {}
    if event == "SessionStart":  # KI-359: a new conversation gets the reminders that wait for it (main() marks them given)
        failed = resume_failure(director)
        if failed:
            tell(call, director, "resume", failed)
            try:
                resume_told(director)
            except (OSError, ValueError):
                pass  # it is told again next time
        lines = [*opening(call, director), *(text for _, text in waiting_notices(call, director))]
        message = "\n".join([message, *(line for n, line in enumerate(lines) if line and not any(line in other for other in lines[:n]))])
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": message}}


def false_block_probe(rule_id, negative):
    """5.0.0 KI-251 (C4V CDX1): True when check_tool would still stop the call of one BLOCK_RULES entry (a negative of
    `rule_id` that is stopped is a false block). The call runs in a throwaway project: `locked` stands for an approved
    brief (the spec gate answers as if approved, else as before approval), `said` is a message of the user in a rollout,
    recorded for this call as the agent does it: cdx_consent.py grant is run, and that run stands in the rollout after the message, as Codex writes it (KI-603:
    a record without its run counts nowhere since KI-586). CODEX_HOME is an empty folder, so the host's Codex settings and rollouts are never read.
    Any stop counts (deny or ask), whichever rule gives it. rule_id is not needed to decide: each negative must pass.
    On a PC without git (the rules pack is checked there too) a git command cannot run at all, and the user's words for one
    cannot be kept (that takes its remote): there is no call that could be stopped wrongly, so that one negative is not asked.
    Every other one is, in a folder that is no repository."""
    import shutil
    import tempfile
    call = negative if isinstance(negative, dict) else {}
    no_git = bool(call.get("said")) and shutil.which("git") is None
    if no_git and call.get("tool_name") == "Bash" and program(call["tool_input"]["command"].split()[0]) == "git":
        return False
    saved_gate, saved_home, thread = globals()["gate"], os.environ.get("CODEX_HOME"), "00000000-0000-4000-8000-000000000001"
    with tempfile.TemporaryDirectory(prefix="dw-cdx-probe-") as temporary:
        work = Path(temporary).resolve() / "project"
        (work / "DIRECTOR").mkdir(parents=True)
        if not no_git:
            (work / ".git").mkdir()
        (work.parent / "codex-home").mkdir()
        os.environ["CODEX_HOME"] = str(work.parent / "codex-home")
        globals()["gate"] = (lambda director: {}) if call.get("locked") else (
            lambda director: denial("初衷卡還沒核准", "CDX_SPEC_BEFORE_LOCK"))
        try:
            if call.get("said"):
                for args in () if no_git else (("init", "-q"), ("remote", "add", "origin", "https://example.invalid/x.git")):
                    subprocess.run(["git", "-C", str(work), *args], capture_output=True, timeout=20, check=True)
                day = work.parent / "codex-home" / "sessions" / "2026" / "01" / "01"
                day.mkdir(parents=True)
                talk = day / f"rollout-2026-01-01T00-00-00-{thread}.jsonl"
                talk.write_text("".join(json.dumps(row) + "\n" for row in (
                    {"type": "session_meta", "payload": {"id": thread, "source": "vscode", "thread_source": "user"}},
                    {"type": "event_msg", "timestamp": cdx_approval.now(), "payload": {
                        "type": "item_completed", "thread_id": thread, "item": {
                            "type": "UserMessage", "id": "user-message-1", "client_id": "c",
                            "content": [{"type": "text", "text": call["said"]}]}}})), encoding="utf-8")
                name, data = call.get("tool_name"), call.get("tool_input")
                words = ["tool", name, cdx_consent.input_mark(data)] if name.startswith("mcp__") else cdx_consent.words_in(data["command"])
                line = [sys.executable, "-I", "-B", "-X", "utf8", str(Path(cdx_consent.__file__)), "grant", "--session", thread, "--cwd", str(work),
                        "--message", "user-message-1", "--", *words]
                ran = subprocess.run(line, capture_output=True, timeout=60, check=True, cwd=work).stdout.decode("utf-8")
                with talk.open("a", encoding="utf-8") as handle:
                    for row in ({"type": "function_call", "name": "exec_command", "call_id": "grant-1", "arguments": json.dumps(
                                    {"cmd": shlex.join(part.replace("\\", "/") for part in line), "workdir": str(work)})},
                                {"type": "function_call_output", "call_id": "grant-1", "output": f"Process exited with code 0\nOutput:\n{ran}"}):
                        handle.write(json.dumps({"timestamp": cdx_approval.now(), "type": "response_item", "payload": row}) + "\n")
            reply = check_tool({"hook_event_name": "PreToolUse", "tool_name": call.get("tool_name"),
                                "tool_input": call.get("tool_input"), "cwd": str(work), "session_id": thread},
                               work / "DIRECTOR", work)
        finally:
            globals()["gate"] = saved_gate
            if saved_home is None:
                os.environ.pop("CODEX_HOME", None)
            else:
                os.environ["CODEX_HOME"] = saved_home
    decision = (reply or {}).get("hookSpecificOutput", {}).get("permissionDecision")
    return decision in ("deny", "ask")


def show(result):
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False), flush=True)


def main(answer=show):
    """answer: writes the result out; cdx_hook.py hands in its own, so that it knows whether there was one."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--director", required=True, type=Path)
    args = parser.parse_args()
    event, data, delivery = "PreToolUse", {}, None
    try:
        data = json.loads(sys.stdin.buffer.read())  # bytes: json knows UTF-16 and the byte order mark Windows PowerShell puts first when its console is UTF-8
        if not isinstance(data, dict):
            raise Refused("Hook 輸入須為 JSON 物件")
        event = data.get("hook_event_name", event)
        delivery = Delivery(data, args.director)
        JUDGED.clear()
        result = respond(data, args.director.resolve(strict=True))
        JUDGED["result"] = result
    except Exception as error:  # noqa: BLE001 - a hook that dies lets the call through (Codex fails open)
        # 6.0.0: a busy PC is no verdict on the call. GitSilent: the base's own `git gave no answer`
        busy = isinstance(error, subprocess.TimeoutExpired) or type(error).__name__ == "GitSilent"
        if busy:
            error = f"{'' if event == 'PreToolUse' else '[HOOK_BUSY] '}檢查沒回應（電腦太忙），還不知道能不能做，不是不准：請再跑一次同一個動作"
        # 6.1.0 (KI-556): under the name the base counts them, and what only reads or saves goes on, as when the guard or the launcher runs out of time
        result = cdx_hook.unchecked(data, "HOOK_BUSY", str(error), "照原樣再跑一次") if event == "PreToolUse" and busy else denial(str(error)) if event == "PreToolUse" else {"systemMessage": f"cdxdw: {error}"}
        if event != "PreToolUse":  # KI-405: the user sees that; the model hears it at its next step
            tell(data, args.director, "error", f"{event} 的檢查沒有做完：{error}")
    if event == "PreToolUse":
        audit_denial(data, result, args.director)  # KI-198: the answer is already fixed; the record never changes it
    if delivery is not None:
        delivery.take_back()
    if UNSENT and event in CONTEXT_EVENTS:  # the box did not take it: said here
        output = result.setdefault("hookSpecificOutput", {"hookEventName": event})
        output["additionalContext"] = "\n".join(filter(None, (output.get("additionalContext"), *UNSENT)))
        UNSENT.clear()
    if UNSENT and event == "Stop":  # KI-620: and here to the user
        result["systemMessage"] = "\n".join(filter(None, (result.get("systemMessage"), *UNSENT)))
        UNSENT.clear()
    opening_text = (result.get("hookSpecificOutput") or {}).get("additionalContext")
    if opening_text and event in ("SessionStart", "SubagentStart", "UserPromptSubmit"):
        # 6.0.0 (KI-479): Codex puts the words of the user right behind this text, with nothing between them (openai/codex#64288)
        result["hookSpecificOutput"]["additionalContext"] = opening_text.rstrip("\n") + "\n\n"
    answer(result)
    if delivery is not None:
        delivery.sent(result)
    for commit in COMMITS:
        try:
            commit()
        except Exception as error:  # noqa: BLE001 - the answer is out: the same reminder comes again
            print(f"cdxdw: 提醒給過的記號沒有寫入（{type(error).__name__}）", file=sys.stderr)
    COMMITS.clear()
    for text in UNSENT:  # no box and no text the model reads in this event: stderr is what is left
        print(text, file=sys.stderr)
    UNSENT.clear()
    return 0
