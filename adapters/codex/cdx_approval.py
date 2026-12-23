"""5.0.0 (KI-023, KI-024): what the user typed in the Codex chat, as the hooks see it.

Codex runs UserPromptSubmit for the words the user sends; its hook input has `prompt`, `session_id`, `turn_id` and
`transcript_path`. record() keeps each prompt in DIRECTOR/brief-history/codex-chat.jsonl: DIRECTOR/ is not in Git and
the agent cannot patch brief-history/ (cdx_checks STATE_PROTECTED).

- KI-023 approval in the chat. When the agent runs `spec_gate.py approve` or `gate_check.py --snapshot`, the hook runs
  the base `spec_gate.py approve --from-chat --transcript FILE` itself. FILE holds only the user's own messages of this
  session (brief-history/<版次>-<sha256>.chat.jsonl, kept as evidence), so the card's 使用者確認原話 must be words the
  user typed. The base writes the snapshot and the approval record (source=transcript, verified=true); the hook adds
  the Codex fields. The agent's own command is not run then: it would write the record again without the evidence.
- KI-024 actions that cannot be called back are decided by cdx_consent.py since 6.0.0 (KI-372): the agent reads what the
  user meant and records it, the program checks facts. The word lists that did this here are gone.

Cross-check against the Codex rollout (`transcript_path`): a chat line counts only when it is also a message the user
typed there (event_msg item_completed UserMessage, or the older event_msg user_message), in a main thread (first line
session_meta with a string `source` and thread_source "user"; a subagent's thread never holds user words). A line
added to the chat record by a command therefore does not count. 6.0.0: with no readable rollout nothing was compared, so
the answer is `not checked` and never a yes (until +cdx.19 the chat record alone counted then). Field structure taken from local rollout files, 2026-12-12.
"""

import datetime
import hashlib
import json
from pathlib import Path
import re

from cdx_consent import thread_file
from runtime import Refused, base_common, base_module, tool

PROMPT_LIMIT = 64 << 10    # one prompt kept in the chat record
ROLLOUT_LIMIT = 256 << 20  # of a rollout larger than this the first line and this much of the end are read (the hook has seconds)
STEP_TIMEOUT = 5


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def chat_file(director):
    return director / "brief-history" / "codex-chat.jsonl"


def squash(text):
    return re.sub(r"\s+", "", text or "")


def record(call, director):
    """UserPromptSubmit: keep the user's prompt. False when the input has no prompt or session."""
    prompt, session = call.get("prompt"), call.get("session_id")
    if not isinstance(prompt, str) or not prompt.strip() or not isinstance(session, str) or not session:
        return False
    row = {"role": "user", "content": prompt[:PROMPT_LIMIT], "timestamp": now(), "session_id": session,
           "turn_id": call.get("turn_id") if isinstance(call.get("turn_id"), str) else None}
    target = chat_file(director)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return True


def rollout_messages(path):
    """(main, texts) of a Codex rollout: main is False for a subagent's or an agent-made thread; texts are the
    messages the user typed, in order. None when the file is not a readable rollout. 6.0.0: as for a consent
    (cdx_consent.spoken), a message without client_id was handed in by a program (`codex exec`, a relay) and is not
    his, unless the thread is a terminal one ("cli"); the older user_message event has no such field."""
    try:
        size, handle = path.stat().st_size, path.open("rb")
    except OSError:
        return None
    main, source, texts = None, None, []
    with handle:
        for raw in iter(handle.readline, b""):
            if main is None:
                try:
                    meta = json.loads(raw)
                except ValueError:
                    return None
                payload = meta.get("payload") if isinstance(meta, dict) else None
                if not isinstance(payload, dict) or meta.get("type") != "session_meta":
                    return None
                source = payload.get("source")
                main = isinstance(source, str) and payload.get("thread_source", "user") == "user"
                if size - handle.tell() > ROLLOUT_LIMIT:
                    handle.seek(size - ROLLOUT_LIMIT)
                    handle.readline()
                continue
            if b'"UserMessage"' not in raw and b'"user_message"' not in raw:
                continue
            try:
                entry = json.loads(raw)
            except ValueError:
                continue
            payload = entry.get("payload") if isinstance(entry, dict) else None
            if entry.get("type") != "event_msg" or not isinstance(payload, dict):
                continue
            item = payload.get("item")
            if (payload.get("type") == "item_completed" and isinstance(item, dict) and item.get("type") == "UserMessage"
                    and isinstance(item.get("content"), list) and (item.get("client_id") or source == "cli")):
                texts.append("\n".join(part.get("text", "") for part in item["content"]
                                       if isinstance(part, dict) and isinstance(part.get("text"), str)))
            elif payload.get("type") == "user_message" and isinstance(payload.get("message"), str) and source != "exec":
                texts.append(payload["message"])
    return None if main is None else (main, texts)


def user_rows(call, director):
    """(rows, rollout) - the chat lines of this session the user typed, oldest first, each marked `checked`: the rollout
    holds it. A row missing from the rollout is dropped. (None, None): no rollout can be read, nothing was compared."""
    session = call.get("session_id")
    rows = []
    try:
        lines = chat_file(director).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        lines = []
    except (OSError, UnicodeDecodeError) as error:
        raise Refused(f"讀不到對話紀錄 {chat_file(director).name}（{type(error).__name__}）")
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if (isinstance(row, dict) and isinstance(session, str) and row.get("session_id") == session
                and isinstance(row.get("content"), str) and squash(row["content"])):
            rows.append(row)
    path = call.get("transcript_path")
    found = rollout_messages(Path(path)) if isinstance(path, str) and path else None
    if found is None:  # Codex gave no path, or one that is gone (an archived thread): look by the id
        path = thread_file(session)
        found, path = (rollout_messages(path), str(path)) if path else (None, None)
    if found is None:
        return None, None
    main, texts = found
    if not main:
        raise Refused("這是子代理的對話，沒有使用者打的字；核准和收不回來的動作只在主對話裡由使用者說")
    if not rows:  # no UserPromptSubmit record (the tool route, cdxdw check-tool): the rollout itself
        return [{"role": "user", "content": text, "session_id": session, "checked": True}
                for text in texts if squash(text)], path
    said = [squash(text) for text in texts]
    return [dict(row, checked=True) for row in rows if any(squash(row["content"]) in text for text in said)], path


def approve(call, director, read=None, quote=None):
    """KI-023: run the base approve with the user's own messages as the transcript. (passed, text). read: the number the base
    printed with READ_FIRST (6.0.0, KI-372): the agent has read what the user wrote beside or after the card's words.
    quote: approve --director --quote (6.0.0, KI-406): a new 版次 the Director wrote from what the user said; the base looks for
    these words among the user's own messages of this conversation, and refuses a first card or one that drops a must-have."""
    spec = base_module("spec_gate")
    brief = director / "BRIEF.md"
    try:
        data = brief.read_bytes()
    except OSError as error:
        return False, f"CDX_SPEC_APPROVAL: FAIL 讀不到初衷卡 {brief}（{type(error).__name__}）"
    sha = spec.brief_hash(data)
    rev = spec.revision(spec.strip_comments(data.decode("utf-8-sig", errors="replace")))
    rows, rollout = user_rows(call, director)
    if rows is None:
        return False, ("CDX_SPEC_APPROVAL: FAIL 未核對：讀不到這個對話的 Codex 紀錄（CODEX_HOME/sessions 裡的 rollout 檔），沒辦法確認那句話是使用者打的，"
                       "所以不算同意。確認紀錄檔讀得到之後，照原樣再跑一次 approve；一直讀不到就告訴使用者。")
    if not rows:
        return False, ("CDX_SPEC_APPROVAL: FAIL 這個對話裡還沒有使用者親自打的字可以核對（codex exec 或別的程式送進來的訊息不算）。把初衷卡給使用者看，"
                       "使用者在對話裡回覆確認之後，把那句原話照寫進「使用者確認原話」，再跑一次 approve。")
    folder = spec.default_folder(brief)
    evidence = folder / f"{rev}-{sha}.chat.jsonl"
    # who sent it: user_rows() keeps only what the rollout marks as typed by a person, and the base asks for that (KI-018)
    body = "".join(json.dumps({"role": "user", "origin": {"kind": "human"}, "content": row["content"], "timestamp": row.get("timestamp"),
                               "session_id": row.get("session_id"), "turn_id": row.get("turn_id")},
                              ensure_ascii=False) + "\n" for row in rows)
    folder.mkdir(parents=True, exist_ok=True)
    base_common().write_bytes_atomic(evidence, body.encode("utf-8"))
    result = tool("spec_gate", "approve", "--brief", brief, *(["--director", "--quote", quote] if quote is not None else ["--from-chat"]), "--transcript", evidence,
                  *(["--read", str(read)] if read is not None and quote is None else []), timeout=STEP_TIMEOUT)
    output = (result.stdout or "").strip("\r\n")  # the indent of the first line says it is a finding
    if result.returncode != 0 or not output.splitlines() or not output.splitlines()[-1].startswith("SPEC_GATE: PASS"):
        lines = output.splitlines()  # a finding and the lines that go with it (READ_FIRST shows the user's messages)
        why = [line.strip(" -") if line.startswith("  - ") else line.strip() for n, line in enumerate(lines)
               if line.startswith(("  - ", "    ")) and any(x.startswith("  - ") for x in lines[:n + 1])]
        return False, ("CDX_SPEC_APPROVAL: FAIL " + ("\n".join(why) or (result.stderr or "").strip()[-600:]
                                                     or "規格關卡沒有結論"))
    target = folder / f"{rev}-{sha}.approval.json"
    try:
        saved = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return False, f"CDX_SPEC_APPROVAL: FAIL 核准紀錄讀不出來（{type(error).__name__}）"
    saved.update({"host": "codex", "session_id": call.get("session_id"), "rollout": rollout,
                  "rollout_checked": rollout is not None,
                  "chat_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest()})
    base_common().write_bytes_atomic(target, (json.dumps(saved, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    # 5.0.0 C2W (base KI-219): the base keeps brief-history/HASHES.json of what its own tools wrote; this hook rewrote
    # the record, so its new hash goes on the list (else spec_gate check says APPROVAL_BROKEN)
    if hasattr(spec, "record_hashes") and not spec.record_hashes(folder, [target.name]):
        return False, (f"CDX_SPEC_APPROVAL: FAIL 核准紀錄 {target.name} 寫好了，但 brief-history/HASHES.json 讀不出來、沒有記進去；"
                       "規格關卡會判 APPROVAL_BROKEN。請使用者決定怎麼處理 HASHES.json。")
    locked = next((line.strip() for line in output.splitlines() if "BRIEF_LOCKED" in line), "")
    return True, (f"CDX_SPEC_APPROVAL: PASS {locked}；Hook 已用使用者在對話裡打的字核准、寫好快照和核准紀錄"
                  f"（{target.name}），這個指令不用再跑，直接做下一步。" + "".join(
                      f"\n{line.strip()}" for line in output.splitlines() if line.strip().startswith("TELL_THE_USER")))
