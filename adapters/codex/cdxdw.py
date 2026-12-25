"""Codex entry point for the DW 4.0 adapter."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
from artifacts import check_assets
from cdx_usage import quota_snapshot, usage_report
import cdx_after
import cdx_approval
from cdx_checks import audit_path, check_tool
from cdx_lifecycle import language_line, pre_tool, record_rules, resume_failure, resume_state, stopping
from cdx_review import review_server, review_turn
from cdx_rpc import AppServer, RPCError
from cdx_setup import (EVENTS, configure_worktree, director_config, doctor_command, failure_line, hook_handler, install, path_at, rollback,
                       setup_ready)
from desktop import attach
from runtime import (HERE, ROOT, SHA, Refused, base_common, base_module, checkout, git, primary, require,
                     specification, tool)


def host_binary(value):
    result = value or shutil.which("codex")
    if not result:
        raise Refused("找不到 Codex CLI")
    return result


def hook_entries(server, work, timeout):
    reply = server.call("hooks/list", {"cwds": [str(work)]}, timeout=timeout)
    rows = reply.get("data") if isinstance(reply, dict) else None
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise Refused("宿主沒有回覆這個工作目錄的 Hook 清單")
    row = rows[0]
    entries = row.get("hooks")
    if (Path(row.get("cwd") or ".").resolve() != work or not isinstance(entries, list)
            or any(not isinstance(hook, dict) for hook in entries)):
        raise Refused("宿主的 Hook 清單格式不符")
    return entries


def package_hooks(entries, work, director):
    """Return {event: hook} for the hooks this package installed, checked field by field."""
    source = work / ".codex" / "hooks.json"
    hooks = [hook for hook in entries if Path(hook.get("sourcePath") or ".").resolve() == source]
    found = {}
    for event, matcher in EVENTS.items():
        handler = hook_handler(director, event)
        selected = [hook for hook in hooks if hook.get("statusMessage") == handler["statusMessage"]]
        if len(selected) != 1:
            raise Refused(f"Codex 尚未載入唯一的專案 Hook：{event}。請檢查宿主及專案設定")
        hook = selected[0]
        if (hook.get("eventName") != event[0].lower() + event[1:] or hook.get("matcher") != matcher
                or hook.get("handlerType") != "command" or hook.get("command") != handler["command"]
                or hook.get("timeoutSec") != handler["timeout"] or hook.get("async") is not False):
            raise Refused(f"Codex 載入的專案 Hook 定義不符：{event}")
        if hook.get("enabled") is not True:
            raise Refused(f"Codex 宿主已停用專案 Hook：{event}")
        found[event] = hook
    return found


def pending_hooks(server, work, director, timeout):
    pending = []
    for event, hook in package_hooks(hook_entries(server, work, timeout), work, director).items():
        status = hook.get("trustStatus")
        if status in ("untrusted", "modified"):
            pending.append(event)
        elif status != "trusted":
            raise Refused(f"Codex 未提供可確認的信任狀態：{event}")
    return pending


def backup_config(target):
    data = target.read_bytes()
    stamp = time.strftime("%Y%m%d-%H%M%S") + f"-{time.time_ns() // 1000 % 1000000:06d}"
    backup = target.with_name(f"{target.name}.cdxdw-trust-{stamp}.bak")
    with open(backup, "xb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    if backup.read_bytes() != data:
        raise Refused("設定檔備份與原檔不符")
    return backup


def user_layer(reply):
    layers = reply.get("layers") if isinstance(reply, dict) else None
    users = [layer for layer in layers or () if isinstance(layer, dict) and isinstance(layer.get("name"), dict)
             and layer["name"].get("type") == "user" and layer["name"].get("profile") is None]
    if len(users) != 1 or not isinstance(users[0]["name"].get("file"), str) or not isinstance(
            users[0].get("version"), str):
        raise Refused("宿主沒有回覆唯一的使用者層設定檔")
    target = Path(users[0]["name"]["file"])
    if not target.is_file():
        raise Refused("使用者層設定檔不存在，無法先備份")
    return target, users[0]["version"]


def trust_hooks(work, director, executable, timeout=15):
    """Trust only this package's own project hooks; never touch any other hook."""
    executable = host_binary(executable)
    with AppServer(executable, work) as server:
        entries = hook_entries(server, work, timeout)
        source = work / ".codex" / "hooks.json"
        if not any(Path(hook.get("sourcePath") or ".").resolve() == source for hook in entries):
            raise Refused("Codex 沒有載入本專案的 Hook（這個專案資料夾可能還沒在 Codex 設為信任）")
        ours = package_hooks(entries, work, director)
        chosen = {id(hook) for hook in ours.values()}
        for hook in entries:
            if id(hook) not in chosen:
                print(f"CDX_HOOK_TRUST: UNTOUCHED key={hook.get('key')} source={hook.get('source')} "
                      f"status={hook.get('trustStatus')}", flush=True)
        edits = {}
        for event, hook in ours.items():
            key, digest, status = hook.get("key"), hook.get("currentHash"), hook.get("trustStatus")
            if (hook.get("source") != "project" or hook.get("isManaged") is not False or hook.get("pluginId")
                    or not isinstance(key, str) or not isinstance(digest, str) or not digest
                    or not key.startswith(str(hook.get("sourcePath")) + ":")):
                raise Refused(f"Hook 來源無法確認是本套件安裝的：{event}")
            if status == "modified":
                raise Refused(f"本套件的 Hook 是 modified（信任後被改過），不自動信任：{event}")
            if status == "untrusted":
                edits[key] = {"trusted_hash": digest}
            elif status != "trusted":
                raise Refused(f"Codex 未提供可確認的信任狀態：{event}")
        backup = None
        if edits:
            target, version = user_layer(server.call("config/read", {"includeLayers": True, "cwd": str(work)},
                                                     timeout=timeout))
            backup = backup_config(target)
            reply = server.call("config/batchWrite", {
                "edits": [{"keyPath": "hooks.state", "mergeStrategy": "upsert", "value": edits}],
                "expectedVersion": version, "reloadUserConfig": True}, timeout=timeout)
            if (not isinstance(reply, dict) or reply.get("status") != "ok"
                    or Path(str(reply.get("filePath") or ".")).resolve() != target.resolve()):
                raise Refused("宿主沒有確認信任已寫入使用者層設定")
    # A fresh host must read the same trust back from disk.
    with AppServer(executable, work) as server:
        again = package_hooks(hook_entries(server, work, timeout), work, director)
        for event, hook in ours.items():
            if (again[event].get("trustStatus") != "trusted" or again[event].get("key") != hook.get("key")
                    or again[event].get("currentHash") != hook.get("currentHash")):
                raise Refused(f"重新開啟宿主後 Hook 仍未信任：{event}")
    return len(edits), backup


def trust_failure(error):
    if isinstance(error, RPCError) and error.code == -32601:
        return "這版 Codex 不支援自動信任所需的介面"
    return str(error) or type(error).__name__


def live_hooks(work, director, executable, wait=0, label="CDX_DOCTOR"):
    requested = False
    with AppServer(host_binary(executable), work) as server:
        deadline = time.monotonic() + wait
        while True:
            remaining = deadline - time.monotonic()
            if requested and remaining <= 0:
                break
            pending = pending_hooks(server, work, director, min(10, max(1, remaining)) if wait else 10)
            if not pending:
                return True
            if not requested:
                print(f"{label}: HOOKS_UNTRUSTED source={work / '.codex' / 'hooks.json'} "
                      f"events={','.join(pending)}", flush=True)
                print(f"自動重查命令（由總監執行）：{doctor_command(work, director)}", flush=True)
                requested = True
            if not wait:
                break
            time.sleep(min(3, max(0, deadline - time.monotonic())))
    print(f"{label}: NOT_TRUSTED")
    return False


def hook_wait(value):
    seconds = int(value)
    if not 0 <= seconds <= 300:
        raise argparse.ArgumentTypeError("用 0 到 300 秒")
    return seconds


def prepare(repo, director, args):
    specification(director)
    argv = ["open", repo, "--order", args.order, "--base", args.base, "--brief", director / "BRIEF.md"]
    for flag, value in (("--branch", args.branch), ("--root", args.root)):
        if value is not None:
            argv.extend((flag, value))
    output = require(tool("worktree", *argv), "開工作樹")
    # 5.0.0 KI-094 sync: the folder is the one the base opened (default <repo name>-wt beside the project, an old
    # ../wt that already holds this repo's worktrees, a relative --root from the project), read from its line
    opened = re.search(r"^WORKER_WORKTREE: (.+?) branch=", output, re.M)
    if not opened or "隔離 worktree" not in output:
        raise Refused("基板未確認工作樹已建立")
    configure_worktree(checkout(Path(opened.group(1))), director)
    print(output)


def dispatch(repo, director, name):
    if name.name != str(name) or name.suffix.lower() != ".md":
        raise Refused("指定 DIRECTOR/orders 裡的工單檔名")
    order = path_at(director, "orders", name.name)
    specification(director)
    status = require(tool("gate_check", "--order", order, "--repo", repo, "--config", director / "director_work.json"),
                     "工單關卡")
    if not any(line.split(maxsplit=2)[:2] == ["OK", "order"] for line in status.splitlines()):
        raise Refused("工單關卡沒有通過結論")
    output = require(tool("gate_check", "--hash", order), "派工指紋")
    if not any(line.lstrip().startswith("DISPATCH ") for line in output.splitlines()):
        raise Refused("派工指紋沒有回傳 DISPATCH 行")
    looked = same_work(repo, director, order)
    print(language_line(director))
    print(output)
    print(looked)


def same_work(repo, director, order):
    """KI-405: the base dispatch_check.py on this order: is the work already going on or done, does the order say what
    exists already. Its reminders are printed for the agent; only what the base stops with exit 1 stops the dispatch."""
    title = next((line[2:] for line in order.read_text(encoding="utf-8-sig").splitlines() if line.startswith("# ")), "")
    title = title.replace(order.stem, "").strip(" ：:-—")
    try:
        result = tool("dispatch_check", "--order", order, *(["--dup", title, "--resume", director / "RESUME_STATE.md", "--repo", repo] if title else []),
                      "--config", director / "director_work.json")
    except subprocess.TimeoutExpired:
        return "DISPATCH_CHECK: NOT_CHECKED 檢查沒回應（電腦太忙）；有沒有重複派工沒查到，請再跑一次 dispatch"
    said = result.stdout.strip()
    if result.returncode == 1:
        raise Refused(f"派工檢查：{said[-1200:]}")
    if result.returncode != 0:
        return f"DISPATCH_CHECK: NOT_CHECKED 有沒有重複派工沒查成：{(said or result.stderr.strip())[-600:]}"
    return said if title else said + "\nDUP_CHECK: NOT_CHECKED 工單第一行標題沒有寫是什麼工作，沒辦法比對有沒有重複"


def quota(work, director, args):
    config = director / "director_work.json"
    try:
        with AppServer(host_binary(args.codex), work,
                       overrides=("features.apps=false", "features.plugins=false")) as server:
            snapshot = quota_snapshot(server.call("account/rateLimits/read", {}, timeout=12))
    except (OSError, ValueError, KeyError, RuntimeError):
        snapshot = quota_snapshot(None)
    payload = json.dumps(snapshot)
    if args.write or args.wake:
        print(require(tool("usage_line", "record", "--config", config, input_text=payload), "額度紀錄"))
    failed = resume_failure(director)  # KI-405: without hooks this is where a new conversation hears of it
    if failed:
        print("CDX_RESUME: FAILED " + failed)
    result = tool("usage_line", "check", "--stdin", "--config", config, input_text=payload)
    if result.returncode not in (0, 1):
        raise Refused("額度檢查未完成")
    print(result.stdout.strip())
    if args.wake:
        wake = require(tool("stop_gate", "wake", "--from-usage", "--write", "--config", config), "喚醒紀錄")
        print(wake)
        if args.resume:  # KI-025: the CLI continues by itself at the earliest wake time
            times = sorted(WAKE_TIME.findall(wake), key=moment)
            if not times:
                raise Refused("喚醒紀錄沒有 WAKE_AT，排不了自動續接")
            schedule_resume(work, director, times[0], args.session, executable=args.codex)
    else:
        for name, key in (("5h", "five_hour"), ("week", "seven_day")):
            reset = snapshot["rate_limits"].get(key, {}).get("resets_at", "UNKNOWN")
            print(require(tool("stop_gate", "wake", "--window", name, "--reset", reset, "--config", config), "重置時間"))
    return result.returncode


RESUME_TEXT = "繼續：先讀 DIRECTOR/INDEX.md 和 DIRECTOR/RESUME_STATE.md，照紀錄接著做還沒完成的工作。"
WAKE_TIME = re.compile(r"^\s*(?:[-*]\s+)?WAKE_AT:\s*(\S+)", re.M)
DETACHED = 0x00000008 | 0x00000200  # Windows DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP


def moment(text):
    """An ISO time as an aware datetime, or a Refused. 5.0.0 (KI-100 sync): read by the base _runtime.parse_iso like
    every other DW tool: Z or an offset, 1-9 fraction digits on every supported Python, no zone = UTC."""
    value = base_module("_runtime").parse_iso(text)
    if value is None:
        raise Refused(f"看不懂的時間：{text}")
    return value


def resume_command(executable, session, prompt):
    """5.0.0 KI-025: Codex's own non-interactive continuation of the same conversation (the last one of this folder
    when no session id is known)."""
    return [host_binary(executable), "exec", "resume", *([session] if session else ["--last"]), prompt]


def schedule_resume(work, director, at, session=None, prompt=RESUME_TEXT, executable=None):
    """KI-025: after the CLI conversation stops, nobody types `codex resume`. A detached waiter of this adapter
    (its own process group, no system scheduler, nothing installed) sleeps until `at` and then runs
    `codex exec resume`. A newer schedule replaces the older one: the older waiter sees another pid in the record and
    ends without running anything, so no process is killed."""
    moment(at)
    state = resume_state(director)
    state.parent.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()), "--repo", str(work),
               "resume", "--not-before", at, "--prompt", prompt]
    command += ["--session", session] if session else []
    command += ["--codex", executable] if executable else []
    options = {"cwd": work, "stdin": subprocess.DEVNULL, "close_fds": True}
    if os.name == "nt":
        options["creationflags"] = DETACHED
    else:
        options["start_new_session"] = True
    with (state.parent / "codex-resume.log").open("ab") as log:
        log.write(f"CDX_RESUME: SCHEDULED at={at}\n".encode())
        log.flush()
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, **options)
    record = {"pid": process.pid, "at": at, "session": session or "--last", "scheduled": now_text()}
    base_common().write_bytes_atomic(state, json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8"))
    print(f"CDX_RESUME: SCHEDULED at={at} pid={process.pid} session={record['session']}")
    return 0


def now_text():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def run_resume(work, director, args):
    """The waiter (--not-before) or a run now: `codex exec resume` in this folder."""
    if args.not_before:
        delay = (moment(args.not_before) - datetime.now(timezone.utc)).total_seconds()
        if delay > 0:
            time.sleep(delay)
        try:
            owner = json.loads(resume_state(director).read_text(encoding="utf-8")).get("pid")
        except (OSError, ValueError, AttributeError):
            owner = None
        if owner != os.getpid():
            print(f"CDX_RESUME: SUPERSEDED pid={os.getpid()}")
            return 0
    command = resume_command(args.codex, args.session, args.prompt)
    print(f"CDX_RESUME: RUN {now_text()} session={args.session or '--last'}", flush=True)
    result = subprocess.run(command, cwd=work, stdin=subprocess.DEVNULL)
    print(f"CDX_RESUME: DONE exit={result.returncode} pid={os.getpid()}")
    return 0 if result.returncode == 0 else 2


def codex_home():
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def newest_rollout(work, limit=200):
    """(path, session id) of the newest main-thread rollout whose session started in WORK, or None. Read only."""
    try:
        files = sorted((codex_home() / "sessions").rglob("rollout-*.jsonl"), key=lambda path: path.stat().st_mtime,
                       reverse=True)[:limit]
    except OSError:
        return None
    for path in files:
        try:
            with path.open("rb") as handle:
                meta = json.loads(handle.readline())
            payload = meta["payload"]
            if (meta.get("type") == "session_meta" and isinstance(payload.get("source"), str)
                    and payload.get("thread_source", "user") == "user" and Path(payload["cwd"]).resolve() == work):
                return path, payload.get("id")
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return None


def approve_from_chat(work, director, args):
    """5.0.0 KI-023, tool route (no hooks): the same approval the hook makes, from the user's messages in this
    conversation's rollout. The agent runs it after the user confirmed in the chat; nobody pastes a command."""
    found = (args.transcript, args.session) if args.transcript else newest_rollout(work)
    if not found:
        raise Refused("找不到這個專案的 Codex 對話紀錄（rollout）；用 --transcript 指定")
    path, session = found
    passed, text = cdx_approval.approve({"session_id": args.session or session, "transcript_path": str(path)},
                                        director, args.read, args.quote)
    print(text)
    return 0 if passed else 2


def manual_check(work, director, action):
    call = json.loads(sys.stdin.buffer.read())  # bytes: json knows a byte order mark
    if not isinstance(call, dict) or not isinstance(call.get("session_id"), str) or not call["session_id"]:
        raise Refused("需要帶 session_id 的 Codex 檢查輸入")
    call.update(cwd=str(work), look=True)  # only asked here: the yes stays for the call itself
    if action == "check-tool":
        if not isinstance(call.get("tool_name"), str) or not isinstance(call.get("tool_input"), dict):
            raise Refused("需要工具名稱和輸入")
        blocked, note = pre_tool(call, director)
        if not blocked:  # 5.0.0 KI-022: the same command list, paths and spec gate as the hook
            decision = check_tool(call, director, work).get("hookSpecificOutput", {})
            blocked = decision.get("permissionDecisionReason", "") if decision.get("permissionDecision") == "deny" else ""
    else:
        if not isinstance(call.get("last_assistant_message"), str):
            raise Refused("收工檢查需要最後回覆")
        blocked, note = stopping(call, director)
    if note:
        print(note)
    if blocked:
        print(blocked, file=sys.stderr)
        return 2
    return 0


def review_sandbox(server, work):
    if os.name == "nt" and server.call("windowsSandbox/readiness", {}).get("status") != "ready":
        raise Refused("Windows 沙箱尚未就緒")
    probe = work / ".cdxdw-review-probe"
    code = "from pathlib import Path; import sys; Path(sys.argv[1]).write_text('probe')"
    command = [sys.executable, "-I", "-c", code, str(probe)]
    control = server.call("command/exec", {"cwd": str(work), "command": command, "timeoutMs": 10000,
                          "sandboxPolicy": {"type": "workspaceWrite", "writableRoots": [str(work)],
                                            "networkAccess": False}})
    if type(control.get("exitCode")) is not int or control["exitCode"] != 0 or not probe.is_file():
        raise Refused("唯讀探針的正對照未成功")
    probe.unlink()
    result = server.call("command/exec", {"cwd": str(work), "command": command, "timeoutMs": 10000,
                         "sandboxPolicy": {"type": "readOnly", "networkAccess": False}})
    if type(result.get("exitCode")) is not int or result["exitCode"] == 0 or probe.exists():
        raise Refused("未證實唯讀沙箱會擋實際寫入")


def review(repo, director, args):
    specification(director)
    if not (SHA.fullmatch(args.base) and SHA.fullmatch(args.candidate) and args.base != args.candidate):
        raise Refused("使用互不相同的完整 base 與候選 SHA")
    if git(repo, "merge-base", args.base, args.candidate) != args.base:
        raise Refused("候選不在指定 base 之後")
    record = {"base": args.base, "candidate": args.candidate, "state": "PREVIEW"}
    if not args.run:
        print(json.dumps(record))
        return
    executable = host_binary(args.codex)
    receipt = path_at(director, "codex-reviews", f"{uuid.uuid4()}.json")
    with tempfile.TemporaryDirectory(prefix="dw-codex-review-") as directory:
        root = Path(directory).resolve()
        work = root / "candidate"
        work.mkdir()
        git(work, "init", "--template=")
        git(work, "config", "core.hooksPath", str(root / "no-hooks"))
        git(work, "fetch", "--no-tags", "--", repo, args.candidate)
        git(work, "checkout", "--detach", args.candidate)
        events = []
        record["state"] = "RUNNING"
        save = lambda: base_common().write_json_atomic(receipt, record)
        save()
        try:
            with review_server(executable, work, events.append) as server:
                review_sandbox(server, work)
                review_turn(server, work, args.base, args.timeout, record, save, events, args.model)
            if git(work, "status", "--porcelain", "--untracked-files=all") or git(work, "rev-parse", "HEAD") != args.candidate:
                raise Refused("審查後工作樹與原候選不符")
            if record.get("native_status") != "completed" or not record.get("review"):
                raise Refused("原生審查沒有完成結果")
            record["state"] = "RECORDED"
        finally:
            if record["state"] == "RUNNING":
                record["state"] = "UNKNOWN"
            save()
    print(json.dumps(dict(record, receipt=str(receipt)), ensure_ascii=False))


def release_check(repo, director, args):
    frozen = json.loads((HERE / "BASE_SYNC.json").read_text(encoding="utf-8"))["base_commit"]
    base = args.base.resolve()
    if git(base, "rev-parse", "HEAD") != frozen or git(base, "status", "--porcelain"):
        raise Refused("使用乾淨且符合 BASE_SYNC.json 的凍結基板")
    require(tool("base_sync_check", "--base", base, "--variant", repo, "--registry", HERE / "BASE_SYNC.json"),
            "基板同步", "BASE_SYNC: PASS")
    if not SHA.fullmatch(args.candidate) or git(repo, "rev-parse", "HEAD") != args.candidate:
        raise Refused("準備公告的 SHA 要等於目前 HEAD")
    if git(repo, "status", "--porcelain", "--untracked-files=all"):
        raise Refused("發版工作樹必須乾淨")
    require(tool("readme_check", "--repo", repo, "--rev", args.candidate),
            "README 檢查", "README_CHECK: PASS")
    if (director / "BRIEF.md").is_file():
        specification(director)
        require(tool("delivery", "check", "--repo", repo, "--director", director, "--delivered", args.candidate),
                "交付證據", "DELIVERY_CHECK: PASS")
    require(tool("privacy_scan", "--repo", repo, "--rev", args.candidate), "隱私掃描", "PRIVACY_SCAN: CLEAN")
    print(f"CDX_RELEASE_CHECK: PASS candidate={args.candidate}")


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    actions = parser.add_subparsers(dest="action", required=True)
    setup = actions.add_parser("install")
    setup.add_argument("--mode", choices=("general", "beginner"))
    setup.add_argument("--hooks", choices=("on", "off"))
    setup.add_argument("--execute", action="store_true")
    onboarding = actions.add_parser("onboard")
    onboarding.add_argument("--execute", action="store_true")
    onboarding.add_argument("--hooks", choices=("on", "off"), default="on")
    onboarding.add_argument("--wait", type=hook_wait, default=0,
                            help="只用於 --no-auto-trust：先查宿主是否已信任 Hook 的秒數，查不到就改用工具閘門")
    onboarding.add_argument("--no-auto-trust", action="store_true",
                            help="不代寫 Hook 信任；本套件的 Hook 沒被信任時改用工具閘門，不等任何人操作")
    onboarding.add_argument("--codex")
    back = actions.add_parser("rollback", help="back to the version before (a dry run without --execute)")
    back.add_argument("--to", type=Path, help="the DIRECTOR folder (the line an upgrade prints has it); else --repo")
    back.add_argument("--version")
    back.add_argument("--rules", type=Path)
    back.add_argument("--execute", action="store_true")
    stations = actions.add_parser("dw", help="tools/dw.py for this project: start, dispatch, accept, pretest, wrap, health")
    stations.add_argument("words", nargs=argparse.REMAINDER)
    doctor = actions.add_parser("doctor")
    doctor.add_argument("--live", action="store_true")
    doctor.add_argument("--codex")
    actions.add_parser("spec-check")
    actions.add_parser("check-tool")
    actions.add_parser("check-stop")
    rules = actions.add_parser("rules-loaded")
    rules.add_argument("--session", required=True)
    rules.add_argument("--agent")
    worker = actions.add_parser("prepare")
    worker.add_argument("--order", required=True)
    worker.add_argument("--base", default="HEAD")
    worker.add_argument("--branch")
    worker.add_argument("--root", type=Path)
    actions.add_parser("dispatch").add_argument("order", type=Path)
    handoff = actions.add_parser("attach")
    handoff.add_argument("--worktree", required=True, type=Path)
    handoff.add_argument("--candidate", required=True)
    handoff.add_argument("--chat")
    handoff.add_argument("--codex")
    native = actions.add_parser("native-review")
    native.add_argument("--base", required=True)
    native.add_argument("--candidate", required=True)
    native.add_argument("--codex")
    native.add_argument("--model")
    native.add_argument("--timeout", type=int, default=900)
    native.add_argument("--run", action="store_true")
    usage = actions.add_parser("usage")
    usage.add_argument("events", type=Path)
    usage.add_argument("--format", choices=("exec", "app-server"), default="exec")
    rates = actions.add_parser("quota")
    rates.add_argument("--codex")
    rates.add_argument("--write", action="store_true", help="儲存快照，供用量關卡查閱")
    rates.add_argument("--wake", action="store_true", help="儲存快照與下一次查核時間")
    rates.add_argument("--resume", action="store_true",
                       help="CLI 用：到最早的 WAKE_AT 自動跑 codex exec resume 接回同一對話（和 --wake 一起用）")
    rates.add_argument("--session", help="要接回的對話 ID；不給就接這個資料夾最近的對話")
    approving = actions.add_parser("approve")
    approving.add_argument("--transcript", type=Path, help="Codex 對話紀錄（rollout）；不給就找這個專案最新的主對話")
    approving.add_argument("--session")
    approving.add_argument("--read", metavar="N", type=int, help="READ_FIRST 印的編號：使用者說的話都讀過了，確定是核准")
    approving.add_argument("--quote", metavar="WORDS", help="總監照使用者說的話更新了初衷卡（版次 +1）：依據他說的哪一句，原文照抄；第一版、拿掉必要項目不能用")
    resuming = actions.add_parser("resume")
    resuming.add_argument("--at", help="排到這個時間（ISO）自動接回；不給就馬上接")
    resuming.add_argument("--not-before", help=argparse.SUPPRESS)
    resuming.add_argument("--session")
    resuming.add_argument("--prompt", default=RESUME_TEXT)
    resuming.add_argument("--codex")
    assets = actions.add_parser("asset-check")
    assets.add_argument("--candidate", required=True)
    assets.add_argument("--root", required=True, type=Path)
    assets.add_argument("--asset", nargs=2, metavar=("DELIVERY_PATH", "ASSET_NAME"), action="append", required=True)
    release = actions.add_parser("release-check")
    release.add_argument("--base", required=True, type=Path)
    release.add_argument("--candidate", required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "usage":
            print(json.dumps(usage_report(args.events, args.format), ensure_ascii=False))
            return 0
        if getattr(args, "to", None):
            if args.to.resolve().name != "DIRECTOR":
                raise Refused(f"--to 要指到專案的 DIRECTOR 資料夾：{args.to}")
            args.repo = args.to.resolve().parent
        work = checkout(args.repo)
        if args.action == "release-check" and work != ROOT:
            raise Refused("請從 Codex 規則包的正確 checkout 執行發版檢查")
        repo = work if args.action == "release-check" and work == ROOT else primary(work)
        director = path_at(repo, "DIRECTOR")
        if args.action in ("install", "onboard"):
            if work != repo:
                raise Refused("在主要工作目錄安裝，再到隔離工作樹交接")
            if args.action == "onboard":
                enabled = args.hooks == "on"
                install(repo, director, "beginner", args.execute, hooks=enabled, configure_host=enabled, codex=args.codex)
                if args.execute:
                    if setup_ready(work, director) and not args.no_auto_trust:
                        try:
                            count, backup = trust_hooks(work, director, args.codex)
                        except (OSError, ValueError, RuntimeError, KeyError, TypeError,
                                subprocess.SubprocessError) as error:
                            print(f"CDX_HOOK_TRUST: FAILED reason={trust_failure(error)}", flush=True)
                            print("CDX_HOOK_TRUST: FALLBACK hooks=off (改用工具閘門)", flush=True)
                            install(repo, director, "beginner", True, hooks=False)
                            if setup_ready(work, director):
                                raise Refused("改用工具閘門後仍是 Hook 設定")
                            print("CDX_ONBOARD: READY gate=tools (auto-trust unavailable; local setup verified)")
                            return 0
                        print(f"CDX_HOOK_TRUST: TRUSTED n={count} backup={backup or 'none'}")
                        print("CDX_ONBOARD: READY hooks=on (host trust confirmed)")
                    elif setup_ready(work, director):
                        # 5.0.0 KI-026: untrusted hooks are not a step for the user; the tool gates take over.
                        try:
                            trusted = live_hooks(work, director, args.codex, args.wait, "CDX_ONBOARD")
                        except (OSError, ValueError, RuntimeError, KeyError, TypeError,
                                subprocess.SubprocessError) as error:
                            print(f"CDX_HOOK_TRUST: UNKNOWN reason={trust_failure(error)}", flush=True)
                            trusted = False
                        if not trusted:
                            print("CDX_HOOK_TRUST: FALLBACK hooks=off (改用工具閘門)", flush=True)
                            install(repo, director, "beginner", True, hooks=False)
                            if setup_ready(work, director):
                                raise Refused("改用工具閘門後仍是 Hook 設定")
                            print("CDX_ONBOARD: READY gate=tools (hooks not trusted; local setup verified)")
                            return 0
                        print("CDX_ONBOARD: READY hooks=on (host trust confirmed)")
                    else:
                        print("CDX_ONBOARD: READY gate=tools (local setup verified)")
            else:
                install(repo, director, args.mode, args.execute,
                        hooks=None if args.hooks is None else args.hooks == "on")
        elif args.action == "rollback":
            rollback(repo, director, args.version, args.rules, args.execute)
        elif args.action == "dw":
            chosen = (director_config(director) or {}).get("audit_log")
            return cdx_after.run_dw(args.words, work, audit_path(work, director) if chosen else None)
        elif args.action == "doctor":
            if not setup_ready(work, director):
                print("CDX_DOCTOR: PASS hooks=off (tool gates)")
            elif args.live:
                if not live_hooks(work, director, args.codex):
                    return 3
                print(failure_line(work, director, args.codex))
                print("CDX_DOCTOR: PASS hooks=on (host trust confirmed)")
            else:
                print(failure_line(work, director, args.codex))
                print("CDX_DOCTOR: CONFIGURED hooks=on (host trust untested)")
        elif args.action == "spec-check":
            print(specification(director))
        elif args.action == "quota":
            if args.resume and not args.wake:
                raise Refused("--resume 要和 --wake 一起用")
            return quota(work, director, args)
        elif args.action == "approve":
            return approve_from_chat(work, director, args)
        elif args.action == "resume":
            if args.at:
                return schedule_resume(work, director, args.at, args.session, args.prompt, args.codex)
            return run_resume(work, director, args)
        elif args.action in ("check-tool", "check-stop"):
            return manual_check(work, director, args.action)
        elif args.action == "rules-loaded":
            if not (repo / "AGENTS.md").is_file():
                raise Refused("找不到專案 AGENTS.md")
            if not record_rules(director, args.session, args.agent, read=True, strict=True):
                raise Refused("尚未設定 runtime.rules_load.log")
            if not record_rules(director, args.session, args.agent, strict=True):
                raise Refused("尚未設定 runtime.rules_load.sessions_log")
            print("CDX_RULES: RECORDED")
        elif args.action == "prepare":
            prepare(repo, director, args)
        elif args.action == "dispatch":
            dispatch(repo, director, args.order)
        elif args.action == "attach":
            print(json.dumps(attach(repo, director, args.worktree, args.candidate, args.chat, args.codex),
                             ensure_ascii=False))
        elif args.action == "asset-check":
            specification(director)
            if not SHA.fullmatch(args.candidate) or git(work, "rev-parse", "HEAD") != args.candidate:
                raise Refused("資產候選要等於交付工作樹的完整 HEAD")
            found = check_assets(work, director, args.candidate, args.root, args.asset)
            print(f"CDX_ASSET_CHECK: PASS candidate={args.candidate} assets={len(found)}")
        elif args.action == "native-review":
            review(repo, director, args)
        else:
            release_check(repo, director, args)
        return 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(f"CDX: FAIL {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
