"""CPU and memory this process may really use (container limits included).

A container can see every CPU and all the memory of its host while its cgroup
allows far less; sizing the number of parallel tools from the host figures can
exceed the quota (CPU throttling, an out-of-memory kill). These readers apply the
cpuset (affinity) and the cgroup v2 / v1 limits and never raise: whatever cannot
be read is simply not a limit (SAR-16).

CPU و حافظه‌ای که این فرایند واقعاً مجاز به استفاده از آن است (با محدودیت
کانتینر). همه‌ی خواندن‌ها بدون خطا؛ چیزی که خوانده نشود محدودیت حساب نمی‌شود.
"""

from __future__ import annotations

import math
import os
from pathlib import Path

CGROUP_ROOT = Path("/sys/fs/cgroup")
# cgroup v1 reports "no limit" as a huge number close to 2**63.
# cgroup نسخه ۱ «بدون محدودیت» را با عددی نزدیک 2**63 گزارش می‌کند.
_UNLIMITED_V1 = 1 << 60


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="ascii", errors="replace").strip()
    except OSError:
        return None


def _read_int(path: Path) -> int | None:
    text = _read(path)
    if text is None:
        return None
    try:
        return int(text)
    except ValueError:
        return None


def cgroup_cpu_limit(root: Path = CGROUP_ROOT) -> int | None:
    """CPUs granted by the cgroup quota (rounded up, at least 1), or None."""
    v2 = _read(root / "cpu.max")
    if v2 is not None:
        parts = v2.split()
        if len(parts) == 2 and parts[0] != "max":
            try:
                quota, period = int(parts[0]), int(parts[1])
            except ValueError:
                return None
            if quota > 0 and period > 0:
                return max(1, math.ceil(quota / period))
        return None
    quota_v1 = _read_int(root / "cpu" / "cpu.cfs_quota_us")
    period_v1 = _read_int(root / "cpu" / "cpu.cfs_period_us")
    if quota_v1 is not None and period_v1 and quota_v1 > 0 and period_v1 > 0:
        return max(1, math.ceil(quota_v1 / period_v1))
    return None


def usable_cpu_count(root: Path = CGROUP_ROOT) -> int | None:
    """CPUs this process may use: affinity (cpuset) capped by the cgroup quota."""
    # `getattr`, not `os.sched_getaffinity(...)`: the function exists on Linux only,
    # and mypy checks the attribute on macOS and Windows too.
    # `getattr` چون این تابع فقط روی Linux هست و mypy روی macOS و Windows هم بررسی می‌کند.
    affinity = getattr(os, "sched_getaffinity", None)
    base: int | None
    if affinity is None:
        base = os.cpu_count()
    else:
        try:
            base = len(affinity(0))
        except OSError:
            base = os.cpu_count()
    limit = cgroup_cpu_limit(root)
    if base is None:
        return limit
    return base if limit is None else max(1, min(base, limit))


def cgroup_memory_headroom(root: Path = CGROUP_ROOT) -> int | None:
    """Bytes the cgroup still lets this process allocate, or None when unlimited."""
    limit = _read_int(root / "memory.max")
    usage = _read_int(root / "memory.current")
    if limit is None:
        limit = _read_int(root / "memory" / "memory.limit_in_bytes")
        usage = _read_int(root / "memory" / "memory.usage_in_bytes")
        if limit is not None and limit >= _UNLIMITED_V1:
            limit = None
    if limit is None or limit <= 0:
        return None
    return max(0, limit - (usage or 0))


def cap_available_memory(
    host_available: int | None, root: Path = CGROUP_ROOT
) -> int | None:
    """The host's free memory reduced to what the cgroup allows."""
    headroom = cgroup_memory_headroom(root)
    if headroom is None:
        return host_available
    return headroom if host_available is None else min(host_available, headroom)
