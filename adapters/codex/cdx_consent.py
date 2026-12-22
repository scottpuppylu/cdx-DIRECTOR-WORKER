"""What the user said in Codex, and what may be done because of it (5.2.0, KI-372). No list of words that mean yes or no.

Three jobs in one file:
1. The consent_reader of VARIANT.json: spoken(), words_of(), transcript_of() let the base tools (consent.py, heard.py)
   read a Codex rollout (~/.codex/sessions/**/rollout-<time>-<thread>.jsonl).
2. The command the agent runs to record what the user meant. It is the base consent.py with two more kinds of action:

     python -I -X utf8 cdx_consent.py messages --session THREAD
     python -I -X utf8 cdx_consent.py grant --session THREAD --cwd DIR --message ID [--context ID] [--list FILE] -- COMMAND
     python -I -X utf8 cdx_consent.py read | done | status ...          as in the base tool

   Without --session and --transcript it takes the one conversation of this folder that is in use (this_thread).
   COMMAND is a `git push ...` as the base tool takes it, any other single command word for word (a tag, a deploy, a
   delete), `edit FILE...` for the rules files Codex loads, or `tool NAME input:HASH` for an MCP call (the hook prints
   it). A grant covers that command in that folder and nothing else.
3. refusal(): the question cdx_hook.py asks before a step that cannot be called back: None (go on), or why not, with the
   command that records the user's words. The checks are the base ones (consent.check): the message is in the rollout, the
   user sent it, its text is the same, the action is the recorded one, nothing he said since is unread.

Who is the user, in a rollout (facts seen in local files of codex-cli 0.160, 2026-12-22): event_msg item_completed with a
UserMessage item. What the app sent for the user has a client_id, an answer to a question card too. A message with no
client_id was handed in by a program (`codex exec`, a relay): it is shown and has to be read, but no grant can cite it.
Exception: a thread whose session_meta says source "cli" (a person at the terminal; no such file was at hand to look at).
Subagent rollouts hold no UserMessage. The transcript format is not a stable interface (Codex hooks page).
"""

from functools import lru_cache
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent.parent / "tools"
THREAD = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
# a block the app puts in front of what the user typed (its own state, no words of his)
APP_BLOCK = re.compile(r"\s*<in-app-browser-context\b[^>]*>.*?</in-app-browser-context>\s*", re.S)
CALLS = {"function_call": "arguments", "custom_tool_call": "input", "local_shell_call": "action"}
WORTH = (b'"UserMessage"', b'"message"')  # a line with neither is a tool result, a token count or a reasoning step
# the commands a hook asks the agent to run: what was said, and the table of what was asked for. They write records only
OWN_COMMANDS = {"cdx_consent.py": {"messages", "grant", "read", "done", "status"}, "request_ledger.py": {"check", "seen", "init"}}
OWN_COMMANDS["consent.py"] = OWN_COMMANDS["cdx_consent.py"]


# ---- 1. the reader ----

def codex_home():
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()


@lru_cache(maxsize=64)
def _thread_file(home, thread):
    found = [p for top in ("sessions", "archived_sessions") for p in (home / top).glob(f"**/rollout-*-{thread}.jsonl")]
    return max(found, key=lambda p: p.stat().st_mtime, default=None)


def thread_file(thread):
    """The newest rollout of a thread under the Codex home, or None."""
    return _thread_file(codex_home(), thread) if isinstance(thread, str) and THREAD.fullmatch(thread) else None


@lru_cache(maxsize=64)
def meta_of(path):
    """The session_meta of a rollout (its first line), or {}."""
    try:
        with open(path, "rb") as fh:
            entry = json.loads(fh.readline())
        payload = entry.get("payload") if entry.get("type") == "session_meta" else None
    except (OSError, ValueError, AttributeError, TypeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def main_thread(path):
    """False when the rollout says it is a subagent's; None when the file is no rollout."""
    meta = meta_of(str(path)) if path else {}
    return (isinstance(meta.get("source"), str) and meta.get("thread_source", "user") == "user") if meta else None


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
    if not text:
        return None
    sure = bool(item.get("client_id"))
    if not sure:
        found = thread_file(payload.get("thread_id"))
        sure = bool(found) and meta_of(str(found)).get("source") == "cli"
    return {"id": str(item.get("id") or ""), "text": text, "sure": sure, "at": entry.get("timestamp")}


def words_of(entry):
    """What another line says: the assistant's message."""
    if "payload" not in entry:
        return host_reader().words_of(entry)
    payload = entry.get("payload") if entry.get("type") == "response_item" else None
    if not isinstance(payload, dict) or payload.get("type") != "message" or payload.get("role") != "assistant":
        return ""
    return part_text(payload.get("content"))


def transcript_of(session):
    """The rollout of this conversation; a subagent's holds no words of the user."""
    found = thread_file(session)
    return found if found and main_thread(found) else None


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


# ---- the base consent.py, taught where a rollout keeps things ----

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
    """The base module, this copy only. The base looks for the id of a line in `uuid`, for transcripts of one host in one
    folder, and for git commands in tool_use blocks; a rollout has them in other places."""
    module = _load("consent")
    parse, resolve = module.entry_of, module.resolve

    def entry_of(raw):
        if not any(word in raw for word in WORTH):
            return None
        entry = parse(raw)
        payload = entry.get("payload") if entry else None
        if isinstance(payload, dict) and "uuid" not in entry:
            own = payload.get("item") if isinstance(payload.get("item"), dict) else payload
            entry["uuid"] = str(own.get("id") or "")
        return entry

    def same_host(kept, source):
        """Both rollouts in the same Codex home (its sessions/ and archived_sessions/, real places as in the base, KI-380), or
        in one folder."""
        def home(path):
            path = module.real(path)
            return next((p.parent for p in path.parents if p.name in ("sessions", "archived_sessions")), path.parent)
        return home(kept) == home(source)

    def remote_changed(path, offset):
        for _, raw in module.lines_from(path, offset):
            if b"git" not in raw or b'_call"' not in raw:
                continue
            payload = (parse(raw) or {}).get("payload")
            field = CALLS.get(payload.get("type")) if isinstance(payload, dict) else None
            if field:
                value = payload.get(field)
                if guard().REMOTE_EDIT.search(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)):
                    return True
        return False

    module.entry_of, module.same_host, module.remote_changed = entry_of, same_host, remote_changed
    module.git_action, module.resolve = resolve, action_of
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


def delete_targets(words):
    head = re.split(r"[\\/]", words[0])[-1].casefold() if words else ""
    if head not in ("rm", "del", "rmdir", "remove-item"):
        return []
    return [w for w in words[1:] if not w.startswith("-")]


def exact(words, cwd, names=()):
    """An action that is these words, in this folder. names: what it deletes, to be named in what the user read or said."""
    folder = guard().rule_path(str(cwd), None)
    return {"kind": "codex:" + json.dumps([folder, *words], ensure_ascii=False), "gone": bool(names), "hard": False,
            "folder": str(cwd), "repo": guard().common_dir(str(cwd)), "remote": None, "url": None, "names": list(names),
            "called": {n: [re.split(r"[\\/]", n.rstrip("\\/"))[-1]] for n in names}, "at": {}, "text": " ".join(words)}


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
        if by_base(words):
            return book().git_action(words, cwd)
        return exact(words, cwd, delete_targets(words))
    except guard().GitSilent as error:  # KI-383: not known is never a yes, and never `there is none`
        raise book().NoConsent(f"git 沒有回答，所以還查不了（不是沒有同意）：再跑一次同一行。{error}") from None


def edit_action(paths, cwd):
    names = sorted({guard().rule_path(str(p), None) for p in paths})
    return dict(exact(["edit", *names], ""), folder=str(cwd), repo=guard().common_dir(str(cwd)))


def tool_action(name, mark, cwd):
    return dict(exact(["tool", name, mark], ""), folder=str(cwd), repo=guard().common_dir(str(cwd)))


def input_mark(data):
    """An MCP call is approved with its input: another recipient or another text is another call."""
    return "input:" + hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


# ---- 3. the question of the hook ----

OPENS = re.compile(r"\bworktree\b.{0,40}?\badd\b|\bworktree\.py\b.{0,20}?\bopen\b|\bcdxdw\.py\b.*?\bprepare\b", re.S)


def timed_git(folder, *args):
    """git for the base worktree checks, with a limit: a git that does not answer is never `nothing to lose`."""
    try:
        done = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, encoding="utf-8", errors="replace",
                              timeout=10, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as error:
        raise guard().GitSilent(f"git {args[0]}: {type(error).__name__}") from None
    return done.returncode, (done.stdout or done.stderr).strip()


def opened_here(source, name, born):
    """Did a command of this conversation open the worktree folder NAME, just before git made it (BORN, seconds)?"""
    mark = json.dumps(name, ensure_ascii=False)[1:-1].encode("utf-8")
    for _, raw in book().lines_from(source, 0):
        if b'_call"' not in raw or mark not in raw:
            continue
        entry = book().entry_of(raw) or json.loads(raw)
        payload = entry.get("payload")
        field = CALLS.get(payload.get("type")) if isinstance(payload, dict) else None
        value = payload.get(field) if field else None
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        said = guard().when_said(entry.get("timestamp"))
        if value and said and OPENS.search(text) and re.search(rf"(?<![\w.-]){re.escape(name)}(?![\w.-])", text) \
                and -2 <= born - said.timestamp() <= 900:
            return True
    return False


def finished_worktree(call, words, cwd):
    """5.2.0: may `git worktree remove PATH` go without a question? Only for a worktree this conversation opened itself
    whose commits are in the main checkout and which holds no file that would be lost (uncommitted, or ignored by git and
    not made again by a build). All facts from git and the rollout; anything not known is no."""
    source = transcript(call)
    if not source or main_thread(source) is False or call.get("agent_id") or not by_base(words):
        return False
    action, _ = guard().release_action(words)
    if not action or action["kind"] != "worktree":
        return False
    folder = str(cwd)
    for step in action.pop("folders"):
        folder = guard().arg_path(step, folder)
    action["folder"] = folder
    if guard().action_facts(action):
        return False
    tree = _load("worktree")
    tree._git = timed_git
    entries = tree.worktree_entries(folder)
    item = next((e for e in entries[1:] if guard().rule_path(str(e.get("worktree")), None) == action["path"]), None)
    if not item or not item.get("HEAD") or item.get("prunable") or item.get("locked"):
        return False
    path = item["worktree"]
    code, tip = timed_git(entries[0]["worktree"], "rev-parse", "--verify", "HEAD^{commit}")
    if code or timed_git(entries[0]["worktree"], "merge-base", "--is-ancestor", item["HEAD"], tip)[0] \
            or tree.own_commits(path, item["HEAD"]) is not True or tree.uncommitted(path) \
            or _load("check_scope").ignored_left(path) != []:
        return False
    code, log = timed_git(path, "reflog", "show", "--date=unix", "--format=%gd", "HEAD")
    born = re.findall(r"@\{(\d+)\}", log) if code == 0 else []
    return bool(born) and opened_here(source, Path(path).name, int(born[-1]))


def own_command(words):
    """A record or a look with one of OWN_COMMANDS of this very installation, and nothing else on the line."""
    at = next((i for i, w in enumerate(words) if re.split(r"[\\/]", w)[-1] in OWN_COMMANDS), None)
    if at is None or not re.fullmatch(r"(?:python|py)[\d.]*", re.split(r"[\\/]", words[0])[-1].casefold().removesuffix(".exe")):
        return False
    if any(w not in ("-I", "-B", "-E", "-s", "-X", "utf8") for w in words[1:at]):
        return False
    try:
        path = Path(words[at]).resolve()
    except (OSError, ValueError):
        return False
    return path in (HERE / "cdx_consent.py", TOOLS / "consent.py", TOOLS / "request_ledger.py") \
        and set(words[at + 1:at + 2]) & OWN_COMMANDS[path.name] != set() and "--run" not in words  # --run runs what the table says


def transcript(call):
    path = call.get("transcript_path")
    if isinstance(path, str) and os.path.isfile(path):
        return path
    found = thread_file(call.get("session_id"))
    return str(found) if found else None


def refusal(call, words, cwd, note="", once=False):
    """None when the user's words on record cover this action, else why not and the commands to run. once: the grant is used up
    (a message or a payment is sent one time)."""
    module, source = book(), transcript(call)
    try:
        if finished_worktree(call, words, cwd):
            return None
        action = action_of(words, cwd)
    except module.NoConsent as error:
        return f"{error}。{note}"
    except guard().GitSilent as error:
        return f"檢查沒回應（git 沒有回答），還不知道能不能做，不是不准：請再跑一次同一個指令。{error}{note}"
    found, why = module.check(action, dict(call, transcript_path=source, cwd=str(cwd)))
    if found:
        if once:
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
    if why.startswith("使用者在核准之後又說了"):  # agreed before, and there is something to read: one command, with this thread in it
        why = why.replace("用 consent.py status 看", f"用 {tool} messages {where} 看", 1)
        head, _, last = why.rpartition("consent.py read --upto")
        return f"{start}：{head}{tool} read {where} --upto{last}\n由你執行，不用請使用者多做一步；記完再跑一次原本的動作。{note}"
    if why.startswith("沒有記錄使用者同意這個動作"):  # the steps below say how, with the program of this variant
        why = why.partition("：")[0]
    return (f"{start}：{why}\n"
            "下面由你執行，不用請使用者多做一步：\n"
            f"  1. {tool} messages {where}\n"
            f"  2. 讀懂那則是不是同意這個動作；是，就記下來：{tool} grant {where} --message <編號> -- {shlex.join(words)}\n"
            "  3. 再跑一次原本的動作\n"
            f"他還沒說過，就先在對話裡說明要做什麼、影響哪裡，問他。{note}")


def end(grant, cwd):
    module = book()
    for each in module.books(module.places(str(cwd))):
        for one in each["grants"]:
            if one["id"] == grant["id"] and one["message"] == grant["message"] and one["action"] == grant["action"]:
                one["state"] = "done"
                module.save(each)


if __name__ == "__main__":
    os.environ.pop("CLAUDE_CODE_SESSION_ID", None)  # of another host; here the thread is named with --session
    given = sys.argv[1:]
    options = given[:given.index("--")] if "--" in given else given
    if options[:1] and options[0] in OWN_COMMANDS["consent.py"] and not {"-h", "--help"} & set(options) \
            and not any(o.split("=")[0] in ("--session", "--transcript") for o in options):
        at = options.index("--cwd") + 1 if "--cwd" in options else len(options)
        thread, missing = this_thread(options[at] if at < len(options) else os.getcwd())
        if not thread:
            sys.exit(print(f"CONSENT: REFUSED {missing}") or 1)
        given = [options[0], "--session", thread, *given[1:]]
    sys.exit(book().main(given))
