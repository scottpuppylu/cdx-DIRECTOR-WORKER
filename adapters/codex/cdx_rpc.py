"""Codex App Server JSON-RPC over a local stdio process."""

import json
import os
import queue
import signal
import subprocess
import threading
import time

# 5.0.0 KI-127: the App Server runs in its own process group (Windows: CREATE_NEW_PROCESS_GROUP; POSIX: a new session)
# and, on Windows, in a job object, so closing it ends what it started too and nothing else.
CREATE_NEW_PROCESS_GROUP = 0x00000200
JOB_KILL_ON_CLOSE = 0x00002000
# 5.0.0 KI-199: the job used to be put on the App Server only after it was already running, so a helper it started in
# that moment stayed outside the job; and without a job the tree was found by parent id from a living root only
# (taskkill /T), so a host that ended by itself left its helpers running. Now the App Server starts suspended and runs
# only once it is in the job; the job never allows a breakaway (JOB_OBJECT_LIMIT_BREAKAWAY_OK / _SILENT_BREAKAWAY_OK),
# so a child asking for CREATE_BREAKAWAY_FROM_JOB is refused, not let out. Every process of the tree is also written
# down with its start time (at launch, then every WATCH_SECONDS while there is no job), so the tree can be ended after
# its root is gone, and a reused process id (another start time) is never taken for ours.
CREATE_SUSPENDED = 0x00000004
JOB_BREAKAWAY = 0x00000800 | 0x00001000
WATCH_SECONDS = 0.5


class WindowsProcesses:
    """Process snapshots, start times, resume and terminate on Windows (ctypes, standard library only)."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ctypes, self.wintypes = ctypes, wintypes
        self.kernel = kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = wintypes.HANDLE
        for name, args, result in (
                ("CreateToolhelp32Snapshot", (wintypes.DWORD, wintypes.DWORD), handle),
                ("Process32FirstW", (handle, wintypes.LPVOID), wintypes.BOOL),
                ("Process32NextW", (handle, wintypes.LPVOID), wintypes.BOOL),
                ("Thread32First", (handle, wintypes.LPVOID), wintypes.BOOL),
                ("Thread32Next", (handle, wintypes.LPVOID), wintypes.BOOL),
                ("OpenProcess", (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD), handle),
                ("OpenThread", (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD), handle),
                ("ResumeThread", (handle,), wintypes.DWORD),
                ("GetProcessTimes", (handle, wintypes.LPVOID, wintypes.LPVOID, wintypes.LPVOID, wintypes.LPVOID),
                 wintypes.BOOL),
                ("TerminateProcess", (handle, wintypes.UINT), wintypes.BOOL),
                ("CloseHandle", (handle,), wintypes.BOOL)):
            function = getattr(kernel, name)
            function.argtypes, function.restype = args, result

        class Process(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                        ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                        ("ppid", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
                        ("exe", wintypes.WCHAR * 260)]

        class Thread(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("tid", wintypes.DWORD),
                        ("owner", wintypes.DWORD), ("base", wintypes.LONG), ("delta", wintypes.LONG),
                        ("flags", wintypes.DWORD)]
        self.Process, self.Thread = Process, Thread

    def entries(self, kind, first, step):
        """Every entry of a toolhelp snapshot (kind 2 processes, 4 threads)."""
        ctypes = self.ctypes
        snap = self.kernel.CreateToolhelp32Snapshot(kind, 0)
        if not snap or snap == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            entry = (self.Process if kind == 2 else self.Thread)()
            entry.size = ctypes.sizeof(entry)
            found, ok = [], first(snap, ctypes.byref(entry))
            while ok:
                found.append((entry.pid, entry.ppid) if kind == 2 else (entry.tid, entry.owner))
                ok = step(snap, ctypes.byref(entry))
            return found
        finally:
            self.kernel.CloseHandle(snap)

    def parents(self):
        """{pid: parent pid} of every running process."""
        return dict(self.entries(2, self.kernel.Process32FirstW, self.kernel.Process32NextW))

    def started(self, pid):
        """The start time of a running process (100 ns units), or None (gone, or not ours to open)."""
        ctypes = self.ctypes
        process = self.kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not process:
            return None
        try:
            times = [ctypes.c_uint64() for _ in range(4)]
            if not self.kernel.GetProcessTimes(process, *(ctypes.byref(t) for t in times)):
                return None
            return times[0].value
        finally:
            self.kernel.CloseHandle(process)

    def resume(self, pid):
        """Let a process started with CREATE_SUSPENDED run (each of its threads); OSError when none could be."""
        resumed = 0
        for tid, owner in self.entries(4, self.kernel.Thread32First, self.kernel.Thread32Next):
            if owner != pid:
                continue
            thread = self.kernel.OpenThread(0x0002, False, tid)  # THREAD_SUSPEND_RESUME
            if thread:
                try:
                    resumed += self.kernel.ResumeThread(thread) != 0xFFFFFFFF
                finally:
                    self.kernel.CloseHandle(thread)
        if not resumed:
            raise OSError(f"could not resume process {pid}")

    def grow(self, tree):
        """Add to tree ({pid: start time}) every running process whose parent is in it and that started after that
        parent; under a parent id now held by another process (a reused id) only those started before it."""
        parents = self.parents()
        added = True
        while added:
            added = False
            for pid, parent in parents.items():
                if pid in tree or parent not in tree or pid == parent:
                    continue
                start = self.started(pid)
                holder = self.started(parent) if parent in parents else None
                if start is None or start < tree[parent] or (holder is not None and holder != tree[parent]
                                                              and start >= holder):
                    continue
                tree[pid] = start
                added = True
        return tree

    def end(self, pid, start):
        """Terminate pid only while it is still the process that started at `start`."""
        process = self.kernel.OpenProcess(0x1000 | 0x0001, False, pid)  # QUERY_LIMITED_INFORMATION | TERMINATE
        if not process:
            return
        try:
            times = [self.ctypes.c_uint64() for _ in range(4)]
            if (self.kernel.GetProcessTimes(process, *(self.ctypes.byref(t) for t in times))
                    and times[0].value == start):
                self.kernel.TerminateProcess(process, 1)  # pid-safe: by the handle whose start time was just checked
        finally:
            self.kernel.CloseHandle(process)


def base_runtime():
    from runtime import base_module  # adapters/codex/runtime.py: the base tools beside this adapter
    return base_module("_runtime")


def start_time(pid):
    """A live process's start time in Unix seconds (the base _runtime.process_created), or None."""
    try:
        return base_runtime().process_created(pid)
    except Exception:  # noqa: BLE001 - unknown: own_group then treats the group as this App Server's
        return None


class RPCTimeout(RuntimeError):
    pass


class RPCError(RuntimeError):
    def __init__(self, method, error):
        self.code = error.get("code")
        # Keep provider details out of user-facing errors. Only recognize the exact missing-rollout case.
        self.missing_rollout = (method in ("thread/read", "thread/resume") and self.code == -32600 and
                                str(error.get("message", "")).lower().startswith("no rollout found for thread id"))
        super().__init__(f"App Server rejected {method} (code {self.code})")


class WindowsJob:
    """A job object holding one process and everything it starts later; end() stops them all. Standard library only
    (ctypes). Raises OSError when the job cannot be made; the caller then ends the tree it wrote down (KI-199)."""

    def __init__(self, pid):
        import ctypes
        from ctypes import wintypes

        class Basic(ctypes.Structure):
            _fields_ = [("user_time", ctypes.c_int64), ("job_user_time", ctypes.c_int64), ("flags", wintypes.DWORD),
                        ("min_set", ctypes.c_size_t), ("max_set", ctypes.c_size_t), ("processes", wintypes.DWORD),
                        ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD), ("scheduling", wintypes.DWORD)]

        class Extended(ctypes.Structure):
            _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("process_memory", ctypes.c_size_t),
                        ("job_memory", ctypes.c_size_t), ("peak_process", ctypes.c_size_t),
                        ("peak_job", ctypes.c_size_t)]

        self.kernel = kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateJobObjectW.restype = kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
        kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD)
        kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
        kernel.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        self.handle = kernel.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            limits = Extended()
            limits.basic.flags = JOB_KILL_ON_CLOSE  # if this Python process dies first, Windows ends the tree
            process = kernel.OpenProcess(0x0100 | 0x0001, False, pid)  # PROCESS_SET_QUOTA | PROCESS_TERMINATE
            if not process:
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                if not (kernel.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits))
                        and kernel.AssignProcessToJobObject(self.handle, process)):
                    raise ctypes.WinError(ctypes.get_last_error())
            finally:
                kernel.CloseHandle(process)
        except OSError:
            kernel.CloseHandle(self.handle)
            raise

    def end(self):
        if self.handle:
            self.kernel.TerminateJobObject(self.handle, 1)
            self.kernel.CloseHandle(self.handle)
            self.handle = None


class AppServer:
    def __init__(self, executable, cwd, on_event=None, *, env=None, overrides=()):
        self.executable = executable
        self.cwd = cwd
        self.on_event = on_event
        self.env = env
        self.overrides = overrides
        self.inbox = queue.Queue()
        self.id = 0

    def __enter__(self):
        command = [self.executable]
        for setting in self.overrides:
            command.extend(("-c", setting))
        group = ({"creationflags": CREATE_NEW_PROCESS_GROUP | CREATE_SUSPENDED} if os.name == "nt"
                 else {"start_new_session": True})
        self.process = subprocess.Popen([*command, "app-server", "--listen", "stdio://"], cwd=self.cwd,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8", env=self.env,
                                        **group)
        self.job, self.tree, self.windows = None, {}, None
        self.born = None if os.name == "nt" else start_time(self.process.pid)  # KI-104: the group leader's start
        self.tree_lock, self.watching = threading.Lock(), False
        if os.name == "nt":
            self.start_windows()
        threading.Thread(target=self.read, daemon=True).start()
        try:
            self.call("initialize", {"clientInfo": {"name": "cdx_director_work", "version": "1"}})
            self.send({"method": "initialized"})
        except BaseException:
            self.__exit__()
            raise
        if self.windows is not None:
            self.record()  # KI-199: what the App Server started while it came up
        return self

    def start_windows(self):
        """KI-199: the App Server waits suspended until it is in the job (nothing it starts can be outside it), its
        start time is written down, then it runs. Without a job a watcher writes down the tree while it runs."""
        try:
            self.windows = WindowsProcesses()
            self.tree[self.process.pid] = self.windows.started(self.process.pid) or 0
        except OSError:
            self.windows = None
        try:
            self.job = WindowsJob(self.process.pid)
        except OSError:
            self.job = None  # reap() ends the tree written down below
        try:
            if self.windows is None:
                raise OSError("no process access")
            self.windows.resume(self.process.pid)
        except OSError as error:
            if self.job is not None:
                self.job.end()
            self.process.kill()
            self.process.wait(timeout=5)
            self.process.stdin.close()
            self.process.stdout.close()
            raise RuntimeError(f"App Server could not be started: {error}") from None
        if self.job is None:
            self.watching = True
            threading.Thread(target=self.watch, daemon=True).start()

    def record(self):
        with self.tree_lock:
            if self.windows is not None:
                try:
                    self.windows.grow(self.tree)
                except OSError:
                    pass

    def watch(self):
        while self.watching:
            self.record()
            time.sleep(WATCH_SECONDS)

    def __exit__(self, *_):
        try:
            self.process.stdin.close()
        except OSError:
            pass
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        self.reap()
        self.process.stdout.close()

    def reap(self):
        """KI-127: after the App Server had its chance to stop, end what is left of its own tree (the job / the
        process group it leads) - helpers it started included - and no other process."""
        if os.name == "nt":
            self.watching = False
            self.record()  # KI-199: the tree as it is now, from every process written down (its root may be gone)
            if self.job is not None:  # what is left in the job: also helpers whose parent already ended
                self.job.end()
            with self.tree_lock:
                tree = dict(self.tree)
            for pid, start in reversed(list(tree.items())):  # without a job: each one written down, if still the same
                if self.windows is not None and pid != self.process.pid:
                    self.windows.end(pid, start)
        elif self.own_group():
            try:
                # pid-safe: own_group checked the leader's start time; the group keeps its id while any member lives
                os.killpg(self.process.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait(timeout=5)

    def own_group(self):
        """5.0.0 (KI-104, BASE_PULLBACK_B2): False only when the App Server's PID now is another process (another start
        time): its process group is then not the one this App Server led. A leader that is gone keeps the group id
        while any member lives (the kernel does not hand out a PID that is a live group's id)."""
        now = start_time(self.process.pid)
        if now is None or not self.born or not now:
            return True
        try:
            return bool(base_runtime().same_start(self.born, now))
        except Exception:  # noqa: BLE001 - the base _runtime cannot be read: the start times decide alone
            return abs(float(self.born) - float(now)) <= 1.0

    def read(self):
        try:
            for line in self.process.stdout:
                message = json.loads(line)
                if not isinstance(message, dict):
                    raise ValueError("App Server message is not a JSON object")
                self.inbox.put(message)
        except (UnicodeError, ValueError, OSError) as error:
            self.inbox.put(error)
        finally:
            self.inbox.put(None)

    def send(self, data):
        self.process.stdin.write(json.dumps(data, ensure_ascii=False) + "\n")
        self.process.stdin.flush()

    def refuse_request(self, message):
        method = message["method"]
        if method in ("item/commandExecution/requestApproval", "item/fileChange/requestApproval"):
            reply = {"result": {"decision": "decline"}}
        elif method == "item/permissions/requestApproval":
            reply = {"result": {"permissions": {}, "scope": "turn"}}
        else:
            reply = {"error": {"code": -32601, "message": "cdx does not answer this host request automatically"}}
        self.send(dict(reply, id=message["id"]))

    def receive(self, match, timeout, purpose):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                message = self.inbox.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                break
            if message is None or isinstance(message, Exception):
                raise RuntimeError(f"App Server stream ended while waiting for {purpose}")
            if "method" in message:
                if self.on_event:
                    self.on_event(message)
                if "id" in message:
                    self.refuse_request(message)
            if match(message):
                return message
        raise RPCTimeout(f"Timed out waiting for {purpose}")

    def call(self, method, params, timeout=35):
        self.id += 1
        rid = self.id
        self.send({"id": rid, "method": method, "params": params})
        reply = self.receive(lambda item: item.get("id") == rid and "method" not in item, timeout, method)
        if "error" in reply:
            raise RPCError(method, reply["error"])
        return reply["result"]
