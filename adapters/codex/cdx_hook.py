"""The file Codex starts for each of its events. The checks are in cdx_checks.py.

Codex lets a call through when a hook dies or takes longer than its limit, so this file stays small and needs only Python's
own library: when the checks cannot be loaded, end without an answer or do not end, it answers in their place (KI-419,
KI-432). What it cannot answer for is damage to itself."""

from functools import lru_cache
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import threading

HERE = Path(__file__).resolve().parent
# Seconds from when the system made this process, half of what Codex waits (cdx_setup.HOOK_TIMEOUT). KI-556: it was 34 from the first line of Python on;
# on a busy PC that line came late, and Codex had ended the hook before.
LIMIT = 20


def show(result):
    sys.stdout.buffer.write((json.dumps(result, ensure_ascii=False) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()


def call_of(raw):
    try:
        call = json.loads(raw)  # bytes: json knows a byte order mark and UTF-16
    except ValueError:
        return {}
    return call if isinstance(call, dict) else {}


@lru_cache(maxsize=1)
def base_starter():
    """tools/safe_hook_guard.py of the base."""
    path = HERE.parents[1] / "tools" / "safe_hook_guard.py"
    spec = importlib.util.spec_from_file_location("dw_safe_hook_guard", path)
    base = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(base)
    return base


def started():
    """Seconds since the system made this process, which was made for this one call; 0 when that is not known."""
    try:
        return base_starter().under_way()
    except Exception:  # noqa: BLE001 - the tools of an older version, after a rollback, or a damaged file: counted from now
        return 0


def small_check(call):
    """May it run while nothing can be checked? The base says (safe_hook_guard.py): reading, saving progress, repairing."""
    base = base_starter()
    given = call.get("tool_input") if isinstance(call.get("tool_input"), dict) else {}
    if call.get("tool_name") in ("Bash", "exec_command", "shell_command"):
        command, kind = given.get("command", given.get("cmd")), "PowerShell" if os.name == "nt" else "Bash"
        return base.small_check(dict(call, tool_name=kind, tool_input={"command": command}))
    return call.get("tool_name") in ("update_plan", "request_user_input") or base.small_check(call)


def unchecked(call, rule, said, way):
    """Nothing could be checked: what small_check() names goes on with a word about it, everything else waits."""
    if call.get("hook_event_name", "PreToolUse") != "PreToolUse":
        return {"systemMessage": f"[{rule}] {said}：{way}"}
    try:
        fine = small_check(call)
    except Exception:  # noqa: BLE001 - nothing can be checked: the call waits
        fine = False
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", **(
        {"additionalContext": f"[{rule}] {said}：{way}"} if fine else
        {"permissionDecision": "deny", "permissionDecisionReason": f"[{rule}] {said}。Allowed: {way}"})}}


def broken(call, error):
    """A file of this package is damaged (cut off while it was copied, edited by hand)."""
    return unchecked(call, "CDX_BROKEN", f"cdxdw 的檢查壞了（{type(error).__name__}: {str(error)[:160]}）",
                     "由總監從 DW 規則包重跑 cdxdw.py --repo <專案> install --execute 修好，再照原樣做一次；讀檔、git add、git commit、寫 RESUME_STATE.md 照常")


def late(call):
    """The time is over. What was judged already stays judged (KI-556, as in the base): only the reminders were still being looked for, so the call goes
    on with a line about it, or is stopped with its own reason. Nothing judged yet: it is not let through unseen."""
    judged = getattr(sys.modules.get("cdx_checks"), "JUDGED", {}).get("result")
    if judged is not None:
        given = judged.get("hookSpecificOutput") or {}
        if given.get("permissionDecision") == "deny" or call.get("hook_event_name", "PreToolUse") != "PreToolUse":
            return judged
        text = "\n".join(filter(None, (given.get("additionalContext"), "cdxdw [REMINDERS_LATE]：電腦忙，這個動作檢查過了、可以做；上一步之後的提醒沒來得及看")))
        return dict(judged, hookSpecificOutput={"hookEventName": "PreToolUse", **given, "additionalContext": text})
    return unchecked(call, "HOOK_BUSY", f"cdxdw 的檢查 {LIMIT} 秒沒有做完：電腦忙，再跑一次。這不是不准",
                     "照原樣再跑一次；一直這樣就請總監跑 cdxdw.py doctor")


def record(call, result):
    """The stop goes into the action log as HOOK_BUSY, the name the base counts them under (doctor.py --block-overrides: more than one call in a thousand
    is a thing to look into, not the PC being busy). After the answer, and for 5 seconds at most: Codex waits for the process to end."""
    checks = sys.modules.get("cdx_checks")
    where = sys.argv[sys.argv.index("--director") + 1] if "--director" in sys.argv[:-1] else None
    if where and hasattr(checks, "audit_denial"):
        writer = threading.Thread(target=checks.audit_denial, args=(call, result, Path(where)), daemon=True)
        writer.start()
        writer.join(5)


def main(spent=0):
    """SPENT: seconds of LIMIT that are over already."""
    raw = sys.stdin.buffer.read()
    call, once, said = call_of(raw), threading.Lock(), []

    def answer(result):
        with once:
            if not said:
                show(result)
                said.append(result)

    def give_up():
        result = late(call)
        answer(result)
        if said[0] is result:
            record(call, result)
        os._exit(0)  # the checks do not end by themselves

    timer = threading.Timer(max(1, LIMIT - spent), give_up)
    timer.daemon = True
    timer.start()
    try:
        sys.path.insert(0, str(HERE))
        import cdx_checks
        sys.stdin = io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8")
        cdx_checks.main(answer)
        if not said:  # a file cut off between two statements still loads
            raise RuntimeError("cdx_checks.py 沒有給出答案")
    except BaseException as error:  # noqa: BLE001 - SystemExit too: without an answer the call would run
        if said:  # what comes after the answer is only a record
            print(f"cdxdw: {type(error).__name__}: {str(error)[:200]}", file=sys.stderr)
        else:
            answer(broken(call, error))
    timer.cancel()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(started()))
