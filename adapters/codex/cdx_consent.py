"""What the user said in Codex, and what may be done because of it (6.0.0, KI-372). No list of words that mean yes or no.

Three jobs in one file:
1. The consent_reader of VARIANT.json: spoken(), words_of(), id_of(), calls_of(), transcript_of(), packed_of(), readable(), same_host() let the base
   tools (consent.py, heard.py, hook_guard.py) read a Codex rollout (~/.codex/sessions/**/rollout-<time>-<thread>.jsonl).
2. The command the agent runs to record what the user meant (consent_command of VARIANT.json, so the base names it in its
   texts). It is the base consent.py with two more kinds of action:

     python -I -X utf8 cdx_consent.py messages --session THREAD
     python -I -X utf8 cdx_consent.py grant --session THREAD --cwd DIR --message ID [--context ID] [--list FILE] -- COMMAND
     python -I -X utf8 cdx_consent.py read | done | status ...          as in the base tool

   Without --session and --transcript it takes the one conversation of this folder that is in use (this_thread).
   COMMAND is what the base tool takes (`git push ...`, a publish, a delete with whole names, `mcp__server__tool C-...`: since
   6.0.0 the base guard asks about these itself, so one record answers both), any other single command word for word (a tag, a
   deploy), `edit FILE...` for the rules files Codex loads, or `tool NAME input:HASH` for an MCP call the base does not hold
   (the hook prints it). `tool NAME KIND`, `judged`, `small`, `show`, `ready` go to the base tool as they are. A grant covers that command in that folder and nothing else.
3. refusal(): the question cdx_checks.py asks before a step that cannot be called back: None (go on), or why not, with the
   command that records the user's words. The checks are the base ones (consent.check): the message is in the rollout, the
   user sent it, its text is the same, the action is the recorded one, nothing he said since is unread.

Who is the user, in a rollout (facts seen in local files of codex-cli 0.160, 2026-12-22): event_msg item_completed with a
UserMessage item. What the app sent for the user has a client_id, an answer to a question card too. A message with no
client_id was handed in by a program (`codex exec`, a relay): it is shown and has to be read, but no grant can cite it.
Exception: a thread whose session_meta says source "cli" (a person at the terminal; no such file was at hand to look at).
Subagent rollouts hold no UserMessage. The transcript format is not a stable interface (Codex hooks page).
"""

from functools import lru_cache
from contextlib import redirect_stdout, suppress
from datetime import datetime, timezone
import atexit
import hashlib
import importlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent.parent / "tools"
THREAD = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
# a block the app puts in front of what the user typed (its own state, no words of his)
APP_BLOCK = re.compile(r"\s*<in-app-browser-context\b[^>]*>.*?</in-app-browser-context>\s*", re.S)
ROLLOUT = re.compile(rf"rollout-.*-({THREAD.pattern})")
# a line with none of these is no message: a tool result, a token count, a reasoning step. The last two: Claude Code's
WORTH = (b'"UserMessage"', b'"message"', b'"queued_command"', b'"queue-operation"')
# the commands a hook asks the agent to run: what was said, and the table of what was asked for. They write records only
OWN_COMMANDS = {"cdx_consent.py": {"messages", "grant", "read", "done", "status", "show", "tool", "judged", "small", "ready", "checked"}, "request_ledger.py": {"check", "seen", "init"}}
OWN_COMMANDS["consent.py"] = OWN_COMMANDS["cdx_consent.py"]
OWN_COMMANDS["pause_ctl.py"] = {"on", "status"}  # KI-409: stopping needs no approved brief; `off` waits for it, as in 5.1.0


# ---- 1. the reader ----

def codex_home():
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()


@lru_cache(maxsize=64)
def _thread_file(home, thread):
    found = [p for top in ("sessions", "archived_sessions") for p in (home / top).glob(f"**/rollout-*-{thread}.jsonl")]
    return max(found, key=lambda p: p.stat().st_mtime, default=None)


def thread_file(thread):
    """The newest rollout of a thread under the Codex home, or None. The name of its file will do too."""
    named = ROLLOUT.fullmatch(thread) or THREAD.fullmatch(thread) if isinstance(thread, str) else None
    return _thread_file(codex_home(), named.group(named.re.groups)) if named else None


# KI-584: seven days after the last word Codex (the app) packs a conversation into `.jsonl.zst` and takes the plain file away; the user may also archive it, which
# moves it. A lasting yes stands in such a conversation. It is read as it is: no copy of ours could show that nobody changed it. Python has had a
# reader for this format since 3.14 only, so Codex itself unpacks a copy, in a home of its own in the temporary folder: no sign-in, no settings, no network.
UNPACK_SECONDS = 6  # for all of one hook run; a hook has less than that left for each of many
_UNPACKED = {}


def packed_of(session):
    """The name a conversation had before Codex packed it, when only the packed one is there; None for a subagent's. transcript_of() does not name these:
    the reminder of what was said lately asks it about every conversation at every message."""
    named = ROLLOUT.fullmatch(session) or THREAD.fullmatch(session) if isinstance(session, str) else None
    found = _packed(codex_home(), named.group(named.re.groups)) if named else None
    plain = found and found.with_suffix("")
    return plain if plain and main_thread(plain) else None


def _packed(home, thread):
    return next((p for top in ("sessions", "archived_sessions") for p in sorted((home / top).glob(f"**/rollout-*-{thread}.jsonl.zst"))), None)


def readable(path):
    """Where the conversation PATH can be read now: itself, where Codex moved it in the same home, or its packed file unpacked for this run. OSError
    when that cannot be done: then a yes in it does not count and the user is asked, as for a file that is not there."""
    path = Path(path)
    if path.is_file():
        return str(path)
    named, top = ROLLOUT.fullmatch(path.stem), next((p for p in path.parents if p.name in ("sessions", "archived_sessions")), None)
    if not named or not top:
        return str(path)
    moved = _thread_file.__wrapped__(top.parent, named[1])
    packed = None if moved else _packed(top.parent, named[1])
    if not packed:
        return str(moved or path)
    if packed not in _UNPACKED:
        try:
            _UNPACKED[packed] = unpack(packed)
        except Exception as error:  # noqa: BLE001 - whatever it was, it is not read; said once, not tried again in this run
            _UNPACKED[packed] = OSError(f"舊對話被 Codex 壓縮過，這次沒能打開：{error}")
    if isinstance(_UNPACKED[packed], OSError):
        raise _UNPACKED[packed]
    return _UNPACKED[packed]


def plain_size(packed):
    """How long the text of a zstd file is, as its first bytes say; Codex always writes that."""
    with open(packed, "rb") as fh:
        head = fh.read(18)
    if head[:4] != b"\x28\xb5\x2f\xfd":
        raise ValueError("不是 zstd 檔")
    kind, single = head[4] >> 6, head[4] >> 5 & 1
    at, long = 5 + (not single) + (0, 1, 2, 4)[head[4] & 3], (single, 2, 4, 8)[kind]
    if not long:
        raise ValueError("檔頭沒寫原來多長")
    return int.from_bytes(head[at:at + long], "little") + (256 if long == 2 else 0)


def unpack(packed):
    left = UNPACK_SECONDS - sum(_SPENT)
    if left <= 0:
        raise TimeoutError("這次要打開的舊對話太多，時間用完了")
    for old in Path(tempfile.gettempdir()).glob("dw-codex-unpack-*"):  # of a run that was ended before it could clear up
        with suppress(OSError):
            if time.time() - old.stat().st_mtime > 3600:
                shutil.rmtree(old, ignore_errors=True)
    size, folder, began = plain_size(packed), tempfile.mkdtemp(prefix="dw-codex-unpack-"), time.monotonic()
    atexit.register(shutil.rmtree, folder, ignore_errors=True)
    try:
        home = Path(folder) / "home"
        out = home / "sessions" / Path(*packed.name[8:18].split("-")) / packed.with_suffix("").name
        out.parent.mkdir(parents=True)
        try:
            from compression import zstd
        except ImportError:
            by_codex(packed, out, home, left)
        else:
            with zstd.open(packed) as text, open(out, "wb") as copy:
                shutil.copyfileobj(text, copy)
        with open(out, "r+b") as copy:  # Codex adds a line of its own when it takes a conversation up again
            if copy.seek(0, os.SEEK_END) < size:
                raise ValueError("打開後比原來短")
            copy.truncate(size)
        return str(out)
    finally:
        _SPENT.append(time.monotonic() - began)


_SPENT = []


def by_codex(packed, out, home, seconds):
    """Codex takes the conversation up in HOME, which holds nothing else: before it adds a line it writes the plain file back. No turn is started."""
    program = codex_program()
    if not program:
        raise OSError("這台電腦上找不到 codex 程式")
    rpc, thread = sys.modules.get("cdx_rpc") or _beside("cdx_rpc"), ROLLOUT.fullmatch(out.stem)[1]
    top = next(p for p in packed.parents if p.name in ("sessions", "archived_sessions")).parent
    shutil.copyfile(packed, out.with_name(packed.name))
    (home / "config.toml").write_text("[analytics]\nenabled = false\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("CODEX", "OPENAI")) and k.upper() != "NO_PROXY"}
    env.update({"CODEX_HOME": str(home), **dict.fromkeys(("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"), "http://127.0.0.1:9")})  # nothing is sent anywhere
    given, until = {thread}, time.monotonic() + seconds
    with rpc.AppServer(program, str(home), env=env, patience=seconds, quiet=True) as server:
        while not out.is_file():
            try:
                server.call("thread/resume", {"threadId": thread, "cwd": str(home), "excludeTurns": True}, timeout=max(.1, until - time.monotonic()))
                break
            except rpc.RPCError as error:  # it began as a branch of another conversation: that one is needed beside it
                needed = next((t for t in error.threads if t not in given), None)
                source = needed and (_thread_file.__wrapped__(top, needed) or _packed(top, needed))
                if not source:
                    raise
                given.add(needed)
                shutil.copyfile(source, out.with_name(source.name))
    if not out.is_file():
        raise OSError("Codex 沒有把它還原")


def codex_program():
    """The codex program: of PATH, else the one the app keeps. Never one in the folder the hook runs in (Windows looks there first): anybody can put one there."""
    here, names = Path.cwd().resolve(), ("codex.exe", "codex.cmd") if os.name == "nt" else ("codex",)
    folders = [Path(p) for p in os.environ.get("PATH", "").split(os.pathsep) if p and os.path.isabs(p)]
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        kept = Path(os.environ["LOCALAPPDATA"], "OpenAI", "Codex", "bin")
        folders += sorted((p for p in kept.glob("*") if (p / "codex.exe").is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
    elif sys.platform == "darwin":
        folders.append(Path("/Applications/Codex.app/Contents/Resources"))
    for folder in folders:
        with suppress(OSError, ValueError):
            for name in names:
                real = (folder / name).resolve()
                if (folder / name).is_file() and here not in (folder.resolve(), *folder.resolve().parents, *real.parents):
                    return str(folder / name)
    return None


def _beside(name):
    """A module of this folder; the base loads this file by its path, so the folder is not on the import path there."""
    sys.path.insert(0, str(HERE))
    try:
        return importlib.import_module(name)
    finally:
        sys.path.remove(str(HERE))


@lru_cache(maxsize=64)
def meta_of(path):
    """The session_meta of a rollout (its first line), or {}."""
    try:
        with open(readable(path), "rb") as fh:
            entry = json.loads(fh.readline())
        payload = entry.get("payload") if entry.get("type") == "session_meta" else None
    except (OSError, ValueError, AttributeError, TypeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def main_thread(path):
    """False when the rollout says it is a subagent's; None when the file is no rollout."""
    meta = meta_of(str(path)) if path else {}
    return (isinstance(meta.get("source"), str) and meta.get("thread_source", "user") == "user") if meta else None


PICTURES = {"local_image", "image", "input_image"}  # the parts of a message that are pictures (local files: local_image)


def part_text(content):
    return "\n".join(p["text"] for p in content or [] if isinstance(p, dict) and isinstance(p.get("text"), str))


@lru_cache(maxsize=1)
def host_reader():
    """The base consent.py with its own reader. A line without `payload` is no rollout line: a project can be opened in
    Claude Code too, and the base tools read that transcript with the reader this file gives them."""
    module = _load("consent")
    module._READER.append(None)
    return module


def spoken(entry):
    if "payload" not in entry:
        return host_reader().spoken(entry)
    payload = entry.get("payload") if entry.get("type") == "event_msg" else None
    item = payload.get("item") if isinstance(payload, dict) and payload.get("type") == "item_completed" else None
    if not isinstance(item, dict) or item.get("type") != "UserMessage" or not isinstance(item.get("content"), list):
        return None
    text = APP_BLOCK.sub("", part_text(item["content"]), count=1).strip()
    shown = [{"type": "image"} for part in item["content"] if isinstance(part, dict) and part.get("type") in PICTURES]
    if not text and not shown:
        return None
    sure = bool(item.get("client_id"))
    if not sure:
        found = thread_file(payload.get("thread_id"))
        sure = bool(found) and meta_of(str(found)).get("source") == "cli"
    # 6.1.0 (KI-538): a message of pictures alone is one too, and has to be looked at; the words about it are the base's
    return host_reader().with_pictures({"id": str(item.get("id") or ""), "text": text, "sure": sure, "at": entry.get("timestamp")}, shown)


def words_of(entry):
    """What another line says: the assistant's message."""
    if "payload" not in entry:
        return host_reader().words_of(entry)
    payload = entry.get("payload") if entry.get("type") == "response_item" else None
    if not isinstance(payload, dict) or payload.get("type") != "message" or payload.get("role") != "assistant":
        return ""
    return part_text(payload.get("content"))


def id_of(entry):
    """The id of a line, whoever wrote it: the agent's list the user answered is cited by it."""
    if "payload" not in entry:
        return entry.get("uuid")
    payload = entry["payload"] if isinstance(entry["payload"], dict) else {}
    item = payload.get("item") if isinstance(payload.get("item"), dict) else payload
    return item.get("id")


@lru_cache(maxsize=1)
def talk_module():
    """cdx_talk.py and what it uses; the base loads this file by its path, so the folder is not on the import path there."""
    sys.path.insert(0, str(HERE))
    try:
        import cdx_lifecycle  # noqa: F401 - cdx_talk.calls_in() looks for it later
        import cdx_talk
    finally:
        sys.path.remove(str(HERE))
    return cdx_talk


def calls_of(entry):
    """What this line ran, or what came back. A command inside the code of `exec` or `js` is a call of its own; the code goes
    with it, because a command may be put together there. `failed` is None when the line gives no exit code: no pass."""
    if "payload" not in entry:
        return host_reader().parts(entry)
    cdx_talk = talk_module()
    item, at = entry["payload"] if isinstance(entry["payload"], dict) else {}, entry.get("timestamp")
    kind = item.get("type")
    if entry.get("type") == "event_msg" and kind == "item_completed" and isinstance(item.get("item"), dict):
        ran = item["item"]
        command, code = ran.get("command"), ran.get("exit_code", ran.get("exitCode"))
        if ran.get("type") != "CommandExecution" or not command:
            return []
        head = re.split(r"[\\/]", str(command[0]))[-1].casefold() if isinstance(command, list) else ""
        command = sys.modules["cdx_lifecycle"].shell_commands({"tool_name": "exec_command", "tool_input": {"command": command}})  # what `pwsh -Command` got
        # 6.1.0: this line is written when it ended; when it began stands beside it, and an older Codex does not say
        began = item.get("started_at_ms")
        began = datetime.fromtimestamp(began / 1000, timezone.utc).isoformat() if type(began) is int else ""
        return [{"id": ran.get("id"), "name": "PowerShell" if head.startswith(("pwsh", "powershell")) else "Bash", "input": {"command": command[0] if command else ""},
                 "cwd": ran.get("cwd"), "at": began},
                {"id": ran.get("id"), "failed": code != 0 if type(code) is int else None, "at": at,
                 "text": cdx_talk.text_of(ran.get("aggregated_output"))}]
    if entry.get("type") != "response_item":
        return []
    if kind in ("function_call", "custom_tool_call", "local_shell_call"):
        ident, name, given = item.get("call_id") or item.get("id"), cdx_talk.name_of(item), cdx_talk.given_of(item)
        calls = [{"id": ident, "name": tool, "input": data, "cwd": folder, "at": at or ""} for tool, data, folder in cdx_talk.calls_in(name, given, None)]
        known = name in cdx_talk.SHELLS or name == "apply_patch"  # the lines above hold all of these
        return calls if known else [*calls, {"id": ident, "name": name, "input": {"given": given}, "cwd": None, "at": at or ""}]
    if kind in ("function_call_output", "custom_tool_call_output"):
        text, code, running, _ = cdx_talk.ending(item.get("output"))
        return [{"id": item.get("call_id"), "failed": None if running or code is None else code != 0, "text": text, "at": at}]
    return []


def scope_home(source):
    """6.1.0 (KI-535): where the pointers to a standing yes for several repositories stand, and what was checked: in the Codex home SOURCE is of (the
    base would take the folder of the day). Where the sandbox lets nothing be written there, the base keeps it in the project and says so."""
    top = next((p for p in host_reader().real(source).parents if p.name in ("sessions", "archived_sessions")), None)
    return top.parent / "dw-scopes" if top else host_reader().scope_home(source)


def transcript_of(session):
    """The rollout of this conversation; a subagent's holds no words of the user."""
    found = thread_file(session)
    return found if found and main_thread(found) else None


def same_host(kept, source):
    """Are both files conversations of one Codex home (its sessions/ and archived_sessions/, real places as in the base, KI-380),
    or do they stand in one folder? Whether a yes from another conversation counts here, the base asks by itself."""
    def home(path):
        path = host_reader().real(path)
        return next((p.parent for p in path.parents if p.name in ("sessions", "archived_sessions")), None)
    homes = home(kept), home(source)
    return homes[0] == homes[1] if any(homes) else host_reader().same_host(kept, source)


def this_thread(cwd, now=None, limit=200):
    """(id, "") of the main conversation this folder has in use, or ("", why). Codex gives a command no id of its
    conversation, so with two in use in the last ten minutes nothing is picked."""
    try:
        here = Path(cwd).resolve()
        files = sorted((codex_home() / "sessions").rglob("rollout-*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
        found = []
        for path in files:
            meta = meta_of(str(path))
            if main_thread(path) and isinstance(meta.get("cwd"), str) and THREAD.fullmatch(str(meta.get("id"))):
                there = Path(meta["cwd"]).resolve()
                if there == here or there in here.parents:
                    found.append((path.stat().st_mtime, meta["id"]))
    except OSError as error:
        return "", f"讀不到 Codex 的對話紀錄（{type(error).__name__}）"
    if not found:
        return "", "找不到這個資料夾的 Codex 對話紀錄：用 --session 指定"
    live = [thread for at, thread in found if at > (now or time.time()) - 600]
    if len(set(live)) > 1:
        return "", f"這個資料夾有 {len(set(live))} 個對話同時在用，用 --session 指定是哪一個：{'、'.join(dict.fromkeys(live))}"
    return found[0][1], ""


# ---- the base tools ----

def _load(name):
    spec = importlib.util.spec_from_file_location(f"dw_cdx_{name}", TOOLS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@lru_cache(maxsize=1)
def guard():
    return _load("hook_guard")


@lru_cache(maxsize=1)
def book():
    """The base consent.py (it reads a rollout with this file), this copy with the other actions this package asks about."""
    module = _load("consent")
    parse = module.entry_of

    def entry_of(raw):
        """who_names(), which looks for the message to cite, knows a line only by its `uuid`."""
        entry = parse(raw)
        if entry and "payload" in entry:
            entry.setdefault("uuid", str(id_of(entry) or ""))
        return entry
    module.git_action, module.resolve, module.entry_of = module.resolve, action_of, entry_of
    return module


# ---- the action ----

def words_in(command):
    """The words of a command as the program gets them; a backslash stays (a Windows path)."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=False)
    lexer.whitespace_split, lexer.escape, lexer.commenters = True, "", ""
    try:
        return list(lexer)
    except ValueError:
        return []


def by_base(words):
    """A push or a removal the base rules know: they say which forms of it can be approved at all."""
    return bool(words) and re.split(r"[\\/]", words[0])[-1].casefold() in ("git", "git.exe") \
        and guard().git_split(list(words[1:]))[0] in ("push", "branch", "worktree")


@lru_cache(maxsize=1)
def rules():
    return guard().load_rules(str(TOOLS / "guard_rules.json"))


def held_by_base(words, cwd):
    """A command the base guard asks the user's words for by itself (hook_guard.run_action: publishing, deleting, moving a tag,
    throwing changes away): recorded as the base compares it, or its yes would not count there. A form it does not
    take (a delete with a wildcard) is refused with its reason, so no record is made that lets nothing through."""
    find = getattr(guard(), "run_action", None)  # not in the tools of 5.1.0, after a rollback
    return find is not None and any(find(" ".join(shlex.quote(w) for w in words), "bash", str(cwd), rules(), "director"))


def delete_targets(words, cwd):
    """Everything a delete command removes, one by one: a pattern is every file it matches now, so a file that came later is
    not on the list the user saw. A word this cannot place counts as a name: then it has to be on the list too."""
    second = next((i for i, w in enumerate(words) if i and not w.startswith("-")), 0)  # `sudo rm`, `git rm`
    for at in (0, second) if words else ():
        head = re.split(r"[\\/]", words[at])[-1].casefold().removesuffix(".exe")
        if head in ("rm", "del", "rmdir", "remove-item"):
            break
    else:
        return []
    found, skip = [], False
    for word in words[at + 1:]:
        if skip or word.startswith("-"):
            skip = not skip and word.casefold() in ("-erroraction", "-ea")
            continue
        if os.name == "nt" and head in ("del", "rmdir") and word.casefold() in ("/q", "/f"):
            continue
        for name in filter(None, word.split(",") if head == "remove-item" else [word]):
            found += matching(name, cwd) or [name]
    return list(dict.fromkeys(found))


def matching(name, cwd):
    """The files a pattern matches now, written as the pattern writes them (hidden files too); [] for a plain name."""
    if not re.search(r"[*?\[]", name):
        return []
    path = Path(name)
    top = Path(path.anchor) if path.is_absolute() else Path(cwd)
    try:
        return sorted(p.as_posix() if path.is_absolute() else p.relative_to(top).as_posix()
                      for p in top.glob(path.relative_to(path.anchor).as_posix() if path.is_absolute() else path.as_posix()))
    except (OSError, ValueError, NotImplementedError):
        return []


NO_FORCE = "刪除用一般寫法，不要加 -Force 或 -f：Codex 自己會拒絕，登記那一行有這個字也一樣。刪不掉（例如唯讀檔）就照實說，不要改用強制"
FORCED = re.compile(r"""("[^"]*"|'[^']*')|(?<=\s)(?:-fo(?:r(?:ce?)?)?(?::\$true)?|--force|-f)(?:\s+|$)|(?<=\s-)(?:([rvi]+)f|f([rvi]+))(?=\s|$)""", re.I)


def plain_delete(text):
    """KI-577: TEXT with the lines that record a yes for a delete naming the delete without force. Codex refuses a forced delete by itself where
    nobody is asked, and any line that has one in it, so the user had said yes and nothing could be done. Only what is printed changes."""
    def plain(match):
        return f"{match[1]} -- {match[2]}{FORCED.sub(lambda m: m[1] or m[2] or m[3] or '', ' ' + match[3]).strip()}"
    return re.sub(r"(?mi)^(.*\bcdx_consent\.py\b.*? grant .*?) -- ((?:\S*[\\/])?(?:rm|del|erase|ri|rd|rmdir|remove-item)(?:\.exe)?\s)(.*)$", plain, text)


def exact(words, cwd, names=()):
    """An action that is these words, in this folder. names: what it deletes. Each has to stand in a message from before the
    user's answer: the list the agent showed him (`--context`) or his own words; he need not type a file name."""
    folder = guard().rule_path(str(cwd), None)
    return {"kind": "codex:" + json.dumps([folder, *words], ensure_ascii=False), "gone": bool(names), "hard": False,
            "folder": str(cwd), "repo": guard().common_dir(str(cwd)), "remote": None, "url": None, "names": list(names),
            "called": {}, "at": {}, "text": " ".join(words)}


def action_of(words, cwd):
    """The action of the words after `--`, as refusal() compares it."""
    words = [str(w) for w in words]
    if not words:
        raise book().NoConsent("-- 後面要寫那個指令")
    try:
        if words[0] == "edit" and len(words) > 1:
            return edit_action([Path(cwd, w) for w in words[1:]], cwd)
        if words[0] == "tool" and len(words) == 3:
            return tool_action(words[1], words[2], cwd)
        if words[0] == "scope" or by_base(words) or re.fullmatch(r"mcp__\S+?__\S+", words[0]) or held_by_base(words, cwd):
            return book().git_action(words, cwd)
        return exact(words, cwd, delete_targets(words, cwd))
    except guard().GitSilent as error:  # KI-383: not known is never a yes, and never `there is none`
        raise book().NoConsent(f"git 沒有回答，所以還查不了（不是沒有同意）：再跑一次同一行。{error}") from None


def edit_action(paths, cwd):
    return in_project(["edit", *sorted({guard().rule_path(str(p), None) for p in paths})], cwd)


def tool_action(name, mark, cwd):
    return in_project(["tool", name, mark], cwd)


def in_project(words, cwd):
    """An action that no folder is part of (a tool, a file by its whole name): the same one anywhere in this working tree. KI-601: it was the folder the
    program itself was started in, so a yes recorded from a subfolder was not found by the hook, which Codex starts in the project folder."""
    top = guard().git_text(str(cwd), "rev-parse", "--show-toplevel") if guard().common_dir(str(cwd)) else None
    return dict(exact(words, top or cwd), folder=str(cwd))


def input_mark(data):
    """An MCP call is approved with its input: another recipient or another text is another call."""
    return "input:" + hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


# ---- 3. the question of the hook ----

def own_script(words):
    """(the script of a plain `python SCRIPT ...` line, the words after it), or (None, [])."""
    at = next((i for i, w in enumerate(words) if w.endswith(".py")), None)
    if at is None or not re.fullmatch(r"(?:python|py)[\d.]*", re.split(r"[\\/]", words[0])[-1].casefold().removesuffix(".exe")):
        return None, []
    if any(w not in ("-I", "-B", "-E", "-s", "-X", "utf8") for w in words[1:at]):
        return None, []
    try:
        return Path(words[at]).resolve(), words[at + 1:]
    except (OSError, ValueError):
        return None, []


def own_command(words):
    """A record or a look with one of OWN_COMMANDS of this very installation, and nothing else on the line."""
    path, rest = own_script(words)
    return path in (HERE / "cdx_consent.py", TOOLS / "consent.py", TOOLS / "request_ledger.py", TOOLS / "pause_ctl.py") \
        and set(rest[:1]) & OWN_COMMANDS[path.name] != set() and "--run" not in words  # --run runs what the table says


def registered(name, cwd):
    """The kind the Director registered for this MCP tool itself (`consent.py tool NAME KIND`), or None. The base guard then holds
    a tool that pays, sends or deletes at every call; one that looks or can be undone is not asked about again."""
    find = getattr(book(), "tool_kind", None)
    try:
        return find(str(cwd), name) if find else None
    except Exception:  # noqa: BLE001 - not known is not registered
        return None


def transcript(call):
    path = call.get("transcript_path")
    if isinstance(path, str) and os.path.isfile(path):
        return path
    found = thread_file(call.get("session_id"))
    return str(found) if found else None


def as_base(call, line):
    """CALL with the one command LINE as the base reads a shell call: what stands on it is looked at too (6.1.0, KI-535: nothing else beside a push)."""
    from cdx_lifecycle import shell_view
    shown = shell_view(dict(call, tool_name="exec_command", tool_input={**(call["tool_input"] if isinstance(call.get("tool_input"), dict) else {}), "command": line}))[0]
    return dict(call, tool_name=shown["tool_name"], tool_input={"command": line})


def refusal(call, words, cwd, note="", once=False):
    """None when the user's words on record cover this action, else why not and the commands to run. once: the grant is used up
    (a message or a payment is sent one time), but not when it is only asked whether it may run (call["look"])."""
    module, source = book(), transcript(call)
    try:
        action = action_of(words, cwd)
    except module.NoConsent as error:
        return f"{error}。{note}"
    except guard().GitSilent as error:
        return f"檢查沒回應（git 沒有回答），還不知道能不能做，不是不准：請再跑一次同一個指令。{error}{note}"
    found, why = module.check(action, dict(call, transcript_path=source, cwd=str(cwd)))
    if found:
        if once and not call.get("look"):
            end(found, cwd)
        return None
    if not source:
        return why
    session = call.get("session_id")
    known = thread_file(session)
    who = f"--session {session}" if known and known.resolve() == Path(source).resolve() else f"--transcript {shlex.quote(source)}"
    tool = f"python -I -X utf8 {shlex.quote((HERE / 'cdx_consent.py').as_posix())}"
    where = f"{who} --cwd {shlex.quote(Path(cwd).as_posix())}"
    start = f"這個動作收不回來（{' '.join(words)}），要先對得到使用者說的話"
    # the base prints its command without the path and the conversation: here a line to copy has both
    why = re.sub(rf"(?<![\w/\"]){re.escape(module.called())} (messages|show|read|grant|status|ready|checked)(?! --(?:session|transcript))",
                 lambda m: f"{tool} {m[1]} {where}", why)
    if why.startswith("使用者在核准之後又說了"):  # agreed before, and there is something to read
        return f"{start}：{why}\n由你執行，不用請使用者多做一步；記完再跑一次原本的動作。{note}"
    if why.startswith("這裡寫不進去"):  # nothing can be recorded here: the steps below would only go round in a circle
        return f"{start}：{why}。{note}"
    if why.startswith("沒有記錄使用者同意這個動作"):  # the steps below say how, with the program of this variant
        why = why.partition("：")[0]
    gone = delete_targets(words, cwd)
    text = (f"{start}：{why}\n"
            "下面由你執行，不用請使用者多做一步：\n"
            f"  1. {tool} messages {where}\n"
            f"  2. 讀懂那則是不是同意這個動作；是，就記下來：{tool} grant {where} --message <編號> -- {shlex.join(words)}\n"
            "  3. 再跑一次原本的動作\n"
            + (f"刪檔時，要刪的每一項都要列在你問使用者的那則訊息裡，用 --context <那則的編號> 帶上（編號沒帶會印出來）。\n{NO_FORCE}。\n" if gone else "") +
            f"他還沒說過，就先在對話裡說明要做什麼、影響哪裡，問他。{note}")
    return plain_delete(text) if gone else text


def end(grant, cwd):
    module = book()
    for each in module.books(module.places(str(cwd))):
        for one in each["grants"]:
            if one["id"] == grant["id"] and one["message"] == grant["message"] and one["action"] == grant["action"]:
                one["state"] = "done"
                module.save(each)


# ---- KI-497: one conversation, one name ----
# A record is filed under the name given with --session. The hook input has the uuid, the base prints the name of the file
# (rollout-<time>-<uuid>): under both, one conversation had two records, and neither saw the other.

LONG_NAME = re.compile(rf"(--(?:session|from|for) )rollout-[\w-]*?-({THREAD.pattern})(?![\w-])")


def thread_of(name):
    """The uuid the hook input has, for the file name of a conversation that exists; anything else is returned as it is."""
    found = ROLLOUT.fullmatch(name) if isinstance(name, str) else None
    return found[1] if found and thread_file(name) else name


# heard.py names the yeses of "other conversations" by the record's name, so one of this conversation under its long name
# comes out as `read --session X --from X`: not another conversation's. The hooks run heard.py in two places, so it is
# taken out of what they say, and the heading with it when nothing else is left.
OWN_YES = re.compile(rf"\n  [^\n]*\n    收回：[^\n]* read --session ({THREAD.pattern}) --from \1 [^\n]*")
NO_YES = re.compile(r"OTHER_YES [^\n]*：\n他這句如果是要收回[^\n]*\n?")


def short_names(text):
    """A line printed for the agent, with the uuid where the base wrote the file name."""
    return NO_YES.sub("", OWN_YES.sub("", LONG_NAME.sub(r"\1\2", text)))


def runs(given):
    """The command lines the base is to run for GIVEN: names brought to the uuid, one line for each record the
    conversation already has (an earlier run filed some under the long name: they stay readable and can be ended)."""
    cut = given.index("--") if "--" in given else len(given)
    options, words = [], given[cut:]
    for one in given[:cut]:
        flag, equals, value = one.partition("=")
        options += [flag, value] if equals and flag in ("--session", "--transcript", "--from", "--for") else [one]
    command = options[0] if options else ""

    def at(flag):
        return options.index(flag) + 1 if flag in options[:-1] else None
    path = Path(options[at("--transcript")]) if at("--transcript") else None
    if path and thread_of(path.stem) != path.stem and thread_file(path.stem).resolve() == path.resolve() \
            and (not at("--session") or thread_of(options[at("--session")]) == thread_of(path.stem)):
        del options[at("--transcript") - 1:at("--transcript") + 1]  # the base takes a file only under its own name
        if not at("--session"):
            options += ["--session", thread_of(path.stem)]
    for i, flag in enumerate(options[:-1]):
        if flag in ("--session", "--from"):
            options[i + 1] = thread_of(options[i + 1])
        elif flag == "--for" and thread_file(options[i + 1]):
            options[i + 1] = thread_file(options[i + 1]).stem  # what the base compares a second conversation by
    session = options[at("--session")] if at("--session") else None
    if session and at("--from") and options[at("--from")] == session:
        del options[at("--from") - 1:at("--from") + 1]  # his own words here, not those of another conversation
    if not session or command in ("judged", "small", "tool") or not THREAD.fullmatch(session):
        return [options + words]
    cwd = options[at("--cwd")] if at("--cwd") else os.getcwd()
    module = book()
    stored = sorted((b["session"] for b in module.books(module.places(cwd)) if thread_of(b["session"]) == session),
                    key=lambda name: name != session)
    lines = []
    for name in stored[:1] if command in ("grant", "messages", "checked") else stored:
        options[at("--session")] = name
        lines.append(options + words)
    return lines or [options + words]


def run(given):
    codes = []
    for line in runs(given):
        out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")  # main() reconfigures stdout
        with redirect_stdout(out):
            codes.append(book().main(line))
        out.flush()
        sys.stdout.write(short_names(out.buffer.getvalue().decode("utf-8")))
        if codes[-1] == 0 and line[0] == "ready":
            break
    return 0 if 0 in codes else codes[0]


if __name__ == "__main__":
    os.environ.pop("CLAUDE_CODE_SESSION_ID", None)  # of another host; here the thread is named with --session
    given = sys.argv[1:]
    options = given[:given.index("--")] if "--" in given else given
    if options[:1] and options[0] in OWN_COMMANDS["consent.py"] and not {"-h", "--help"} & set(options) \
            and not any(o.split("=")[0] in ("--session", "--transcript") for o in options):
        at = options.index("--cwd") + 1 if "--cwd" in options else len(options)
        thread, missing = this_thread(options[at] if at < len(options) else os.getcwd())
        if not thread and options[0] != "tool":  # what a tool does holds for the project: known without a conversation too
            sys.exit(print(f"CONSENT: REFUSED {missing}") or 1)
        given = [options[0], *(["--session", thread] if thread else []), *given[1:]]
    guard().GIT_WAIT = max(guard().GIT_WAIT, 60)  # as in the base consent.py: nobody waits for a hook here
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(run(given))
