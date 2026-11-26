"""
memory_cleaner.py - Windows Memory Optimizer Core Engine.
Implements native memory reclamation techniques using Windows APIs via ctypes.
"""

import ctypes
from ctypes import wintypes, c_int, c_ulong, c_void_p, c_size_t, byref, sizeof
import os
import sys
import time
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple
import psutil

# Windows API Constants
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_SET_QUOTA = 0x0100
PROCESS_ALL_ACCESS = 0x1F0FFF

TOKEN_ADJUST_PRIVILEGES = 0x0020
TOKEN_QUERY = 0x0008
SE_PRIVILEGE_ENABLED = 0x00000002

# NtSetSystemInformation constants
SYSTEM_MEMORY_LIST_INFORMATION = 80  # 0x50

# SYSTEM_MEMORY_LIST_COMMAND enum values
MEMORY_CAPTURE_ACCESSED_BITS = 0
MEMORY_CAPTURE_AND_RESET_ACCESSED_BITS = 1
MEMORY_EMPTY_WORKING_SETS = 2
MEMORY_FLUSH_MODIFIED_LIST = 3
MEMORY_PURGE_STANDBY_LIST = 4
MEMORY_PURGE_LOW_PRIORITY_STANDBY_LIST = 5

# Critical Windows System & Protected processes to exclude by default
DEFAULT_CRITICAL_EXCLUSIONS = {
    "system",
    "system idle process",
    "registry",
    "smss.exe",
    "csrss.exe",
    "wininit.exe",
    "services.exe",
    "lsass.exe",
    "winlogon.exe",
    "fontdrvhost.exe",
    "dwm.exe",
    "svchost.exe",
    "sihost.exe",
    "taskhostw.exe",
    "explorer.exe",
    "conhost.exe",
    "antigravity.exe",
}

# ctypes structures for Token Privileges
class LUID(ctypes.Structure):
    _fields_ = [
        ("LowPart", wintypes.DWORD),
        ("HighPart", wintypes.LONG),
    ]

class LUID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("Luid", LUID),
        ("Attributes", wintypes.DWORD),
    ]

class TOKEN_PRIVILEGES(ctypes.Structure):
    _fields_ = [
        ("PrivilegeCount", wintypes.DWORD),
        ("Privileges", LUID_AND_ATTRIBUTES * 1),
    ]

class PERFORMANCE_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("CommitTotal", c_size_t),
        ("CommitLimit", c_size_t),
        ("CommitPeak", c_size_t),
        ("PhysicalTotal", c_size_t),
        ("PhysicalAvailable", c_size_t),
        ("SystemCache", c_size_t),
        ("KernelTotal", c_size_t),
        ("KernelPaged", c_size_t),
        ("KernelNonpaged", c_size_t),
        ("PageSize", c_size_t),
        ("HandleCount", wintypes.DWORD),
        ("ProcessCount", wintypes.DWORD),
        ("ThreadCount", wintypes.DWORD),
    ]

@dataclass
class MemoryStats:
    total_bytes: int = 0
    available_bytes: int = 0
    used_bytes: int = 0
    free_bytes: int = 0
    cached_bytes: int = 0
    percent: float = 0.0

    @property
    def total_gb(self) -> float:
        return self.total_bytes / (1024 ** 3)

    @property
    def used_gb(self) -> float:
        return self.used_bytes / (1024 ** 3)

    @property
    def available_gb(self) -> float:
        return self.available_bytes / (1024 ** 3)

    @property
    def cached_gb(self) -> float:
        return self.cached_bytes / (1024 ** 3)

    @property
    def free_gb(self) -> float:
        return self.free_bytes / (1024 ** 3)


@dataclass
class CleanResult:
    timestamp: float
    trigger_type: str  # "Manual" or "Auto"
    bytes_before: int
    bytes_after: int
    percent_before: float
    percent_after: float
    bytes_freed: int
    mb_freed: float
    processes_scanned: int
    processes_trimmed: int
    standby_purged: bool
    is_admin: bool
    status_notice: str
    top_trimmed: List[Tuple[str, int, float]] = field(default_factory=list)  # (name, pid, mb_freed)


class MemoryCleaner:
    def __init__(self):
        self._kernel32 = ctypes.windll.kernel32
        self._psapi = ctypes.windll.psapi
        self._advapi32 = ctypes.windll.advapi32
        self._shell32 = ctypes.windll.shell32
        self._ntdll = ctypes.windll.ntdll

        # Setup NtSetSystemInformation signature
        self._ntdll.NtSetSystemInformation.argtypes = [c_int, c_void_p, c_ulong]
        self._ntdll.NtSetSystemInformation.restype = c_ulong

        self.cached_is_admin = self.check_admin()
        if self.cached_is_admin:
            self.enable_required_privileges()

    def check_admin(self) -> bool:
        """Detect whether current process is running with elevated Administrator privileges."""
        try:
            return bool(self._shell32.IsUserAnAdmin() != 0)
        except Exception:
            return False

    def enable_privilege(self, privilege_name: str) -> bool:
        """Enable a specific token privilege in current process token."""
        h_token = wintypes.HANDLE()
        current_proc = self._kernel32.GetCurrentProcess()

        if not self._advapi32.OpenProcessToken(
            current_proc,
            TOKEN_ADJUST_PRIVILEGES | TOKEN_QUERY,
            byref(h_token)
        ):
            return False

        try:
            luid = LUID()
            if not self._advapi32.LookupPrivilegeValueW(None, privilege_name, byref(luid)):
                return False

            tp = TOKEN_PRIVILEGES()
            tp.PrivilegeCount = 1
            tp.Privileges[0].Luid = luid
            tp.Privileges[0].Attributes = SE_PRIVILEGE_ENABLED

            self._advapi32.AdjustTokenPrivileges(
                h_token,
                False,
                byref(tp),
                sizeof(tp),
                None,
                None
            )
            return ctypes.GetLastError() == 0
        except Exception:
            return False
        finally:
            if h_token:
                self._kernel32.CloseHandle(h_token)

    def enable_required_privileges(self) -> bool:
        """Enable SeProfileSingleProcessPrivilege and SeIncreaseQuotaPrivilege."""
        p1 = self.enable_privilege("SeProfileSingleProcessPrivilege")
        p2 = self.enable_privilege("SeIncreaseQuotaPrivilege")
        return p1 or p2

    def purge_standby_list(self) -> Tuple[bool, str]:
        """
        Purge the Windows Standby List cache using ntdll.NtSetSystemInformation.
        Requires SeProfileSingleProcessPrivilege (Admin elevation).
        """
        if not self.check_admin():
            return False, "Standard User mode (Admin elevation required for Standby List purge)"

        self.enable_required_privileges()

        # Command 4: MemoryPurgeStandbyList
        cmd = c_int(MEMORY_PURGE_STANDBY_LIST)
        status = self._ntdll.NtSetSystemInformation(
            SYSTEM_MEMORY_LIST_INFORMATION,
            byref(cmd),
            sizeof(cmd)
        )

        if status == 0:
            # Also optionally purge low priority standby list and system file cache
            try:
                cmd_low = c_int(MEMORY_PURGE_LOW_PRIORITY_STANDBY_LIST)
                self._ntdll.NtSetSystemInformation(
                    SYSTEM_MEMORY_LIST_INFORMATION,
                    byref(cmd_low),
                    sizeof(cmd_low)
                )
            except Exception:
                pass

            # Flush file system cache
            try:
                self._kernel32.SetSystemFileCacheSize(c_size_t(-1), c_size_t(-1), 0)
            except Exception:
                pass

            return True, "Standby List and System File Cache purged successfully"
        elif status == 0xC0000061:  # STATUS_PRIVILEGE_NOT_HELD
            return False, "Admin elevation required: Privilege not held (0xC0000061)"
        else:
            return False, f"NtSetSystemInformation returned status 0x{status:08X}"

    def trim_process(self, pid: int) -> int:
        """
        Trim inactive pages from a single process's working set.
        Returns estimated bytes freed if measurable, or 0.
        """
        if pid <= 4:
            return 0

        # Rights: PROCESS_QUERY_INFORMATION (0x0400) | PROCESS_SET_QUOTA (0x0100)
        h_process = self._kernel32.OpenProcess(
            PROCESS_QUERY_INFORMATION | PROCESS_SET_QUOTA,
            False,
            pid
        )
        if not h_process:
            return 0

        try:
            # psapi.EmptyWorkingSet trims inactive working set pages
            res = self._psapi.EmptyWorkingSet(h_process)
            if not res:
                # Fallback to SetProcessWorkingSetSize(-1, -1)
                self._kernel32.SetProcessWorkingSetSize(h_process, c_size_t(-1), c_size_t(-1))
            return 1
        except Exception:
            return 0
        finally:
            self._kernel32.CloseHandle(h_process)

    def get_memory_stats(self) -> MemoryStats:
        """
        Query system RAM stats using psutil and Windows GetPerformanceInfo.
        Returns accurate Total, Used, Available, Free, Cached/Standby, and Percent.
        """
        vm = psutil.virtual_memory()

        # Query Windows Performance Info for accurate system cache/standby breakdown
        cached_bytes = 0
        try:
            perf = PERFORMANCE_INFORMATION()
            perf.cb = sizeof(PERFORMANCE_INFORMATION)
            if self._psapi.GetPerformanceInfo(byref(perf), sizeof(perf)):
                page_size = perf.PageSize
                # SystemCache in bytes
                cached_bytes = int(perf.SystemCache * page_size)
        except Exception:
            pass

        # Fallback or supplementary calculation if GetPerformanceInfo was 0
        if cached_bytes <= 0:
            cached_bytes = max(0, vm.available - vm.free)

        return MemoryStats(
            total_bytes=vm.total,
            available_bytes=vm.available,
            used_bytes=vm.used,
            free_bytes=vm.free,
            cached_bytes=cached_bytes,
            percent=vm.percent
        )

    def clean_memory(
        self,
        trigger_type: str = "Manual",
        custom_exclusions: Optional[List[str]] = None
    ) -> CleanResult:
        """
        Execute full memory reclamation cycle:
        1. Process Working Set Trimming for non-excluded running processes.
        2. Standby List Purge if Administrator privileges held.
        """
        start_time = time.time()
        stats_before = self.get_memory_stats()
        is_admin = self.check_admin()

        # Build active exclusions set (case-insensitive)
        exclusions = set(DEFAULT_CRITICAL_EXCLUSIONS)
        if custom_exclusions:
            for item in custom_exclusions:
                clean_item = item.strip().lower()
                if clean_item:
                    exclusions.add(clean_item)

        my_pid = os.getpid()
        processes_scanned = 0
        processes_trimmed = 0
        top_trimmed = []

        # 1. Process Working Set Trimming
        for proc in psutil.process_iter(["pid", "name", "memory_info"]):
            try:
                pid = proc.info["pid"]
                name = (proc.info["name"] or "").lower()

                if pid <= 4 or pid == my_pid:
                    continue

                if name in exclusions:
                    continue

                processes_scanned += 1
                mem_before = proc.info["memory_info"].rss if proc.info.get("memory_info") else 0

                if self.trim_process(pid):
                    processes_trimmed += 1
                    try:
                        mem_after = proc.memory_info().rss
                        freed_proc = max(0, mem_before - mem_after)
                        if freed_proc > 2 * 1024 * 1024:  # Log if freed > 2 MB
                            top_trimmed.append((proc.info["name"] or f"PID {pid}", pid, freed_proc / (1024 * 1024)))
                    except Exception:
                        pass
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
            except Exception:
                continue

        # Sort top trimmed processes by freed RAM descending
        top_trimmed.sort(key=lambda x: x[2], reverse=True)

        # 2. Standby List Purge (Admin Mode)
        standby_purged = False
        status_notice = ""

        if is_admin:
            purged, notice = self.purge_standby_list()
            standby_purged = purged
            status_notice = notice
        else:
            status_notice = (
                "Standard User Mode: Process working sets trimmed. "
                "Run as Administrator to enable Standby List Cache purge."
            )

        # Small pause to allow Windows memory manager to commit pages
        time.sleep(0.15)
        stats_after = self.get_memory_stats()

        bytes_freed = max(0, stats_before.used_bytes - stats_after.used_bytes)
        mb_freed = bytes_freed / (1024 * 1024)

        return CleanResult(
            timestamp=start_time,
            trigger_type=trigger_type,
            bytes_before=stats_before.used_bytes,
            bytes_after=stats_after.used_bytes,
            percent_before=stats_before.percent,
            percent_after=stats_after.percent,
            bytes_freed=bytes_freed,
            mb_freed=mb_freed,
            processes_scanned=processes_scanned,
            processes_trimmed=processes_trimmed,
            standby_purged=standby_purged,
            is_admin=is_admin,
            status_notice=status_notice,
            top_trimmed=top_trimmed[:5]
        )


if __name__ == "__main__":
    print("Testing MemoryCleaner...")
    cleaner = MemoryCleaner()
    print("Is Administrator:", cleaner.cached_is_admin)
    initial_stats = cleaner.get_memory_stats()
    print(f"Before Boost: Used {initial_stats.used_gb:.2f} GB ({initial_stats.percent}%), Available {initial_stats.available_gb:.2f} GB, Cached {initial_stats.cached_gb:.2f} GB")

    result = cleaner.clean_memory(trigger_type="Manual")
    print(f"Result: Freed {result.mb_freed:.2f} MB ({result.mb_freed / 1024:.2f} GB)")
    print(f"Scanned {result.processes_scanned} processes, Trimmed {result.processes_trimmed}")
    print(f"Notice: {result.status_notice}")
    after_stats = cleaner.get_memory_stats()
    print(f"After Boost: Used {after_stats.used_gb:.2f} GB ({after_stats.percent}%), Available {after_stats.available_gb:.2f} GB")
