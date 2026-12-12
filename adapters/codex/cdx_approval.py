"""5.0.0 (KI-023, KI-024): what the user typed in the Codex chat, as the hooks see it.

Codex runs UserPromptSubmit for the words the user sends; its hook input has `prompt`, `session_id`, `turn_id` and
`transcript_path`. record() keeps each prompt in DIRECTOR/brief-history/codex-chat.jsonl: DIRECTOR/ is not in Git and
the agent cannot patch brief-history/ (cdx_hook STATE_PROTECTED).

- KI-023 approval in the chat. When the agent runs `spec_gate.py approve` or `gate_check.py --snapshot`, the hook runs
  the base `spec_gate.py approve --from-chat --transcript FILE` itself. FILE holds only the user's own messages of this
  session (brief-history/<版次>-<sha256>.chat.jsonl, kept as evidence), so the card's 使用者確認原話 must be words the
  user typed. The base writes the snapshot and the approval record (source=transcript, verified=true); the hook adds
  the Codex fields. The agent's own command is not run then: it would write the record again without the evidence.
- KI-024 actions that cannot be called back (push, tag, publish, release, deploy, stash, config, reset, clean, delete,
  --force / --hard; MCP send / publish / delete / pay tools) run when the user's latest message in this session names
  the action with no negation in front of it ("可以 push", "好，發布"). Without that the agent says in the chat what it
  wants to do; when the user answers yes, the agent runs it. Nobody runs a command by hand.

Cross-check against the Codex rollout (`transcript_path`): a chat line counts only when it is also a message the user
typed there (event_msg item_completed UserMessage, or the older event_msg user_message), in a main thread (first line
session_meta with a string `source` and thread_source "user"; a subagent's thread never holds user words). A line
added to the chat record by a command therefore does not count. With no readable rollout the chat record alone counts
(the approval record says rollout_checked=false). Field structure taken from local rollout files, 2026-12-12.
"""

import datetime
import hashlib
import json
from pathlib import Path
import re

from runtime import Refused, base_common, base_module, tool

PROMPT_LIMIT = 64 << 10    # one prompt kept in the chat record
ROLLOUT_LIMIT = 256 << 20  # a rollout larger than this is not read (the hook has seconds, not minutes)
STEP_TIMEOUT = 5
# Words that name an action. English words match as whole words; Chinese words anywhere. A negation (不、別、勿、
# 禁止、don't, not, never, no) right before a word (6 characters) cancels it.
ACTION_WORDS = {
    "push": ("push", "推送", "推上", "推到"),
    "tag": ("tag", "標籤", "打標"),
    "publish": ("publish", "發布", "發佈", "上架"),
    "release": ("release", "發版", "發行", "發布", "發佈"),
    "deploy": ("deploy", "部署", "上線"),
    "stash": ("stash", "暫存", "收起"),
    "config": ("config", "設定"),
    "reset": ("reset", "重設", "重置", "退回"),
    "clean": ("clean", "清理", "清掉", "清除"),
    "delete": ("delete", "remove", "rm", "del", "刪除", "刪掉", "移除"),
    "force": ("force", "hard", "強制", "強推"),
    "send": ("send", "post", "share", "forward", "reply", "invite", "upload", "寄", "傳送", "發送", "發訊", "回覆",
             "分享", "轉寄", "邀請", "上傳"),
    "pay": ("pay", "buy", "purchase", "transfer", "charge", "refund", "付款", "購買", "下單", "轉帳", "退款"),
    # 5.0.0 KI-217: the verb is part of each phrase, so 「不要改 AGENTS.md」 is a negation, not a yes
    "rules": ("edit agents.md", "update agents.md", "change agents.md", "改agents.md", "修改 agents.md",
              "更新 agents.md", "改 agents.override.md", "改規則檔", "改 AGENTS.md"),
}
ACTION_NAMES = {"push": "push／推送", "tag": "tag／標籤", "publish": "發布", "release": "發版", "deploy": "部署",
                "stash": "stash／暫存", "config": "改設定", "reset": "reset／重設", "clean": "清理", "delete": "刪除",
                "force": "強制（--force／--hard）", "send": "對外發送", "pay": "付款", "rules": "改 AGENTS.md 規則檔"}
NEGATION = re.compile(r"(?:不要|不用|不准|不能|不可以|不必|不|別再|別|勿|禁止|沒有|沒|未|\b(?:don'?t|do\s+not|cannot|"
                      r"can'?t|won'?t|not|never|no))\s*[,，、]?\s*$", re.I)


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
    messages the user typed, in order. None when the file is not a readable rollout."""
    try:
        if path.stat().st_size > ROLLOUT_LIMIT:
            return None
        handle = path.open("rb")
    except OSError:
        return None
    main, texts = None, []
    with handle:
        for raw in handle:
            if main is None:
                try:
                    meta = json.loads(raw)
                except ValueError:
                    return None
                payload = meta.get("payload") if isinstance(meta, dict) else None
                if not isinstance(payload, dict) or meta.get("type") != "session_meta":
                    return None
                main = isinstance(payload.get("source"), str) and payload.get("thread_source", "user") == "user"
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
                    and isinstance(item.get("content"), list)):
                texts.append("\n".join(part.get("text", "") for part in item["content"]
                                       if isinstance(part, dict) and isinstance(part.get("text"), str)))
            elif payload.get("type") == "user_message" and isinstance(payload.get("message"), str):
                texts.append(payload["message"])
    return None if main is None else (main, texts)


def user_rows(call, director):
    """(rows, rollout) - the chat lines of this session the user typed, oldest first, each marked `checked` when the
    rollout holds it; rollout is the path read, or None. A row missing from a readable rollout is dropped."""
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
    if found is None:
        return [dict(row, checked=False) for row in rows], None
    main, texts = found
    if not main:
        raise Refused("這是子代理的對話，沒有使用者打的字；核准和收不回來的動作只在主對話裡由使用者說")
    if not rows:  # no UserPromptSubmit record (the tool route, cdxdw check-tool): the rollout itself
        return [{"role": "user", "content": text, "session_id": session, "checked": True}
                for text in texts if squash(text)], path
    said = [squash(text) for text in texts]
    return [dict(row, checked=True) for row in rows if any(squash(row["content"]) in text for text in said)], path


def named(text, action):
    """True when TEXT names ACTION with no negation right before the word."""
    for word in ACTION_WORDS[action]:
        pattern = (re.escape(word) if not word.isascii() else rf"(?<![A-Za-z]){re.escape(word)}(?![A-Za-z])")
        for match in re.finditer(pattern, text, re.I):
            if not NEGATION.search(text[max(0, match.start() - 6):match.start()]):
                return True
    return False


def latest_words(call, director):
    """The user's latest message in this session: the rollout's last typed message when the rollout is readable (an
    older chat record never stands in for it), else the last chat record."""
    path = call.get("transcript_path")
    found = rollout_messages(Path(path)) if isinstance(path, str) and path else None
    if found is not None:
        main, texts = found
        if not main:
            raise Refused("這是子代理的對話，沒有使用者打的字；收不回來的動作只在主對話裡由使用者說")
        return texts[-1] if texts else ""
    rows, _ = user_rows(call, director)
    return rows[-1]["content"] if rows else ""


def consent(call, director, actions):
    """None when the user's latest message of this session names every action; else the deny text."""
    latest = latest_words(call, director)
    missing = [name for name in sorted(actions) if not named(latest, name)]
    if not missing:
        return None
    what = "、".join(ACTION_NAMES.get(name, name) for name in missing)
    return (f"這是收不回來的動作（{what}）：使用者最新一則訊息沒有說要做。先在對話裡說明要做什麼、影響哪裡，"
            "使用者回一句同意（例如「可以，" + ACTION_WORDS[missing[0]][-1] + "」）之後再執行；使用者沒明說就不做。")


def approve(call, director):
    """KI-023: run the base approve with the user's own messages as the transcript. (passed, text)."""
    spec = base_module("spec_gate")
    brief = director / "BRIEF.md"
    try:
        data = brief.read_bytes()
    except OSError as error:
        return False, f"CDX_SPEC_APPROVAL: FAIL 讀不到初衷卡 {brief}（{type(error).__name__}）"
    sha = spec.brief_hash(data)
    rev = spec.revision(spec.strip_comments(data.decode("utf-8-sig", errors="replace")))
    rows, rollout = user_rows(call, director)
    if not rows:
        return False, ("CDX_SPEC_APPROVAL: FAIL 這個對話裡還沒有使用者親自打的字可以核對。把初衷卡給使用者看，"
                       "使用者在對話裡回覆確認之後，把那句原話照寫進「使用者確認原話」，再跑一次 approve。")
    folder = spec.default_folder(brief)
    evidence = folder / f"{rev}-{sha}.chat.jsonl"
    body = "".join(json.dumps({"role": "user", "content": row["content"], "timestamp": row.get("timestamp"),
                               "session_id": row.get("session_id"), "turn_id": row.get("turn_id")},
                              ensure_ascii=False) + "\n" for row in rows)
    folder.mkdir(parents=True, exist_ok=True)
    base_common().write_bytes_atomic(evidence, body.encode("utf-8"))
    result = tool("spec_gate", "approve", "--brief", brief, "--from-chat", "--transcript", evidence,
                  timeout=STEP_TIMEOUT)
    output = (result.stdout or "").strip()
    if result.returncode != 0 or not output.splitlines() or not output.splitlines()[-1].startswith("SPEC_GATE: PASS"):
        why = [line.strip(" -") for line in output.splitlines() if line.startswith("  - ")]
        return False, ("CDX_SPEC_APPROVAL: FAIL " + ("；".join(why) or (result.stderr or "").strip()[-600:]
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
                  f"（{target.name}），這個指令不用再跑，直接做下一步。")
