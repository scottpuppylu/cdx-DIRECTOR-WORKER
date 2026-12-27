"""What the base says after a tool call, for Codex (6.0.0, KI-405, KI-425, KI-426).

The base has reminders that belong to the moment after a call: rule_hints.py, poll_hint.py, inject_scan.py, the action log.
The PostToolUse hook of this package runs for file edits only, and a hook whose definition changes is `modified` for Codex:
it would not be trusted after an upgrade and the project would lose its hooks. So nothing about the installed hooks changed.
The next PreToolUse (it runs before every call) and the Stop look at what ended since the last look, in the rollout, and hand
it to the same base tools. The agent gets the reminder one step later, not in another form.

  look(call, director, log)   ([reminder line], commit): commit() after the answer went out, so nothing is used up unseen
  run_dw(...)                 dw.py, with the action log this project has

A conversation that cannot be read gives no reminders here; the Stop says that it was not checked."""

import contextlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from time import monotonic, time

import cdx_consent
import cdx_talk
from runtime import base_common, base_module, tool

FIRST = 256 << 10  # a conversation this hook has not seen yet: only its end is looked at
MOST, BUDGET = 40, 2  # calls of one look, seconds of one look
SCANNED = re.compile(r"Read|WebFetch|WebSearch|Bash|PowerShell|Grep|mcp__.*")  # the matcher the base installs inject_scan with


def rollout_of(call):
    """(the rollout of whoever makes this call, the id of the subagent or None); (None, ...) when there is none."""
    agent = call.get("agent_id") if isinstance(call.get("agent_id"), str) else None
    source = cdx_consent.thread_file(agent) or cdx_consent.transcript(call)
    if source and not agent and cdx_consent.main_thread(source) is False:
        agent = str(cdx_consent.meta_of(str(source)).get("id") or "subagent")
    return (Path(source) if source else None), agent


def read_json(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def keep(path, key, **values):
    """These VALUES of KEY in the small state file; the newest sixty conversations stay."""
    data = read_json(path)
    row = dict(data.pop(key, None) or {}, **values)
    path.parent.mkdir(parents=True, exist_ok=True)
    base_common().write_json_atomic(path, dict([*list(data.items())[-59:], (key, row)]))


def first_to_say(path):
    """KI-578: is the note this small file stands for still to be said? Codex starts one hook for each call it makes at the same time, and all of
    them read the state before the first had saved it. Making the file is the claim: one of them gets it, nobody waits. Empty: being said now, and
    after a minute never said (that hook was ended); with a word in it: said."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.open("x").close()
        return True
    except OSError:
        try:
            seen = path.stat()
            return not seen.st_size and time() - seen.st_mtime > 60
        except OSError:
            return True  # not known: twice is better than never


def said_by(text):
    """The additionalContext of a base hook's answer, or its plain text."""
    try:
        return json.loads(text)["hookSpecificOutput"]["additionalContext"] if text.strip() else ""
    except (ValueError, KeyError, TypeError):
        return text.strip()


def polled(event):
    """poll_hint.py, started only for a call it would look at."""
    look = base_module("poll_hint").look_of(event["tool_name"], event["tool_input"], event["tool_response"])
    if not (look["targets"] or look["jobs"] or look["waits"] >= base_module("poll_hint").LONG_WAIT):
        return ""
    try:
        return said_by(tool("poll_hint", cwd=event.get("cwd"), timeout=2, input_text=json.dumps(event, ensure_ascii=False)).stdout)
    except subprocess.TimeoutExpired:
        return ""  # a busy PC: this one look is not counted


def look(call, director, log=None):
    source, agent = rollout_of(call)
    meta = cdx_talk.meta_of(source) if source else None
    if meta is None:
        return [], lambda: None
    state, key = director / ".dw_state" / "codex-after.json", str(meta.get("id") or source.name)
    row, size = read_json(state).get(key) or {}, source.stat().st_size
    start = max(0, size - FIRST)
    told, logged = row.get("told", start), row.get("logged", start)
    found = cdx_talk.finished(source, min(told, logged) if log else told)
    if found is None:
        return [], lambda: None
    calls, end = found
    lines, pending, until, busy = [], [], monotonic() + BUDGET, None
    hints, box = base_module("rule_hints"), None
    if log and calls:
        audit = base_module("audit_log")
        audit.LOCK_WAIT_S = 1  # this process only: the hook has seconds
        for event in calls:
            if event["end"] > logged:
                event = dict(event, session_id=call.get("session_id"), **({"agent_id": agent} if agent else {}))
                entry = audit.hook_entry(event if not event["tool_response"]["is_error"] else
                                         dict(event, hook_event_name="PostToolUseFailure", error=event["tool_response"]["output"]))
                audit.append_entry(log, entry)
        keep(state, key, logged=end)
    fresh = [event for event in calls if event["end"] > told]
    if fresh or call.get("hook_event_name") == "PreToolUse":
        with tempfile.TemporaryDirectory(prefix="cdxdw-after-") as scratch:
            copy = cdx_talk.write(source, scratch, least=1 << 20, most=16 << 20)
            for event in fresh[-MOST:]:
                if monotonic() > until:
                    mark = state.parent / "codex-busy" / re.sub(r"[^\w.-]", "_", key)
                    if first_to_say(mark):  # KI-556: once in a conversation, not at every call of a busy PC
                        busy = mark
                        lines.append(f"~ NOT_CHECKED 電腦太忙，上一步之後的提醒只看了一部分（共 {len(fresh)} 個動作）；之後再發生不再說")
                    break
                event = dict(event, session_id=call.get("session_id"), transcript_path=str(copy or ""), **({"agent_id": agent} if agent else {}))
                lines += hints.hook_lines("PostToolUse", event, call.get("cwd") or director.parent, audit=log, pending=pending)
                if SCANNED.fullmatch(event["tool_name"]):
                    lines.append(said_by(base_module("inject_scan").hook(json.dumps(event, ensure_ascii=False), log)))
                lines.append(polled(event))
            lines += before(call, copy, agent, director, log, pending)
    if agent:
        lines += long_agent(agent, source, director, state, row)

    def commit():
        keep(state, key, told=end)
        if busy:
            busy.write_text("said", encoding="utf-8")
        if pending:
            box = base_module("_runtime").state_home(call.get("cwd") or director.parent)
            hints.delivered(pending, box)
    return list(dict.fromkeys(line for text in lines if text for line in text.splitlines())), commit


def before(call, copy, agent, director, log, pending):
    """The reminders of the base for the call that is about to run, with the conversation in the form it reads. hook_guard.py
    gave the ones it could tell from the raw call; a line it gave this round does not come again. With an action log, the
    loop check too (loop_guard.py: it compares with what the log holds)."""
    if call.get("hook_event_name") != "PreToolUse":
        return []
    lines, given = [], call.get("tool_input")
    for name, data, folder in cdx_talk.calls_in(str(call.get("tool_name") or ""), given if isinstance(given, dict) else {"input": given}, call.get("cwd"))[:MOST]:
        event = dict(call, tool_name=name, tool_input=data, cwd=folder, transcript_path=str(copy or ""), **({"agent_id": agent} if agent else {}))
        lines += base_module("rule_hints").hook_lines("PreToolUse", event, call.get("cwd") or director.parent, audit=log, pending=pending)
        if log:
            loop = base_module("loop_guard")
            hit = loop.hook_reminder(event, str(log), loop.config())
            lines.append(hit[1] if hit else "")
    return lines


def long_agent(agent, source, director, state, row):
    """KI-425, with the numbers and the words of the base (rule_hints.long_agent): once for a subagent that goes on too long.
    The base counts in Claude Code's file of the agent; here its own rollout is counted, from where the last look ended."""
    if row.get("long"):
        return []
    hints = base_module("rule_hints")
    answers, squeezed, at = cdx_talk.steps(source, row.get("steps_at", 0))
    answers, squeezed = answers + row.get("steps", 0), squeezed + row.get("squeezed", 0)
    long = answers >= hints.LONG_STEPS or squeezed >= hints.LONG_SQUEEZED
    keep(state, str(cdx_talk.meta_of(source).get("id") or source.name), steps=answers, squeezed=squeezed, steps_at=at, long=long)
    if not long:
        return []
    size = f"已經做了 {answers} 步" + (f"、壓縮過 {squeezed} 次" if squeezed else "")
    base_module("notices").post(director / ".dw_state", f"long:{agent}", f"子代理 {agent} {size}。已提醒它做完手上這件、寫交接、結束；"
                                "下一步開新的子代理接，不要用它接不相干的事（快做完就讓它做完）", None)
    return [f"HINT H-425 {size}：做完手上這件、寫交接、結束，剩下的寫進交接給下一位。快完成就做完；存檔照常，這行只提醒一次、不擋"]


def compacted(call):
    """KI-360: the base line when compactions come too often, with what sets the threshold in Codex."""
    source, _ = rollout_of(call)
    if source is None:
        return ""
    text = base_module("transcript_reader").compact_advice(cdx_talk.compactions(source))
    return re.sub(r"（director_work\.json 的 window.*?）", "（Codex 的 model_auto_compact_token_limit，使用者層設定，要改先問使用者）", text) if text else ""


def run_dw(argv, repo, log):
    """dw.py for this project. Which base tools the hook runs stands in VARIANT.json (hook_files). Two it runs only when an action
    log is configured: they are added here, with the log's place."""
    module = base_module("dw")
    settings_of = module.settings_of

    def with_log(where):
        found = settings_of(where)
        for data in found if log else []:
            before = data.get("hooks", {}).get("PreToolUse", [])
            if "cdx_hook.py" in json.dumps(before):
                before.append({"hooks": [{"type": "command", "command": name} for name in
                                         ("loop_guard.py", f'audit_log.py append --log "{Path(log).as_posix()}"')]})
        return found
    module.settings_of = with_log
    before = os.getcwd()
    with contextlib.suppress(OSError):
        os.chdir(repo)
    try:
        return module.main([*argv, "--repo", str(repo)] if "--repo" not in argv else argv)
    finally:
        os.chdir(before)
