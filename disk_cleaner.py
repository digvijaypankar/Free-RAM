"""
disk_cleaner.py - Windows Deep Cleanup Core Engine.
Scans and safely cleans temporary, prefetch, and cache files.
"""

import os
import shutil
import time
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple
import ctypes

@dataclass
class DiskUsageStats:
    drive: str = "C:"
    total_bytes: int = 0
    used_bytes: int = 0
    free_bytes: int = 0
    percent_used: float = 0.0

    @property
    def total_gb(self) -> float:
        return self.total_bytes / (1024 ** 3)

    @property
    def used_gb(self) -> float:
        return self.used_bytes / (1024 ** 3)

    @property
    def free_gb(self) -> float:
        return self.free_bytes / (1024 ** 3)


@dataclass
class CleanupCategory:
    id: str
    name: str
    description: str
    path: str
    requires_admin: bool = False
    size_bytes: int = 0
    file_count: int = 0
    selected: bool = True
    files_deleted: int = 0
    bytes_freed: int = 0

    @property
    def size_mb(self) -> float:
        return self.size_bytes / (1024 * 1024)

    @property
    def size_formatted(self) -> str:
        if self.size_bytes >= 1024 ** 3:
            return f"{self.size_bytes / (1024 ** 3):.2f} GB"
        elif self.size_bytes >= 1024 * 1024:
            return f"{self.size_bytes / (1024 * 1024):.1f} MB"
        elif self.size_bytes > 0:
            return f"{self.size_bytes / 1024:.1f} KB"
        return "0 KB"

    @property
    def freed_formatted(self) -> str:
        if self.bytes_freed >= 1024 ** 3:
            return f"{self.bytes_freed / (1024 ** 3):.2f} GB"
        elif self.bytes_freed >= 1024 * 1024:
            return f"{self.bytes_freed / (1024 * 1024):.1f} MB"
        elif self.bytes_freed > 0:
            return f"{self.bytes_freed / 1024:.1f} KB"
        return "0 KB"


@dataclass
class DiskCleanResult:
    timestamp: float
    bytes_freed: int
    files_deleted: int
    errors_count: int
    categories_cleaned: List[CleanupCategory] = field(default_factory=list)
    status_message: str = ""

    @property
    def freed_formatted(self) -> str:
        if self.bytes_freed >= 1024 ** 3:
            return f"{self.bytes_freed / (1024 ** 3):.2f} GB"
        elif self.bytes_freed >= 1024 * 1024:
            return f"{self.bytes_freed / (1024 * 1024):.1f} MB"
        elif self.bytes_freed > 0:
            return f"{self.bytes_freed / 1024:.1f} KB"
        return "0 KB"


class DiskCleaner:
    def __init__(self):
        self._shell32 = ctypes.windll.shell32

    def is_admin(self) -> bool:
        """Check if current process has Administrator privileges."""
        try:
            return bool(self._shell32.IsUserAnAdmin() != 0)
        except Exception:
            return False

    def get_c_drive_usage(self) -> DiskUsageStats:
        """Get total, used, and free disk space for Local Disk (C:)."""
        drive = "C:\\"
        try:
            usage = shutil.disk_usage(drive)
            percent = (usage.used / usage.total) * 100.0 if usage.total > 0 else 0.0
            return DiskUsageStats(
                drive="Local Disk (C:)",
                total_bytes=usage.total,
                used_bytes=usage.used,
                free_bytes=usage.free,
                percent_used=percent
            )
        except Exception:
            return DiskUsageStats()

    def get_target_definitions(self) -> List[Dict]:
        """Return list of standard cleanable Windows directories."""
        user_temp = os.environ.get("TEMP") or os.path.expandvars(r"%USERPROFILE%\AppData\Local\Temp")
        win_temp = os.path.expandvars(r"%SystemRoot%\Temp")
        win_prefetch = os.path.expandvars(r"%SystemRoot%\Prefetch")
        update_cache = os.path.expandvars(r"%SystemRoot%\SoftwareDistribution\Download")
        thumb_cache = os.path.expandvars(r"%LocalAppData%\Microsoft\Windows\Explorer")
        crash_dumps = os.path.expandvars(r"%LocalAppData%\CrashDumps")
        shader_cache = os.path.expandvars(r"%LocalAppData%\D3DSCache")

        return [
            {
                "id": "user_temp",
                "name": "User Temporary Files",
                "description": "Temporary application runtime files and install caches (%TEMP%)",
                "path": user_temp,
                "requires_admin": False
            },
            {
                "id": "win_temp",
                "name": "Windows System Temp",
                "description": "Operating system temporary work files (C:\\Windows\\Temp)",
                "path": win_temp,
                "requires_admin": True
            },
            {
                "id": "win_prefetch",
                "name": "Windows Prefetch Cache",
                "description": "Outdated application launch acceleration traces (C:\\Windows\\Prefetch)",
                "path": win_prefetch,
                "requires_admin": True
            },
            {
                "id": "update_cache",
                "name": "Windows Update Cache",
                "description": "Downloaded and staged update installation packages",
                "path": update_cache,
                "requires_admin": True
            },
            {
                "id": "thumbnails",
                "name": "Windows Thumbnail Cache",
                "description": "Cached file and folder preview thumbnails (thumbcache_*.db)",
                "path": thumb_cache,
                "requires_admin": False,
                "pattern": "thumbcache"
            },
            {
                "id": "crash_dumps",
                "name": "System & App Crash Dumps",
                "description": "Windows error reporting memory dumps (%LocalAppData%\\CrashDumps)",
                "path": crash_dumps,
                "requires_admin": False
            },
            {
                "id": "shader_cache",
                "name": "DirectX Shader Cache",
                "description": "Staged GPU graphics and rendering shader files",
                "path": shader_cache,
                "requires_admin": False
            }
        ]

    def scan_category(self, target: Dict) -> CleanupCategory:
        """Scan a target path and calculate reclaimable size and file count."""
        path = target["path"]
        pattern = target.get("pattern", None)
        total_size = 0
        file_count = 0

        if os.path.exists(path):
            try:
                for root, dirs, files in os.walk(path):
                    for f in files:
                        if pattern and pattern not in f.lower():
                            continue
                        fp = os.path.join(root, f)
                        try:
                            # Skip symlinks to avoid traversing outside target
                            if not os.path.islink(fp):
                                sz = os.path.getsize(fp)
                                total_size += sz
                                file_count += 1
                        except (OSError, PermissionError):
                            continue
            except (OSError, PermissionError):
                pass

        return CleanupCategory(
            id=target["id"],
            name=target["name"],
            description=target["description"],
            path=path,
            requires_admin=target.get("requires_admin", False),
            size_bytes=total_size,
            file_count=file_count,
            selected=True
        )

    def scan_all(self) -> List[CleanupCategory]:
        """Scan all cleanup targets and return category list."""
        targets = self.get_target_definitions()
        categories = []
        for t in targets:
            categories.append(self.scan_category(t))
        return categories

    def clean_path(self, path: str, pattern: Optional[str] = None) -> Tuple[int, int, int]:
        """
        Safely clean files inside target directory.
        Returns: (bytes_freed, files_deleted, errors_count)
        Rules:
        - Never delete the root target folder itself.
        - Catch PermissionError/OSError gracefully when files are locked/in-use.
        """
        if not os.path.exists(path):
            return 0, 0, 0

        bytes_freed = 0
        files_deleted = 0
        errors_count = 0

        try:
            # Enumerate direct entries in root path
            entries = os.listdir(path)
        except (OSError, PermissionError):
            return 0, 0, 1

        for item in entries:
            item_path = os.path.join(path, item)

            if pattern and pattern not in item.lower():
                continue

            try:
                if os.path.isfile(item_path) or os.path.islink(item_path):
                    try:
                        sz = os.path.getsize(item_path)
                    except Exception:
                        sz = 0
                    try:
                        os.remove(item_path)
                        bytes_freed += sz
                        files_deleted += 1
                    except (PermissionError, OSError):
                        errors_count += 1

                elif os.path.isdir(item_path):
                    # Recursive clean inside subfolder
                    bf, fd, ec = self._clean_directory_recursive(item_path)
                    bytes_freed += bf
                    files_deleted += fd
                    errors_count += ec
                    # Attempt to remove directory if now empty
                    try:
                        os.rmdir(item_path)
                    except (PermissionError, OSError):
                        pass
            except Exception:
                errors_count += 1

        return bytes_freed, files_deleted, errors_count

    def _clean_directory_recursive(self, dir_path: str) -> Tuple[int, int, int]:
        """Recursively delete files in subfolder with safe error handling."""
        bytes_freed = 0
        files_deleted = 0
        errors_count = 0

        try:
            for root, dirs, files in os.walk(dir_path, topdown=False):
                for f in files:
                    fp = os.path.join(root, f)
                    try:
                        sz = os.path.getsize(fp) if not os.path.islink(fp) else 0
                    except Exception:
                        sz = 0
                    try:
                        os.remove(fp)
                        bytes_freed += sz
                        files_deleted += 1
                    except (PermissionError, OSError):
                        errors_count += 1

                for d in dirs:
                    dp = os.path.join(root, d)
                    try:
                        os.rmdir(dp)
                    except (PermissionError, OSError):
                        pass
        except (PermissionError, OSError):
            errors_count += 1

        return bytes_freed, files_deleted, errors_count

    def clean_categories(self, selected_category_ids: Optional[List[str]] = None) -> DiskCleanResult:
        """
        Execute deep clean for selected categories.
        """
        start_time = time.time()
        targets = self.get_target_definitions()
        target_map = {t["id"]: t for t in targets}

        cleaned_categories = []
        total_freed = 0
        total_deleted = 0
        total_errors = 0

        # Scan categories first
        for t in targets:
            cat_id = t["id"]
            if selected_category_ids is not None and cat_id not in selected_category_ids:
                continue

            category = self.scan_category(t)
            if category.file_count > 0:
                pattern = t.get("pattern", None)
                freed, deleted, errs = self.clean_path(category.path, pattern=pattern)
                category.bytes_freed = freed
                category.files_deleted = deleted
                total_freed += freed
                total_deleted += deleted
                total_errors += errs

            cleaned_categories.append(category)

        # Build status message
        if total_freed >= 1024 ** 3:
            freed_str = f"{total_freed / (1024 ** 3):.2f} GB"
        elif total_freed >= 1024 * 1024:
            freed_str = f"{total_freed / (1024 * 1024):.1f} MB"
        else:
            freed_str = f"{total_freed / 1024:.1f} KB"

        status_msg = f"Deep Cleanup completed: Reclaimed {freed_str} across {total_deleted} files."
        if total_errors > 0:
            status_msg += f" (Safely skipped {total_errors} active/locked files)."

        return DiskCleanResult(
            timestamp=start_time,
            bytes_freed=total_freed,
            files_deleted=total_deleted,
            errors_count=total_errors,
            categories_cleaned=cleaned_categories,
            status_message=status_msg
        )


if __name__ == "__main__":
    print("Testing DiskCleaner...")
    cleaner = DiskCleaner()
    usage = cleaner.get_c_drive_usage()
    print(f"{usage.drive}: {usage.used_gb:.1f} GB used / {usage.total_gb:.1f} GB total ({usage.percent_used:.1f}%)")
    print("Scanning categories:")
    categories = cleaner.scan_all()
    for c in categories:
        print(f" - {c.name}: {c.size_formatted} ({c.file_count} files)")
    print("\nExecuting dry/live clean test...")
    res = cleaner.clean_categories(["user_temp"])
    print(f"Result: {res.status_message}")
