"""Translate Codex tool events to the shared specification gate."""

import argparse
from functools import lru_cache
import importlib.util
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cdx_setup import doctor_command, hooks_enabled
from cdx_lifecycle import (PATCH_PATH, READ_TOOLS, STEP_TIMEOUT, language, language_line, patch_targets, pre_tool,
                           record_rules, stopping)
from runtime import TOOLS, Refused, checkout, contained, primary, specification

READ_COMMANDS = {"ls", "pwd", "rg", "grep", "cat", "get-location", "get-content",
                 "get-item", "get-childitem", "select-string", "test-path"}
PROTECTED = {".git", ".codex", ".github", "agents.md", ".gitignore"}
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


def denial(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def command_words(command):
    if not isinstance(command, str) or re.search(r"[\r\n;&|<>%`$]", command):
        return []
    try:
        return shlex.split(command)
    except ValueError:
        return []


def readonly(words):
    if not words or any(arg.startswith(("--output", "--ext-diff", "--textconv", "--paginate", "--pre",
                                        "--hostname", "--upload-pack")) for arg in words[1:]):
        return False
    head = words[0].casefold()
    if head in READ_COMMANDS:
        return True
    if head != "git" or len(words) < 2:
        return False
    if words[1] == "worktree":
        return words[2:3] == ["list"]
    if words[1] == "branch":
        return words[2:] in ([], ["--list"], ["--show-current"])
    return words[1] in {"status", "log", "show", "rev-parse", "diff", "ls-files", "ls-tree"}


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


def git_reads(words):
    """True when the base hook_guard reads git WORDS as not changing the repository (B9a git_change)."""
    guard = base_guard()
    if guard is None:
        return False
    sub, args = guard.git_split(words[1:])
    return sub in GIT_READ_FORMS and not guard.git_change(sub, args)


def operator_only(words):
    head, rest = program(words[0]), positionals(words)
    if head in OPERATOR_WORDS:
        return True
    if rest and rest[0] in (GIT_OPERATOR_WORDS if head == "git" else OPERATOR_WORDS):
        if not (head == "git" and git_reads(words)):
            return True
    if rest[:1] == ["run"] and rest[1:2] and rest[1] in OPERATOR_WORDS:
        return True
    if any(program(word) in GATE_SCRIPTS for word in words) and any(
            word.casefold() == "approve" or word.startswith("--snapshot") for word in words):
        return True
    return any(word in ("--force", "--hard") or word.startswith(("--force-", "--force=")) for word in words)


def check_tool(call, director, work):
    name = call.get("tool_name")
    data = call.get("tool_input")
    if name in READ_TOOLS:
        return {}
    if not isinstance(data, dict):
        return denial("工具內容無法讀取，先停下這個動作。")
    if name in ("apply_patch", "Edit", "Write"):
        paths = patch_targets(call, work)
        if not paths:
            return denial("無法確認修改的檔案。")
        state_only = True
        for path in paths:
            target = path.resolve()
            if contained(target, director):
                parts = {part.casefold() for part in target.relative_to(director).parts}
                if parts & STATE_PROTECTED or target.suffix.casefold() not in (".md", ".txt", ".json", ".jsonl"):
                    return denial("閘門程式、快照及專案設定由操作者維護。")
            elif (not contained(target, work) or
                  {part.casefold() for part in target.relative_to(work).parts} & PROTECTED):
                return denial("修改超出本工作樹，或觸及受管理的設定。")
            else:
                state_only = False
        if state_only:
            return {}
    elif name == "Bash":
        command = data.get("command")
        if command == doctor_command(work, director):
            return {}
        words = command_words(command)
        if readonly(words):
            return {}
        if not words:
            return denial("看不出實際動作的複合命令：請拆成單一命令分次執行。")
        if operator_only(words):
            return denial("發布、管理指令和核准快照不由代理執行：在對話裡說明要做什麼，由使用者本人處理。")
    elif name not in ("Agent", "spawn_agent", "send_input", "EnterWorktree", "create_worktree"):
        return denial("這個工具的寫入範圍未登記。")
    specification(director, timeout=STEP_TIMEOUT)
    return {}


def respond(call, director):
    event = call.get("hook_event_name")
    if event not in ("PreToolUse", "SessionStart", "SubagentStart", "PostCompact", "UserPromptSubmit", "Stop"):
        return {}
    work = checkout(call["cwd"], timeout=2)
    if primary(work, timeout=2) != director.parent or director.name != "DIRECTOR":
        raise Refused("這個 Hook 和目前專案的 DIRECTOR 不相符")
    if not hooks_enabled(director):
        return {}
    if event == "PreToolUse":
        blocked, note = pre_tool(call, director)
        result = denial(blocked) if blocked else check_tool(call, director, work)
        if note:
            result["systemMessage"] = note
        return result
    if event == "Stop":
        blocked, note = stopping(call, director)
        result = {"decision": "block", "reason": blocked} if blocked else {}
        if note:
            result["systemMessage"] = note
        return result
    if event == "UserPromptSubmit":
        note = language(call, director, "prompt")
        return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": note}} if note else {}
    if event in ("SessionStart", "SubagentStart") and call.get("session_id"):
        if event == "SessionStart" or call.get("agent_id"):
            record_rules(director, call["session_id"], call.get("agent_id"))
    message = (f"{language_line(director)}\n讀 {director.parent / 'AGENTS.md'} 和 {director / 'INDEX.md'}。"
               "照專案語言續接。不要重問已確認的需求。")
    if event == "PostCompact":
        return {"systemMessage": message}
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": message}}


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--director", required=True, type=Path)
    args = parser.parse_args()
    event = "PreToolUse"
    try:
        data = json.load(sys.stdin)
        if not isinstance(data, dict):
            raise Refused("Hook 輸入須為 JSON 物件")
        event = data.get("hook_event_name", event)
        result = respond(data, args.director.resolve(strict=True))
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.SubprocessError) as error:
        result = denial(str(error)) if event == "PreToolUse" else {"systemMessage": f"cdxdw: {error}"}
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
