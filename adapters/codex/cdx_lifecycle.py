"""Translate Codex lifecycle events into the common DW runtime checks."""

import json
import os
from pathlib import Path
import re
import shlex
import tempfile
from time import localtime, monotonic, strftime

from cdx_setup import director_config, language_settings
from runtime import Refused, base_module, require, tool

PATCH_PATH = re.compile(r"^\*\*\* (?:Add File|Delete File|Update File|Move to): (.+)$", re.M)
PATCH_TOOLS = ("apply_patch", "Edit", "Write")
PATH_FIELDS = ("file_path", "notebook_path", "path")
# Reading tools skip the specification gate and the usage line; the base hook_guard still runs for them.
# MCP tools (mcp__...) are sorted by the verb of their name in cdx_hook (5.0.0 KI-021).
READ_TOOLS = {"Read", "Glob", "Grep", "WebSearch", "WebFetch", "update_plan", "view_image", "web_search",
              "request_user_input", "request_user_input_async"}
# 5.0.0 KI-021: tool names seen in local Codex rollouts (2026-12-12). Shell tools carry the command in `command` /
# `cmd` (a string, or a list such as ["bash", "-lc", "git status"]). Code tools (`exec`, `js`) carry JavaScript that
# calls nested tools, e.g. tools.exec_command({cmd: "rg -n x"}); each literal cmd is checked as a shell command.
SHELL_TOOLS = {"Bash", "shell", "local_shell", "shell_command", "exec_command", "unified_exec"}
CODE_TOOLS = {"exec", "js"}
SHELLS = {"bash", "sh", "zsh", "powershell", "pwsh", "cmd"}
NESTED_TOOL = re.compile(r"\btools\.([A-Za-z_]\w*)\s*\(")
COMMAND_KEY = re.compile(r"""(?<![\w$])["']?(?:cmd|command)["']?\s*:""")
COMMAND_LITERAL = re.compile(r"""(?<![\w$])["']?(?:cmd|command)["']?\s*:\s*"""
                             r"""(?:"((?:[^"\\\r\n]|\\.)*)"|'((?:[^'\\\r\n]|\\.)*)')""")
STEP_TIMEOUT = 5   # one base check: hook_guard (per patch path), usage_line, stop_gate, lang_check, spec_gate
GUARD_BUDGET = 10  # every hook_guard call of one tool call together (one per patch path)
STOP_TAIL = 8 << 20  # the base stop_gate reads the last 8 MiB of a transcript as well
# 4.0.0 cdx.14 (N13): the parts of a Codex rollout that hold real tool output, taken from the field structure of local
# rollout files (~/.codex/sessions). response_item payloads: function_call_output / custom_tool_call_output (`output`:
# text, or a list of {type, text} parts). event_msg item_completed items: CommandExecution `aggregated_output`,
# McpToolCall `result`, FileChange `stdout` / `stderr`. Assistant messages, reasoning, agent messages and the tool call
# itself (its arguments / input are written by the assistant) are never output.
TOOL_OUTPUTS = {"function_call_output", "custom_tool_call_output"}
ITEM_OUTPUTS = {"CommandExecution": ("aggregated_output",), "McpToolCall": ("result",),
                "FileChange": ("stdout", "stderr")}
CODEX_KINDS = {"response_item", "event_msg", "turn_context", "session_meta"}
STAMP = re.compile(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d+)?(Z|[+-]\d\d:\d\d)?")


def patch_targets(call, fallback):
    """The paths of an apply_patch body; a relative one is taken from the hook's cwd, else from fallback."""
    data = call.get("tool_input")
    patch = data.get("command") if isinstance(data, dict) else None
    names = PATCH_PATH.findall(patch) if isinstance(patch, str) else []
    origin = Path(call.get("cwd") or fallback)
    return [origin / name for name in names]


def guard_calls(call, director):
    """A patch has no path field: one call per patch path, each with `path`, so hook_guard can apply
    director_may_write (DW6) and the user-settings paths. Any other call goes through unchanged."""
    data = call.get("tool_input")
    if (call.get("tool_name") not in PATCH_TOOLS or not isinstance(data, dict)
            or any(isinstance(data.get(field), str) for field in PATH_FIELDS)):
        return [call]
    targets = dict.fromkeys(str(path) for path in patch_targets(call, director.parent))
    return [dict(call, tool_input={"path": path}) for path in targets] or [call]


def common_check(name, args, call, director, timeout=STEP_TIMEOUT):
    result = tool(name, *args, "--config", director / "director_work.json",
                  cwd=call.get("cwd") or director.parent, timeout=timeout,
                  input_text=json.dumps(call, ensure_ascii=False))
    if result.returncode not in (0, 2):
        raise Refused(f"{name} 未回覆有效的檢查結果")
    if result.returncode == 2:
        if not result.stderr.strip():
            raise Refused(f"{name} 未提供拒絕原因")
        return result.stderr.strip(), ""
    return "", result.stdout.strip()


def code_text(call):
    """The JavaScript of a code tool call (the input itself, or its code / input / source field), else None."""
    data = call.get("tool_input")
    if isinstance(data, str):
        return data
    if isinstance(data, dict):
        return next((data[key] for key in ("code", "input", "source", "script") if isinstance(data.get(key), str)), None)
    return None


def js_escape(match):
    hexa, char = match.group(1), match.group(2)
    if hexa:
        return "\\u00" + hexa
    if char is None:
        return '\\"'  # a bare " inside a '...' literal
    return "\\" + char if char in '"\\/bfnrtu' else char


def js_string(body):
    r"""A JavaScript string literal's body as text (\xHH, \' and unknown escapes as JavaScript reads them), else
    None."""
    try:
        return json.loads('"' + re.sub(r"""\\(?:x([0-9A-Fa-f]{2})|(.))|\"""", js_escape, body) + '"')
    except ValueError:
        return None


def shell_commands(call):
    """5.0.0 KI-021: the shell commands of a shell or code tool call, as strings. None when one of them cannot be
    read (not a string, or a code tool whose cmd is built at run time); [] when the call has none."""
    name, data = call.get("tool_name"), call.get("tool_input")
    if name in SHELL_TOOLS:
        command = data.get("command", data.get("cmd")) if isinstance(data, dict) else None
        if isinstance(command, list) and command and all(isinstance(word, str) for word in command):
            head = re.split(r"[\\/]", command[0])[-1].casefold().removesuffix(".exe")
            if head in SHELLS and len(command) >= 3 and command[-2].casefold() in ("-c", "-lc", "-command", "/c"):
                return [command[-1]]
            return [shlex.join(command)]
        return [command] if isinstance(command, str) else None
    code = code_text(call)
    if name not in CODE_TOOLS or code is None:
        return None
    found = []
    for match in COMMAND_LITERAL.finditer(code):
        text = js_string(match.group(1)) if match.group(1) is not None else js_string(match.group(2))
        if text is None:
            return None
        found.append(text)
    return found if len(found) == len(COMMAND_KEY.findall(code)) else None


def nested_tools(call):
    """The nested tool names a code tool call uses (tools.NAME(...))."""
    return set(NESTED_TOOL.findall(code_text(call) or ""))


def shell_view(call):
    """The calls hook_guard sees: Codex calls its shell tool Bash even when the Windows host runs PowerShell, so on
    Windows a shell call is checked as PowerShell unless its `shell` is bash. A code tool gives one call per command."""
    name, data = call.get("tool_name"), call.get("tool_input")
    if name not in SHELL_TOOLS and name not in CODE_TOOLS:
        return [call]
    shell = str(data.get("shell", "")) if isinstance(data, dict) else ""
    kind = "PowerShell" if os.name == "nt" and not shell.lower().endswith(("bash", "bash.exe")) else "Bash"
    if name == "Bash":
        return [dict(call, tool_name=kind)]
    return [dict(call, tool_name=kind, tool_input={"command": command})
            for command in (shell_commands(call) or [])] or [call]


def pre_tool(call, director):
    notes = []
    deadline = monotonic() + GUARD_BUDGET
    for each in (part for view in shell_view(call) for part in guard_calls(view, director)):
        left = deadline - monotonic()
        if left <= 0:
            raise Refused("呼叫前檢查逾時，先停下這個動作")
        blocked, note = common_check("hook_guard", ("--hook", "pre-tool"), each, director,
                                     timeout=min(STEP_TIMEOUT, left))
        if blocked:
            return blocked, ""
        if note and note not in notes:
            notes.append(note)
    if call.get("tool_name") not in READ_TOOLS:
        blocked, note = common_check("usage_line", ("--hook", "pre-tool"), call, director)
        if blocked:
            return blocked, ""
        if note:
            notes.append(note)
    return "", "\n".join(notes)


# 6.0.0 (KI-359, KI-375): the box of reminders (tools/notices.py) and what the user said since the request table was kept
# (tools/heard.py). A base step that prints a reminder marks it as given at once; it printed it to this adapter, not to the
# agent. Delivery puts that mark back until the hook's own answer with the text in it is written.

def box_of(call, director):
    """(notices module, state folder, session) for the director's conversation, else None (a subagent gets no reminders)."""
    if not isinstance(call, dict) or call.get("agent_id") or not isinstance(call.get("session_id"), str):
        return None
    return base_module("notices"), Path(director) / ".dw_state", call["session_id"]


# KI-405: what this hook could not do or look at is told to the model. A Stop, PostCompact or any later step has no text it
# reads, so it goes into the box; a box that does not work is told in this very answer (main() adds UNSENT to it).
UNSENT = []


def keep(call, director, source, text):
    """TEXT as the open reminder of SOURCE in this conversation ("" takes it away); False when the box did not take it."""
    if not Path(director).is_dir():
        return False
    found, text = box_of(call, director), str(text or "").strip()
    if not found:
        return False
    notices, state, session = found
    source, text = f"{source}:{session}", text[:notices.MOST]
    notices.post(state, source, text, None, session)
    return (notices.read_box(state).get(source) or {}).get("text", "") == text


def tell(call, director, source, text):
    """Something went wrong in this hook: the model hears it at the next step, or now when the box does not work."""
    text = f"cdxdw {strftime('%H:%M:%S', localtime())}：{text}"
    try:
        kept = keep(call, director, f"cdx-{source}", text)
    except Exception:  # noqa: BLE001 - a reminder never costs the hook its job
        kept = False
    if not kept and text not in UNSENT:
        UNSENT.append(text)


def box_failed(what, error):
    text = f"cdxdw：提醒信箱{what}（{type(error).__name__}: {str(error)[:120]}），這次的提醒可能沒有給全；請看 DIRECTOR/.dw_state/notices.json"
    if text not in UNSENT:
        UNSENT.append(text)


def waiting_notices(call, director):
    found = box_of(call, director)
    if not found:
        return []
    try:
        return found[0].waiting(found[1], found[2])
    except Exception as error:  # noqa: BLE001 - a reminder never costs the hook its job
        box_failed("讀不到", error)
        return []


class Delivery:
    """What this hook hands out counts as given only after its answer, with the text in it, was written out."""

    def __init__(self, call, director):
        self.box = box_of(call, director)
        self.before = self.given()

    def given(self):
        """{source: text} this session is marked to have."""
        if not self.box:
            return {}
        notices, state, session = self.box
        try:
            return {source: row["text"] for source, row in notices.read_box(state).items()
                    if session in (row.get("given") or []) and isinstance(row.get("text"), str)}
        except Exception as error:  # noqa: BLE001 - see waiting_notices
            box_failed("讀不到", error)
            return {}

    def take_back(self):
        """Undo the marks the base steps made during this call."""
        if not self.box:
            return
        notices, state, session = self.box
        fresh = [source for source, text in self.given().items() if self.before.get(source) != text]
        if not fresh:
            return
        try:
            rows = notices.read_box(state)
            for source in fresh:
                rows[source]["given"] = [each for each in rows[source]["given"] if each != session]
            notices.write_box(state, rows)
        except Exception as error:  # noqa: BLE001 - see waiting_notices
            box_failed("寫不進去", error)

    def sent(self, result):
        """After the answer is out: mark the reminders whose text stands in what the agent gets."""
        output = result.get("hookSpecificOutput") if isinstance(result, dict) else None
        text = output.get("additionalContext") if isinstance(output, dict) else None
        if not self.box or not isinstance(text, str):
            return
        notices, state, session = self.box
        try:
            done = [source for source, row in notices.read_box(state).items()
                    if session not in (row.get("given") or []) and row.get("session") in (None, session)
                    and row.get("text") and row["text"] in text]
            if done:
                notices.given(state, session, done)
        except Exception as error:  # noqa: BLE001 - the answer is out already; the reminder is not marked, so it comes again
            box_failed("寫不進去", error)


def listener():
    """The base heard module; its reader is the one of cdx_consent, which skips lines that hold no message."""
    import cdx_consent
    module, load = base_module("heard"), base_module("heard")._load
    if not getattr(module, "dw_cdx", False):
        module._load, module.dw_cdx = (lambda name: cdx_consent.book() if name == "consent" else load(name)), True
    return module


def hear(call, director, skip=None):
    """KI-375 with the rollout itself. A subagent's rollout is not the director's conversation."""
    import cdx_consent
    source = cdx_consent.transcript(call)
    if source and cdx_consent.main_thread(source) is not False and not call.get("agent_id"):
        listener().hear(director, dict(call, transcript_path=source), skip=skip)


def heard_entry(call, director):
    return listener().load_state(director)["sessions"].get(call.get("session_id"))


def on_copy(name, args, call, copy, director):
    """A base step on a short copy of the rollout. It also notes how far it read in that file: that note belongs to the real
    one (hear), so it is put back."""
    module, session = listener(), call.get("session_id")
    before = heard_entry(call, director)
    try:
        return common_check(name, args, dict(call, transcript_path=str(copy)), director)
    finally:
        try:
            state = module.load_state(director)
            if state["sessions"].get(session) != before:
                state["sessions"].pop(session, None)
                if before is not None:
                    state["sessions"][session] = before
                module.save_state(director, state)
        except Exception as error:  # noqa: BLE001 - see waiting_notices
            tell(call, director, "heard", f"使用者說過的話讀到哪裡沒有記好（{type(error).__name__}: {str(error)[:120]}），"
                 "請自己看一次使用者最近說的話有沒有漏")


def codex_transcript(path):
    """Return a short normalized transcript for the base language checker."""
    rows = []
    try:
        with Path(path).open("rb") as source:
            source.seek(max(0, os.fstat(source.fileno()).st_size - 2_000_000))
            tail = source.read(2_000_000)
    except (OSError, ValueError, TypeError):
        return rows
    for line in tail.decode("utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        item = event.get("payload")
        if event.get("type") == "response_item" and isinstance(item, dict):
            role, content = item.get("role"), item.get("content")
            if item.get("type") != "message" or role not in ("assistant", "user") or item.get("phase") == "commentary":
                continue
            if isinstance(content, list):
                content = [dict(part, type="text") for part in content if isinstance(part, dict)
                           and part.get("type") in ("input_text", "output_text", "text")]
            rows.append({"role": role, "content": content})
        elif event.get("role") in ("assistant", "user"):
            rows.append(event)
    return rows


def tool_text(value):
    """The text of one tool output: a string, the strings of a part list or an MCP result (`type` names skipped)."""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(filter(None, (tool_text(part) for part in value)))
    if isinstance(value, dict):
        return "\n".join(filter(None, (tool_text(part) for key, part in value.items() if key != "type")))
    return ""


def codex_stop_transcript(path, turn=None):
    """4.0.0 cdx.14 (N13): the Codex rollout at PATH as rows the base stop_gate reads (the Claude Code form), or None
    when PATH is unreadable or holds no Codex entry. One row marks the start of this turn: the event_msg task_started of
    TURN (the hook's turn_id, when Codex gives one), else the last task_started, else the last user message. Every
    other row is one real tool output (TOOL_OUTPUTS, ITEM_OUTPUTS) as a tool_result; nothing the assistant wrote."""
    try:
        with Path(path).open("rb") as source:
            source.seek(max(0, os.fstat(source.fileno()).st_size - STOP_TAIL))
            tail = source.read(STOP_TAIL)
    except (OSError, ValueError, TypeError):
        return None
    rows, codex, matched, started, prompt = [], False, None, None, None
    for line in tail.decode("utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict) or event.get("type") not in CODEX_KINDS:
            continue
        codex = True
        item = event.get("payload") if isinstance(event.get("payload"), dict) else {}
        kind, text = (event["type"], item.get("type")), ""
        if kind == ("event_msg", "task_started"):
            started = event.get("timestamp")
            if turn and item.get("turn_id") == turn:
                matched = started
        elif kind == ("response_item", "message") and item.get("role") == "user":
            prompt = event.get("timestamp")
        elif kind[0] == "response_item" and kind[1] in TOOL_OUTPUTS:
            text = tool_text(item.get("output"))
        elif kind == ("event_msg", "item_completed") and isinstance(item.get("item"), dict):
            done = item["item"]
            fields = ITEM_OUTPUTS.get(done.get("type"), ())
            text = "\n".join(filter(None, (tool_text(done.get(field)) for field in fields)))
        if text.strip():
            rows.append({"type": "user", "message": {"role": "user",
                                                     "content": [{"type": "tool_result", "content": text}]}})
    if not codex:
        return None
    stamp = STAMP.fullmatch(str(matched or started or prompt or ""))
    if stamp:
        rows.insert(0, {"type": "user", "timestamp": stamp.group(1) + (stamp.group(2) or "Z"),
                        "message": {"role": "user", "content": ""}})
    return rows


def stop_check(call, director):
    """stop_gate on the Stop call; a Codex rollout is first turned into rows it reads (codex_stop_transcript). Without a
    transcript path, or with one that is not a Codex rollout, the call goes through unchanged: stop_gate then counts a
    file written in the last output_fresh_s seconds and any ``` block (its own fallback)."""
    transcript = call.get("transcript_path")
    rows = codex_stop_transcript(transcript, call.get("turn_id")) if isinstance(transcript, str) and transcript else None
    if rows is None:
        return common_check("stop_gate", ("--hook", "stop"), call, director)
    with tempfile.TemporaryDirectory(prefix="cdxdw-stop-") as scratch:
        normalized = Path(scratch) / "transcript.jsonl"
        normalized.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        return on_copy("stop_gate", ("--hook", "stop"), call, normalized, director)


def language(call, director, phase):
    args = ("--hook", phase)
    if phase == "stop":
        args += ("--state", director / ".dw_state" / "codex-language.json")
    transcript = call.get("transcript_path")
    needs_transcript = phase == "prompt" or not call.get("last_assistant_message")
    if isinstance(transcript, str) and transcript and needs_transcript:
        with tempfile.TemporaryDirectory(prefix="cdxdw-language-") as scratch:
            normalized = Path(scratch) / "transcript.jsonl"
            rows = codex_transcript(transcript)
            normalized.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            return on_copy("lang_check", args, call, normalized, director)[1]
    return common_check("lang_check", args, call, director)[1]


def stopping(call, director):
    hear(call, director)
    blocked, note = stop_check(call, director)
    note = "\n".join(line for line in note.splitlines() if not line.startswith("STOP_GATE: PASS"))
    output = language(call, director, "stop")
    result = json.loads(output) if output else {}
    if result.get("decision") == "block":
        blocked = "\n".join(filter(None, (blocked, result["reason"])))
    reminder = "\n".join(filter(None, (note, result.get("systemMessage"))))
    # KI-405: the user sees this, the model does not (Codex: a systemMessage is a UI warning). All of it waits for the next
    # step, in the place where the base keeps its own part of it (stop_gate.keep_for_agent).
    if reminder and not keep(call, director, "stop", "上一次停下時的提醒（使用者看得到，你當時收不到）：\n" + reminder):
        if not call.get("agent_id") and call.get("session_id"):
            UNSENT.append("cdxdw：停下時的提醒沒有存進提醒信箱")
    return blocked, reminder


def resume_state(director):
    return director / ".dw_state" / "codex-resume.json"


def resume_failure(director):
    """KI-405: what to say about the last background `codex exec resume` (cdxdw quota --resume), "" when it worked, still
    runs or waits, or was told. Facts only: is the waiter there, and did it write that it ended well."""
    state = resume_state(director)
    if not state.is_file():
        return ""
    try:
        record = json.loads(state.read_text(encoding="utf-8"))
        pid = record["pid"]
        if record.get("told") or base_module("wait_for").alive(pid):
            return ""
        with state.with_name("codex-resume.log").open("rb") as log:
            log.seek(max(0, os.fstat(log.fileno()).st_size - 65536))
            lines = [line.strip() for line in log.read().decode("utf-8", errors="replace").splitlines() if line.strip()]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        return f"自動續接有沒有成功沒查成（{type(error).__name__}）：請看 {state}"
    if f"CDX_RESUME: DONE exit=0 pid={pid}" in lines:
        return ""
    last = lines[-1][:300] if lines else "（沒有任何輸出）"
    return (f"上次排的自動續接（{record.get('at')}）沒有完成，最後一行是：{last}。先看 RESUME_STATE.md 有沒有沒做完的事；"
            "還需要自動續接就重跑 quota --wake --resume")


def resume_told(director):
    state = resume_state(director)
    record = json.loads(state.read_text(encoding="utf-8"))
    base_module("_common").write_bytes_atomic(state, json.dumps(dict(record, told=True), ensure_ascii=False, indent=2).encode("utf-8"))


def language_line(director):
    return "LANG: " + language_settings(director_config(director) or {})["user"]


def record_rules(director, session, agent=None, *, read=False, strict=False):
    """Keep observed sessions separate from an explicit file-read record. The base recorder never fails a hook (exit 0
    and a WARN when the log cannot be written); strict (the manual rules-loaded command) refuses on that WARN."""
    if not isinstance(session, str) or not session:
        raise Refused("需要真實 Codex session ID")
    config = director_config(director) or {}
    runtime = config.get("runtime") or {}
    settings = runtime.get("rules_load") or {}
    fields = settings.get("fields") or {}
    key = "log" if read else "sessions_log"
    target = settings.get(key)
    if not target:
        return False
    row = {fields.get("session", "session_id"): session}
    if isinstance(agent, str) and agent:
        row[fields.get("agent", "agent_id")] = agent
    if read:
        row[fields.get("file", "file_path")] = "AGENTS.md"
    result = tool("doctor", "--rules-load-record", director / target, timeout=STEP_TIMEOUT, input_text=json.dumps(row))
    require(result, "規則載入紀錄")
    if strict and "RULES_LOAD_RECORD not written" in (result.stderr or ""):
        raise Refused(f"規則載入紀錄沒有寫入：{result.stderr.strip()[-600:]}")
    return True
