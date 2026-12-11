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
    (ctypes). Raises OSError when the job cannot be made; the caller then ends the tree with taskkill /T."""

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
        group = ({"creationflags": CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True})
        self.process = subprocess.Popen([*command, "app-server", "--listen", "stdio://"], cwd=self.cwd,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8", env=self.env,
                                        **group)
        self.job = None
        if os.name == "nt":
            try:
                self.job = WindowsJob(self.process.pid)
            except OSError:
                self.job = None  # reap() falls back to taskkill /T while the App Server still runs
        threading.Thread(target=self.read, daemon=True).start()
        try:
            self.call("initialize", {"clientInfo": {"name": "cdx_director_work", "version": "1"}})
            self.send({"method": "initialized"})
        except BaseException:
            self.__exit__()
            raise
        return self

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
            if self.process.poll() is None:  # by parent id: also a child started before the job held the App Server
                try:
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.process.pid)], capture_output=True,
                                   timeout=15)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            if self.job is not None:  # what is left in the job: also helpers whose parent already ended
                self.job.end()
        else:
            try:
                os.killpg(self.process.pid, signal.SIGKILL)  # the group keeps its id while any member lives
            except (ProcessLookupError, PermissionError):
                pass
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait(timeout=5)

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
