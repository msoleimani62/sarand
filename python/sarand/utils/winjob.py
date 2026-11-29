"""Windows Job Objects: end a command and EVERY process it started (SAR-04).

`taskkill /T` follows the parent links of live processes, so a grandchild whose
parent has already exited (an orphan) escapes it. A Job Object does not depend on
parent links: every process started by a member joins the job, and terminating
the job ends them all. Each command the runner starts on Windows is put in its own
job; on a timeout or a cancellation the job is terminated, and when the command
ends normally the job is released WITHOUT killing anything (a tool that
deliberately leaves a background process behind keeps behaving as it does on POSIX).

The job is armed with `KILL_ON_JOB_CLOSE`, so the commands also end if sarand
itself dies before releasing it.

Known limit: the process joins the job right after it was created, so a child it
spawned in that first instant is not covered (a suspended start would close that
window). Everything here is best effort: when a job cannot be created or joined
(for example inside a job that forbids nesting) the caller falls back to
`taskkill`, exactly as before.

Job Object ویندوز: فرمان و همه‌ی پردازش‌هایی که شروع کرده را می‌بندد. `taskkill /T`
فقط به والد زنده‌ها وصل است و یتیم‌ها را نمی‌گیرد؛ Job Object به والد وابسته نیست.
هر فرمان در job خودش می‌رود؛ در timeout یا لغو job بسته می‌شود و در پایان عادی
بدون kill آزاد می‌شود. بهترین‌تلاش: اگر job ساخته نشد، همان `taskkill` قبلی.
"""

from __future__ import annotations

import sys
from typing import Any

# pid -> job handle, for the commands this process started and has not released.
# pid -> دستگیره‌ی job برای فرمان‌هایی که هنوز آزاد نشده‌اند.
_JOBS: dict[int, Any] = {}

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
    _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
    _PROCESS_SET_QUOTA = 0x0100
    _PROCESS_TERMINATE = 0x0001

    class _IoCounters(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_ulonglong),
            ("WriteOperationCount", ctypes.c_ulonglong),
            ("OtherOperationCount", ctypes.c_ulonglong),
            ("ReadTransferCount", ctypes.c_ulonglong),
            ("WriteTransferCount", ctypes.c_ulonglong),
            ("OtherTransferCount", ctypes.c_ulonglong),
        ]

    class _BasicLimits(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _BasicLimits),
            ("IoInfo", _IoCounters),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    def _kernel32() -> Any:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            wintypes.LPVOID,
            wintypes.DWORD,
        ]
        kernel32.SetInformationJobObject.restype = wintypes.BOOL
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
        kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        kernel32.TerminateJobObject.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        return kernel32

    def _set_limit_flags(kernel32: Any, handle: Any, flags: int) -> bool:
        info = _ExtendedLimits()
        info.BasicLimitInformation.LimitFlags = flags
        return bool(
            kernel32.SetInformationJobObject(
                handle,
                _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                ctypes.byref(info),
                ctypes.sizeof(info),
            )
        )

    def _attach_windows(pid: int) -> bool:
        kernel32 = _kernel32()
        handle = kernel32.CreateJobObjectW(None, None)
        if not handle:
            return False
        if not _set_limit_flags(kernel32, handle, _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE):
            kernel32.CloseHandle(handle)
            return False
        process = kernel32.OpenProcess(
            _PROCESS_SET_QUOTA | _PROCESS_TERMINATE, False, pid
        )
        if not process:
            kernel32.CloseHandle(handle)
            return False
        joined = bool(kernel32.AssignProcessToJobObject(handle, process))
        kernel32.CloseHandle(process)
        if not joined:
            kernel32.CloseHandle(handle)
            return False
        _JOBS[pid] = handle
        return True

    def _terminate_windows(pid: int) -> bool:
        handle = _JOBS.get(pid)
        if handle is None:
            return False
        return bool(_kernel32().TerminateJobObject(handle, 1))

    def _release_windows(pid: int) -> None:
        handle = _JOBS.pop(pid, None)
        if handle is None:
            return
        kernel32 = _kernel32()
        # Disarm first: closing an armed job would kill a process the command left
        # running on purpose. بدون این، بستن job پردازش عمداً‌باقی‌مانده را می‌کشد.
        _set_limit_flags(kernel32, handle, 0)
        kernel32.CloseHandle(handle)


def attach(pid: int) -> bool:
    """Put the process `pid` in a new Job Object. False when that is not possible."""
    if sys.platform == "win32":
        try:
            return _attach_windows(pid)
        except (OSError, AttributeError, ValueError):
            pass
    return False


def terminate(pid: int) -> bool:
    """End every process in the job of `pid`. False when it has no job."""
    if sys.platform == "win32":
        try:
            return _terminate_windows(pid)
        except (OSError, AttributeError, ValueError):
            pass
    return False


def release(pid: int) -> None:
    """Forget the job of `pid` without killing anything that still runs in it."""
    if sys.platform == "win32":
        try:
            _release_windows(pid)
        except (OSError, AttributeError, ValueError):
            pass
