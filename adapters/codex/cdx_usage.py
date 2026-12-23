"""Adapt Codex JSONL event fields to the common usage accounting.

5.0.0 KI-190 (C4V): also a base transcript reader for tools/quota_report.py (--reader adapters/codex/cdx_usage.py
--transcript ~/.codex/sessions/...): read_messages(source), usage_calls(source) and TOOL_MAP read a Codex rollout
(JSONL). Each model call is one token_usage_record line (older rollouts: an event_msg token_count whose
total_token_usage moved); its tools are the function / custom tool calls since the call before, a tool inside exec /
js code counted on its own (tools.NAME(...)). Codex counts cached and cache-write tokens inside input_tokens and
reasoning inside output_tokens, so input = input - cached - write, cache read = cached, cache write = write. A thread
that is not the user's own (a subagent's, an agent-made one) is a side chain. The rollout format is not an official
interface: fields that are not there count as 0, values that are not numbers go to the base as PARTIAL.
"""

import contextlib
import json
import pathlib
import re

EXEC_FIELDS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens")
RPC_FIELDS = ("inputTokens", "cachedInputTokens", "outputTokens", "reasoningOutputTokens", "totalTokens")
WINDOWS = {300: "five_hour", 10080: "seven_day"}


def quota_snapshot(result):
    """Map the ChatGPT host's quota windows by duration, not by primary/secondary position."""
    result = result if isinstance(result, dict) else {}
    buckets = result.get("rateLimitsByLimitId")
    limits = buckets.get("codex") if isinstance(buckets, dict) else None
    if not isinstance(limits, dict):
        limits = result.get("rateLimits")
        if isinstance(limits, dict) and limits.get("limitId") not in (None, "codex"):
            limits = None
    windows = {}
    ambiguous = set()
    if isinstance(limits, dict):
        for name in ("primary", "secondary"):
            row = limits.get(name)
            duration = row.get("windowDurationMins") if isinstance(row, dict) else None
            if type(duration) is not int or duration not in WINDOWS:
                continue
            key = WINDOWS[duration]
            if key in windows:
                ambiguous.add(key)
                continue
            percent, reset = row.get("usedPercent"), row.get("resetsAt")
            windows[key] = {}
            if type(percent) is int and 0 <= percent <= 100:
                windows[key]["used_percentage"] = percent
            if type(reset) is int and 0 < reset < 253402300800:
                windows[key]["resets_at"] = reset
    return {"rate_limits": {key: value for key, value in windows.items() if key not in ambiguous}}


def usage_report(path, kind):
    from runtime import base_common  # here, so quota_report can load this file as a reader by its path
    common = base_common()
    invalid = []
    turns = 0
    totals = dict.fromkeys(EXEC_FIELDS, 0)
    observed = set()
    threads = {}
    with path.open(encoding="utf-8-sig") as handle:
        for line in handle:
            if not line.strip():
                continue
            event = json.loads(line)
            if not isinstance(event, dict):
                raise ValueError("Codex 事件需要 JSON 物件")
            if kind == "exec" and event.get("type") == "turn.completed":
                turns += 1
                usage = event.get("usage")
                if usage is None:
                    invalid.append(("usage", "missing object"))
                if isinstance(usage, dict):
                    observed.update(field for field in EXEC_FIELDS if usage.get(field) is not None)
                for field, value in zip(EXEC_FIELDS, common.usage_numbers(usage, EXEC_FIELDS, "usage.", invalid)):
                    totals[field] += value
            elif kind == "app-server" and event.get("method") == "thread/tokenUsage/updated":
                data = event.get("params")
                if not isinstance(data, dict) or not isinstance(data.get("threadId"), str):
                    raise ValueError("Codex 用量事件缺少對話 ID")
                usage = data.get("tokenUsage")
                if not isinstance(usage, dict):
                    invalid.append(("tokenUsage", "missing or invalid object"))
                    usage = {}
                reported = {stage: dict(zip(RPC_FIELDS, common.usage_numbers(
                    usage.get(stage), RPC_FIELDS, stage + ".", invalid))) for stage in ("total", "last")}
                thread = threads.setdefault(data["threadId"], {"usage_events": 0})
                thread.update(reported)
                thread["usage_events"] += 1
                thread["context_window"] = common.usage_number(
                    usage.get("modelContextWindow"), "modelContextWindow", invalid) or None
    facts = common.usage_partial(invalid)
    facts["status"] = "partial" if invalid else ("observed" if turns or threads else "unknown")
    if kind == "exec":
        return dict(facts, source="codex-exec-jsonl", completed_turns=turns,
                    total={field: totals[field] if field in observed else None for field in EXEC_FIELDS} if turns else None)
    return dict(facts, source="codex-app-server", threads=threads)


# 5.0.0 KI-190: the base reader interface (tools/transcript_reader.py) for quota_report.
TOOL_MAP = {"exec_command": "Bash", "shell": "Bash", "shell_command": "Bash", "local_shell": "Bash",
            "unified_exec": "Bash", "exec": "Bash", "js": "Bash", "apply_patch": "Edit", "spawn_agent": "Agent",
            "wait": "Monitor", "wait_agent": "Monitor", "sleep": "Monitor", "view_image": "Read"}
CODE_TOOLS = ("exec", "js")
NESTED = re.compile(r"\btools\.([A-Za-z_][A-Za-z0-9_]*)\s*\(")
PATCH_FILE = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+?)\s*$", re.M)
HEAD = 600  # the type of a line and of its payload stand at its start
WORTH = (b'"session_meta"', b'"turn_context"', b'"token_usage_record"', b'"token_count"', b'"item_completed"', b'"user_message"', b'"message"',
         b'"function_call"', b'"custom_tool_call"', b'"local_shell_call"')
USAGE_FIELDS = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens", "output_tokens")


def rollout_lines(source):
    """The JSON object lines of a rollout, one at a time (KI-427: a file is never read whole, and a second look opens it
    again): a path, a list of dicts, or JSONL text with newlines. What WORTH does not know (tool output, reasoning, screen
    text: most of a file) keeps its place in the count and is not parsed: {}."""
    if isinstance(source, (list, tuple)):
        yield from (row for row in source if isinstance(row, dict))
        return
    text = isinstance(source, str) and "\n" in source
    with contextlib.nullcontext(source.splitlines()) if text else pathlib.Path(source).open("rb") as lines:
        for raw in lines:
            if not text and not any(word in raw[:HEAD] for word in WORTH):
                if raw.strip():
                    yield {}
                continue
            try:
                row = json.loads(raw if text else raw.decode("utf-8-sig"))
            except ValueError:
                continue
            if isinstance(row, dict):
                yield row


def payload_of(entry):
    payload = entry.get("payload")
    return payload if isinstance(payload, dict) else {}


def thread_of(entries):
    """(main, session id): main is False for a subagent's or an agent-made thread (as cdx_approval reads it), None
    when the first line is not session_meta."""
    first = next(iter(entries), {})
    if first.get("type") != "session_meta":
        return None, None
    meta = payload_of(first)
    return (isinstance(meta.get("source"), str) and meta.get("thread_source", "user") == "user"), meta.get("id")


def text_of(parts):
    return "\n".join(part["text"] for part in parts if isinstance(part, dict) and isinstance(part.get("text"), str)) \
        if isinstance(parts, list) else ""


def read_messages(source):
    """The user's typed messages (event_msg item_completed UserMessage, older rollouts user_message) and the
    assistant's text (response_item message). In a thread that is not the user's own they are system / system."""
    main = thread_of(rollout_lines(source))[0] is not False
    typed = any(payload_of(e).get("type") == "item_completed" and isinstance(payload_of(e).get("item"), dict)
                and payload_of(e)["item"].get("type") == "UserMessage" for e in rollout_lines(source))
    out = []
    for seq, entry in enumerate(rollout_lines(source)):
        payload, role, text = payload_of(entry), None, ""
        item = payload.get("item") if isinstance(payload.get("item"), dict) else {}
        if entry.get("type") == "event_msg" and payload.get("type") == "item_completed" and \
                item.get("type") == "UserMessage":
            role, text = "user", text_of(item.get("content"))
        elif entry.get("type") == "event_msg" and payload.get("type") == "user_message" and not typed:
            role, text = "user", payload.get("message") if isinstance(payload.get("message"), str) else ""
        elif entry.get("type") == "response_item" and payload.get("type") == "message" and \
                payload.get("role") == "assistant":
            role, text = "assistant", text_of(payload.get("content"))
        if not role or not text:
            continue
        if main:
            out.append({"role": role, "content": text, "timestamp": entry.get("timestamp"), "kind": "text",
                        "meta": {"seq": seq}})
        else:
            out.append({"role": "system", "content": text, "timestamp": entry.get("timestamp"), "kind": "system",
                        "meta": {"seq": seq, "sidechain": True}})
    return out


def tools_of(item):
    """[{"name", "input"}] of one function_call / custom_tool_call / local_shell_call, in Codex names."""
    if item.get("type") == "local_shell_call":
        action = item.get("action") if isinstance(item.get("action"), dict) else {}
        command = action.get("command")
        return [{"name": "local_shell", "input": {"command": " ".join(map(str, command)) if isinstance(command, list)
                                                  else str(command or "")}}]
    name = str(item.get("name") or "")
    raw = item.get("arguments") if item.get("type") == "function_call" else item.get("input")
    try:
        args = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        args = None
    if not isinstance(args, dict):
        args = {"input": raw if isinstance(raw, str) else ""}
    if name in CODE_TOOLS:
        code = str(args.get("code") or args.get("input") or "")
        inner = NESTED.findall(code)
        if not inner:
            return [{"name": name, "input": {"command": code}}]
        return [one_tool(nested, {"cmd": code, "input": code}) for nested in inner]
    return [one_tool(name, args)]


def one_tool(name, args):
    if TOOL_MAP.get(name) == "Bash":
        command = args.get("cmd", args.get("command", args.get("input", "")))
        return {"name": name, "input": {"command": " ".join(map(str, command)) if isinstance(command, list)
                                        else str(command or "")}}
    if name == "apply_patch":
        files = PATCH_FILE.findall(str(args.get("input") or args.get("patch") or ""))
        return {"name": name, "input": {"file_path": files[0] if files else "", "files": files}}
    if name == "view_image":
        return {"name": name, "input": {"file_path": str(args.get("path") or "")}}
    return {"name": name, "input": args}


def call_usage(usage):
    """Codex usage -> the base four; a field that is there but not a non-negative number -> None (base: PARTIAL)."""
    usage = usage if isinstance(usage, dict) else {}
    got = {}
    for field in USAGE_FIELDS:
        value = usage.get(field, 0)
        got[field] = value if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0 else None
    inside = [got[f] for f in USAGE_FIELDS[:3]]
    return {"input_tokens": None if None in inside else max(0, inside[0] - inside[1] - inside[2]),
            "cache_creation_input_tokens": got["cache_write_input_tokens"],
            "cache_read_input_tokens": got["cached_input_tokens"], "output_tokens": got["output_tokens"]}


def usage_calls(source):
    """[{"id", "timestamp", "model", "usage", "tools", "meta": {"seq", "sidechain"}}], one per model call of a
    Codex rollout (see the module docstring); tool names are Codex's, the base maps them with TOOL_MAP."""
    main, session = thread_of(rollout_lines(source))
    records = any(entry.get("type") == "token_usage_record" for entry in rollout_lines(source))
    model, tools, calls, last_total = None, [], [], None
    for seq, entry in enumerate(rollout_lines(source)):
        kind, payload = entry.get("type"), payload_of(entry)
        usage = None
        if kind == "turn_context" and payload.get("model"):
            model = str(payload["model"])
        elif kind == "response_item" and payload.get("type") in ("function_call", "custom_tool_call",
                                                                    "local_shell_call"):
            tools += tools_of(payload)
        elif records and kind == "token_usage_record":
            usage = payload.get("usage")
            call_id = payload.get("response_id") or \
                f"{payload.get('session_id') or session}:{entry.get('ordinal', seq)}"
        elif not records and kind == "event_msg" and payload.get("type") == "token_count":
            info = payload.get("info") if isinstance(payload.get("info"), dict) else {}
            total = info.get("total_token_usage")
            if not isinstance(total, dict) or total == last_total:  # the same totals again: no new call
                continue
            last_total, usage = total, info.get("last_token_usage")
            call_id = f"{session}:{total.get('total_tokens', seq)}"
        if usage is None:
            continue
        calls.append({"id": call_id, "timestamp": entry.get("timestamp"), "model": payload.get("model") or model,
                      "usage": call_usage(usage), "tools": tools, "meta": {"seq": seq, "sidechain": main is False}})
        tools = []
    return calls
