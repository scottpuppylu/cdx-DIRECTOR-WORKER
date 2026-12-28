"""A Codex rollout in the form of conversation the base tools read (6.0.0; KI-404, KI-405, KI-425, KI-426, KI-427).

The base looks at facts: which file a call changed, what ran after it, what is still running, how many steps an agent made.
It reads them from entries with role / content, tool_use and tool_result. A rollout has the same facts under other names, so
without this file every one of those checks would find nothing and say nothing.

  rows(path)              the last part of a rollout, back to where this turn began, as such entries
  write(path, folder)     the same in a file (with the subagents it started beside it), for a tool that takes a path
  finished(path, at)      ([PostToolUse input of each call that ended after byte AT], where the last of them ended)
  steps(path, at)         (answers, compactions, where the file ended) from byte AT on

A file is read from its end and in pieces, never whole. What this cannot place is left out; a file that is no rollout gives
None, and the caller then says `not checked`: it is never a yes. The rollout is no official interface. The names here come
from local files of codex-cli 0.160 and from the types of its source (ResponseItem, EventMsg)."""

import json
import os
from pathlib import Path
import re
import shlex

LEAST, MOST = 2 << 20, 96 << 20  # bytes read from the end: at least, at most
UNREAD = {"command": "codex-unreadable-command"}  # with the code beside it: a file it names was used
TEXT = 200_000                   # letters of one output kept
SHELLS = {"exec_command", "shell", "shell_command", "local_shell", "unified_exec", "Bash"}
CODE = {"exec", "js"}
STARTS = {"Agent", "followup_task", "send_input", "send_message", "resume_agent"}  # a subagent works after one of these
SHOWN = {"CommandExecution": ("aggregated_output",), "McpToolCall": ("result",), "FileChange": ("stdout", "stderr")}
KINDS = (b'"response_item"', b'"event_msg"', b'"turn_context"', b'"compacted"', b'"session_meta"')
NOISE = (b'"token_count"', b'"reasoning"', b'"agent_reasoning"', b'"agent_message"')
ENDED = re.compile(r"(?:Process exited with code|Exit code:?)\s*(-?\d+)", re.I)
RUNNING = re.compile(r"Process running with session ID\s*(\w+)", re.I)
PART = re.compile(r"^\*\*\* (Add|Update|Delete) File: (.+?)[ \t]*$", re.M)
MOVED = re.compile(r"^\*\*\* Move to: (.+?)[ \t]*$", re.M)


def text_of(value):
    """The text of an output: a string, the strings of a part list or of an MCP result."""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(filter(None, map(text_of, value)))
    if isinstance(value, dict):
        return "\n".join(filter(None, (text_of(part) for key, part in value.items() if key not in ("type", "image_url"))))
    return ""


def has_image(value):
    return any(isinstance(part, dict) and part.get("type") in ("input_image", "image") for part in value) if isinstance(value, list) else False


def backwards(path):
    """The lines of a file in blocks from its end, the last line first, each block with the bytes read so far."""
    with open(path, "rb") as handle:
        left, cut = handle.seek(0, 2), b""
        size = left
        while left:
            start = max(0, left - (4 << 20))
            handle.seek(start)
            lines = (handle.read(left - start) + cut).split(b"\n")
            cut, left = lines[0], start
            yield reversed(lines[1:] if start else lines), size - start


def tail(path, least=LEAST, most=MOST):
    """(the lines of the end of the file, oldest first: back to the start of this turn and at least LEAST bytes, MOST at most;
    is there more before them)."""
    out, begun, size = [], False, os.path.getsize(path)
    for lines, read in backwards(path):
        for line in lines:
            head = line[:400]
            if any(kind in head for kind in KINDS) and not any(word in head for word in NOISE):
                out.append(line)
                begun = begun or b'"task_started"' in head or b'"UserMessage"' in line[:2000] or b'"user_message"' in head
        if read < size and (read >= most or begun and read >= least):
            return out[::-1], True
    return out[::-1], False


def meta_of(path):
    """The session_meta of a rollout (its first line), {} when it begins with another line, None when it is no rollout."""
    try:
        with open(path, "rb") as handle:
            entry = json.loads(handle.readline(16 << 20))
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(entry, dict) or f'"{entry.get("type")}"'.encode() not in KINDS or not isinstance(entry.get("payload"), dict):
        return None
    return entry["payload"] if entry["type"] == "session_meta" else {}


# ---- one call ----

def patch_calls(body):
    """[(tool, input)] of an apply_patch body, one for each file: an added file is a Write, a changed one an Edit."""
    found, marks = [], list(PART.finditer(body))
    for mark, after in zip(marks, [*marks[1:], None]):
        kind, name, text = mark[1], mark[2], body[mark.end():after.start() if after else len(body)]
        moved = MOVED.search(text)
        lines = [line for line in text.splitlines() if not line.startswith("***")]
        if kind == "Add":
            found.append(("Write", {"file_path": name, "content": "\n".join(line[1:] for line in lines if line.startswith("+"))}))
        elif kind == "Delete":
            found.append(("Bash", {"command": f"rm {shlex.quote(name)}"}))
        else:
            hunks = re.split(r"^@@.*$", "\n".join(lines), flags=re.M)
            edits = [{"old_string": "\n".join(x[1:] for x in hunk.splitlines() if x[:1] == "-"),
                      "new_string": "\n".join(x[1:] for x in hunk.splitlines() if x[:1] == "+")} for hunk in hunks]
            edits = [e for e in edits if e["old_string"] or e["new_string"]] or [{"old_string": "", "new_string": ""}]
            path = moved[1] if moved else name
            found.append(("Edit", {"file_path": path, **edits[0]}) if len(edits) == 1 else ("MultiEdit", {"file_path": path, "edits": edits}))
    return found


def given_of(item):
    """What a call item was given: a dict, or the text of a custom tool."""
    if item.get("type") == "local_shell_call":
        return item.get("action") if isinstance(item.get("action"), dict) else {}
    raw = item.get("arguments") if item.get("type") == "function_call" else item.get("input")
    try:
        value = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return raw
    return value if isinstance(value, dict) else raw


def absolute(call, cwd):
    """The path of a patch is written from the folder the patch ran in."""
    name, given = call
    path = given.get("file_path")
    return (name, dict(given, file_path=str(Path(cwd) / path))) if isinstance(path, str) and path and cwd else call


def calls_in(name, given, cwd):
    """[(tool, input, folder)] in base names of one Codex call; a call inside the code of `exec` / `js` is one of its own."""
    from cdx_lifecycle import nested_tools, shell_commands, shell_view  # it uses this module too
    data = given if isinstance(given, dict) else {"input": given if isinstance(given, str) else ""}
    folder = data.get("workdir") or data.get("working_directory")
    here = str(Path(cwd or ".") / folder) if isinstance(folder, str) and folder else cwd
    if name in SHELLS:
        call = {"tool_name": "exec_command" if name == "Bash" else name, "tool_input": data}
        kind = shell_view(call)[0]["tool_name"]
        kind = kind if kind in ("Bash", "PowerShell") else "Bash"
        return [(kind, {"command": command}, here) for command in shell_commands(call) or ["codex-unreadable-command"]]
    body = str(data.get("input") or data.get("patch") or data.get("command") or data.get("code") or "")
    if name == "apply_patch":
        return [(*absolute(one, here), here) for one in patch_calls(body)]
    if name in CODE:
        call = {"tool_name": name, "tool_input": given if isinstance(given, str) else data}
        used, out = nested_tools(call), []
        shown = {view["tool_name"] for view in shell_view(call)} & {"Bash", "PowerShell"} or {"Bash"}
        commands = shell_commands(call)
        out += [(min(shown), {"command": command}, here) for command in commands or []]
        out += [(min(shown), dict(UNREAD, code=body), here)] if commands is None else []
        if "apply_patch" in used or PART.search(body):
            out += [(*absolute(one, here), here) for one in patch_calls(body if PART.search(body) else body.replace("\\n", "\n"))]
        for other in sorted(used - SHELLS - {"apply_patch"}):
            out += calls_in(other, {}, here)
        return out or [("Bash", dict(UNREAD, code=body), here)]
    if name in ("write_stdin", "wait", "wait_agent"):
        ident = data.get("session_id") or data.get("cell_id") or data.get("ids") or data.get("id") or ""
        return [("TaskOutput", {"task_id": " ".join(map(str, ident)) if isinstance(ident, list) else str(ident)}, here)]
    if name == "sleep":
        long = data.get("duration_ms")
        long = long / 1000 if isinstance(long, (int, float)) else data.get("seconds") if isinstance(data.get("seconds"), (int, float)) else 0
        return [("Bash", {"command": f"sleep {long:g}"}, here)]
    if name == "view_image":
        return [("Read", {"file_path": str(Path(cwd or ".") / str(data.get("path") or ""))}, here)]
    if name == "web_search":
        return [("WebSearch", {"query": str(data.get("query") or "")}, here)]
    if name == "spawn_agent":
        return [("Agent", dict(data, prompt=str(data.get("message") or ""), description=str(data.get("agent_type") or data.get("task_name") or "")), here)]
    return [(name, data, here)]


def name_of(item):
    """The name of a tool; an MCP tool may have its server in a field of its own (mcp__server__tool, as the hook gets it)."""
    if item.get("type") == "local_shell_call":
        return "local_shell"
    name, space = str(item.get("name") or ""), item.get("namespace")
    if isinstance(space, str) and space.startswith("mcp__") and not name.startswith("mcp__"):
        return f"{space.rstrip('_')}__{name}"
    return name


def ending(output):
    """(text, exit code or None, id of the session that goes on running or None, has it a picture)."""
    code, value = None, output
    if isinstance(output, str) and output[:1] == "{":
        try:
            value = json.loads(output)
        except ValueError:
            value = output
    if isinstance(value, dict):
        meta = value.get("metadata") if isinstance(value.get("metadata"), dict) else value
        code = meta.get("exit_code") if type(meta.get("exit_code")) is int else 1 if value.get("success") is False else None
        value = next((value[key] for key in ("output", "content") if key in value), value)
    text = text_of(value)
    head = text[:600]
    running, ended = RUNNING.search(head), ENDED.search(head)
    return text[:TEXT], int(ended[1]) if code is None and ended else code, running[1] if running and not ended else None, has_image(value)


# ---- the conversation ----

class Talk:
    """Takes the entries of a rollout in order and keeps them as the base form."""

    def __init__(self, cwd=None, source=None):
        self.rows, self.cwd, self.source = [], cwd, source
        self.open, self.held, self.count = {}, {}, 0  # calls with no output yet; {session id: tool_use id} that go on running
        self.done = []  # (tool, input, folder, response, failed, call id) of the calls that ended

    def say(self, at, role, content, **more):
        self.count += 1
        self.rows.append({"type": role, "timestamp": at, "uuid": more.pop("uuid", None) or f"cdx-{self.count}", "cwd": self.cwd, **more,
                          "message": {"role": role, "id": f"msg_cdx{self.count}", "content": content}})

    def take(self, entry):
        item, kind, at = entry.get("payload") if isinstance(entry.get("payload"), dict) else {}, entry.get("type"), entry.get("timestamp")
        what = item.get("type")
        if kind in ("turn_context", "session_meta"):
            self.cwd = item["cwd"] if isinstance(item.get("cwd"), str) else self.cwd
            self.source = item.get("source", self.source) if kind == "session_meta" else self.source
        elif kind == "compacted":
            self.rows.append({"type": "system", "subtype": "compact_boundary", "timestamp": at})
        elif kind == "event_msg" and what == "task_started":  # a turn can begin with no message of the user
            self.say(at, "user", "", isMeta=True)
        elif kind == "event_msg" and what == "item_completed" and isinstance(item.get("item"), dict):
            self.event(item["item"], at)
        elif kind == "event_msg" and what == "user_message" and isinstance(item.get("message"), str):
            self.prompt(item["message"], at, self.source != "exec", None)
        elif kind == "response_item" and what == "message" and item.get("role") == "assistant":
            text = text_of(item.get("content"))
            if text.strip():
                self.say(at, "assistant", [{"type": "text", "text": text}])
        elif kind == "response_item" and what in ("function_call", "custom_tool_call", "local_shell_call"):
            self.call(item, at)
        elif kind == "response_item" and what == "web_search_call":
            query = item.get("action") if isinstance(item.get("action"), dict) else {}
            self.start(f"web-{self.count}", [("WebSearch", {"query": str(query.get("query") or "")}, self.cwd)], at)
            self.finish(f"web-{self.count - 1}", "", at)
        elif kind == "response_item" and str(what).endswith("_output"):
            if item.get("call_id") in self.open:
                self.finish(item["call_id"], item.get("output"), at)
            else:  # its call is not in this part, or is of a kind not known here: what it printed was still seen
                self.shown(text_of([value for key, value in item.items() if key not in ("type", "call_id", "id")]), at)

    def prompt(self, text, at, his, ident):
        last = next((r for r in reversed(self.rows[-6:]) if r.get("type") == "user" and r.get("said")), None)
        if text.strip() and not (last and last["said"] == text.strip()):  # both forms of one message can stand in one file
            self.say(at, "user", text, uuid=ident, said=text.strip(), **({} if his else {"isMeta": True}))

    def shown(self, text, at):
        if text.strip():
            self.rows.append({"type": "system", "subtype": "item_output", "timestamp": at, "output": text[:TEXT]})

    def event(self, item, at):
        if item.get("type") == "UserMessage":
            self.prompt(text_of(item.get("content")), at, bool(item.get("client_id")) or self.source == "cli", str(item.get("id") or "") or None)
        self.shown(text_of([item.get(field) for field in SHOWN.get(item.get("type"), ())]), at)  # what a call inside `exec` printed can stand here only
        if item.get("type") == "CommandExecution":
            code = item.get("exit_code", item.get("exitCode"))
            for key, call in self.open.items():
                if key == item.get("id") or call["code"]:
                    call["ends"].append(code if type(code) is int else None)

    def call(self, item, at):
        name = name_of(item)
        self.start(item.get("call_id") or item.get("id"), calls_in(name, given_of(item), self.cwd), at, name in CODE)

    def start(self, key, calls, at, code=False):
        ids = [f"{key}#{n}" if n else str(key) for n in range(len(calls))]
        parts = [{"type": "tool_use", "id": i, "name": name, "input": dict(given)} for i, (name, given, _) in zip(ids, calls)]
        if parts:
            for part, (_, _, folder) in zip(parts, calls):  # one row each: a row has one folder
                self.say(at, "assistant", [part])
                self.rows[-1]["cwd"] = folder or self.cwd
            self.open[key] = {"parts": parts, "calls": calls, "ends": [], "code": code}

    def finish(self, key, output, at):
        call = self.open.pop(key, None)
        if not call:
            return
        text, code, running, picture = ending(output)
        shells = [p for p in call["parts"] if p["name"] in ("Bash", "PowerShell")]
        ends = dict(zip((p["id"] for p in shells), call["ends"])) if call["code"] and len(call["ends"]) == len(shells) else {}
        bad = any(x not in (0, None) for x in call["ends"]) and not ends
        for part, (_, given, folder) in zip(call["parts"], call["calls"]):
            end = ends.get(part["id"], code)
            failed = end not in (0, None) or bad
            blocks = [{"type": "text", "text": text}] + ([{"type": "image"}] if picture or part["name"] == "Read" and part["input"].get("file_path") and not failed else [])
            if running and part["name"] in ("Bash", "PowerShell"):
                # end_unknown (KI-638): Codex writes no line when it ends, only when the agent asks: the closing check does not wait for it, it asks to look
                part["input"].update(run_in_background=True, end_unknown=True)
                self.held[running] = part["id"]
            self.say(at, "user", [{"type": "tool_result", "tool_use_id": part["id"], "is_error": failed, "content": blocks}])
            self.done.append((part["name"], dict(part["input"]), folder or self.cwd, text, failed, part["id"], at))
            target = part["input"].get("task_id") if part["name"] == "TaskOutput" else None
            if target in self.held and code is not None:  # a program that went on has ended: the base reads that in this form
                self.rows.append({"type": "queue-operation", "timestamp": at, "content":
                                  f"<task-notification> <task-id>{target}</task-id> <tool-use-id>{self.held.pop(target)}</tool-use-id> "
                                  f"<status>{'failed' if code else 'completed'}</status> exit code {code} </task-notification>"})


def talk_of(lines, meta):
    talk = Talk(meta.get("cwd") if isinstance(meta.get("cwd"), str) else None, meta.get("source"))
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            talk.take(entry)
    return talk


def rows(path, least=LEAST, most=MOST):
    meta = meta_of(path)
    if meta is None:
        return None
    try:
        lines, cut = tail(path, least, most)
    except OSError:
        return None
    # the base calls nothing `never seen here` when the file begins with this line: a part of the conversation is not in it
    return [{"type": "system", "subtype": "compact_boundary"}] * cut + talk_of(lines, meta).rows


def sent_to_him(path, words):
    """KI-545: did a guard stop something since the user last spoke, and say WORDS, that he is to be asked? The base looks for this in Claude Code's form."""
    for row in reversed(rows(path, 1 << 18, 1 << 20) or []):
        if row.get("said") and not row.get("isMeta"):
            return False
        parts = row["message"]["content"] if row["type"] == "user" and isinstance(row["message"]["content"], list) else []
        for text in [row.get("output") or "", *(text_of(part.get("content")) for part in parts if part.get("type") == "tool_result")]:
            if "Command blocked by PreToolUse hook" in text and words in text:
                return True
    return False


def children(path, meta, since, most=8):
    """The rollouts of the subagents this conversation started, changed after SINCE (a time), newest first."""
    thread, top = meta.get("id"), next((p for p in Path(path).resolve().parents if p.name in ("sessions", "archived_sessions")), None)
    if not isinstance(thread, str) or not thread or top is None:
        return []
    found = []
    try:
        for file in top.rglob("rollout-*.jsonl"):
            changed = file.stat().st_mtime
            if changed >= since:
                found.append((changed, file))
    except OSError:
        return []
    out = []
    for _, file in sorted(found, reverse=True)[:60]:
        theirs = meta_of(file) or {}
        if theirs.get("id") != thread and isinstance(theirs.get("id"), str) and thread in json.dumps([theirs.get("source"), theirs.get("parent_thread_id")]):
            out.append((theirs["id"], file))
    return out[:most]


def write(path, folder, least=LEAST, most=MOST, agents=False):
    """The file with rows(path) in FOLDER, or None when PATH is no rollout. AGENTS: with <name>/subagents/agent-<id>.jsonl."""
    meta = meta_of(path)
    found = rows(path, least, most) if meta is not None else None
    if found is None:
        return None
    put = lambda target, lines: target.write_text("".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines), encoding="utf-8")  # noqa: E731
    target = Path(folder) / "transcript.jsonl"
    put(target, found)
    if agents and any(part.get("name") in STARTS for row in found if row["type"] == "assistant" for part in row["message"]["content"]):
        first = next((r["timestamp"] for r in found if isinstance(r.get("timestamp"), str)), None)
        begun = _seconds(first)
        for ident, file in children(path, meta, begun) if begun else []:
            theirs = rows(file, least // 2, most // 4)
            if theirs:
                (target.with_suffix("") / "subagents").mkdir(parents=True, exist_ok=True)
                put(target.with_suffix("") / "subagents" / f"agent-{ident}.jsonl", theirs)
    return target


def _seconds(stamp):
    from runtime import base_module
    when = base_module("_runtime").parse_iso(stamp or "")
    return when.timestamp() if when else None


def finished(path, at, most=8 << 20):
    """([PostToolUse input], end) of the calls whose output was written after byte AT; MOST: how much is looked at. A call is
    read again from its start, so one that began before AT is known too. None: no rollout."""
    meta = meta_of(path)
    if meta is None:
        return None
    try:
        with open(path, "rb") as handle:
            size = handle.seek(0, 2)
            at = 0 if at > size else at
            at = max(at, size - most)
            begin = max(0, at - (1 << 20))  # the start of a call that was going on
            handle.seek(begin)
            data = handle.read(size - begin)
    except OSError:
        return None
    talk, here, end, ends = Talk(meta.get("cwd") if isinstance(meta.get("cwd"), str) else None, meta.get("source")), begin, at, []
    for number, line in enumerate(data.split(b"\n")[:-1]):  # a line that is still being written waits
        here += len(line) + 1
        if (number or not begin) and any(kind in line[:400] for kind in KINDS):
            try:
                entry = json.loads(line)
            except ValueError:
                entry = None
            if isinstance(entry, dict):
                talk.take(entry)
        ends += [here] * (len(talk.done) - len(ends))
        end = max(end, here)
    return [{"hook_event_name": "PostToolUse", "tool_name": name, "tool_input": given, "cwd": folder, "tool_use_id": ident,
             "tool_response": {"output": text, "is_error": failed}, "at": when, "end": stop}
            for stop, (name, given, folder, text, failed, ident, when) in zip(ends, talk.done) if stop > at], end


def steps(path, at=0, piece=4 << 20):
    """(answers of the model, compactions, where the last whole line ended) from byte AT on, a piece at a time."""
    records = counts = squeezed = pending = 0
    with open(path, "rb") as handle:
        handle.seek(at if at <= os.fstat(handle.fileno()).st_size else 0)
        at = handle.tell()
        for part in iter(lambda: handle.readline(piece), b""):
            if not pending:
                head = part[:400]
                squeezed += b'"compacted"' in head
                records, counts = records + (b'"token_usage_record"' in head), counts + (b'"token_count"' in head)
            pending += len(part)
            if part.endswith(b"\n"):
                at, pending = at + pending, 0
    return records or counts, squeezed, at


def compactions(path, most=48 << 20):
    """[{"at", "before", "after"}] of the compactions in the last part of a rollout, as transcript_reader.compactions gives
    them: the tokens of the last call before and of the first call after each."""
    out, used, waiting = [], None, None
    with open(path, "rb") as handle:
        handle.seek(max(0, handle.seek(0, 2) - most))
        for line in handle:
            head = line[:400]
            if b'"token_count"' not in head and b'"compacted"' not in head:
                continue
            try:
                entry = json.loads(line)
                if entry.get("type") == "compacted":
                    waiting = {"at": str(entry.get("timestamp")), "before": used, "after": None}
                    out.append(waiting)
                    continue
                used = int(entry["payload"]["info"]["last_token_usage"]["input_tokens"])
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            if waiting is not None:
                waiting["after"], waiting = used, None
    return out
