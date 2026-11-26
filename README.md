# ⚡ Windows PC Optimizer (Smart Boost & Deep Cleanup)

A lightweight, production-ready Windows PC Optimizer desktop application in Python inspired by **Microsoft PC Manager's "Smart Boost"** and **"Deep Cleanup"** features.

Engineered for safety and responsiveness, it combines native Windows NT memory management APIs via `ctypes` (no unsafe kernel drivers) with an intelligent temporary/cache disk purge engine.

---

## 🌟 Key Features

### 1. Smart Boost: Native Memory Reclamation (`ctypes`)
* **Process Working Set Trimming:** Safely flushes idle pages from memory using `psapi.EmptyWorkingSet` and `kernel32.SetProcessWorkingSetSize(-1, -1)` by opening process handles with `PROCESS_QUERY_INFORMATION | PROCESS_SET_QUOTA`.
* **Critical System Protection:** Built-in protection automatically skips vital OS processes (`System`, `Registry`, `csrss.exe`, `smss.exe`, `wininit.exe`, `services.exe`, `lsass.exe`, `dwm.exe`, `svchost.exe`, etc.) and the optimizer itself.
* **Standby List & System Cache Purge (Administrator Mode):**
  * Automatically detects whether running as Administrator.
  * If elevated, enables `SeProfileSingleProcessPrivilege` and `SeIncreaseQuotaPrivilege` using `advapi32.AdjustTokenPrivileges`.
  * Calls `ntdll.NtSetSystemInformation` with class `SystemMemoryListInformation` (80) and command `MemoryPurgeStandbyList` (4) along with `kernel32.SetSystemFileCacheSize` to instantly reclaim cached standby RAM.
  * **Graceful Fallback:** If launched in Standard User mode, it safely trims user-space working sets, displays a clear status notice, and provides a 1-click **"👤 Standard Mode (Elevate)"** button to prompt Windows UAC.
* **Auto-Trigger Rule & Anti-Thrashing Cooldown:**
  * Continuously tracks RAM load every 3 seconds via `psutil.virtual_memory().percent`.
  * Automatically fires when system RAM exceeds user threshold (default: **75%**, range: 50%–95%).
  * Enforces an anti-thrashing cooldown timer (default: **60 seconds**, range: 15s–300s) to protect SSD/CPU lifespan.

### 2. Deep Cleanup: Safe Junk & Cache Purge
Modeled after Microsoft PC Manager's **Deep cleanup** card showing `Local Disk (C:)` space (e.g., `121.5GB/237.7GB`):
* **Target Locations:**
  * **User Temp:** `%TEMP%` / `%USERPROFILE%\AppData\Local\Temp`
  * **Windows System Temp:** `C:\Windows\Temp`
  * **Windows Prefetch Cache:** `C:\Windows\Prefetch` (Admin mode)
  * **Windows Update Cache:** `C:\Windows\SoftwareDistribution\Download`
  * **Thumbnail Cache:** `%LocalAppData%\Microsoft\Windows\Explorer` (`thumbcache_*.db`)
  * **Crash Dumps:** `%LocalAppData%\CrashDumps`
  * **DirectX Shader Cache:** `%LocalAppData%\D3DSCache`
* **Safe Deletion Rules:**
  * Never deletes the root target folder itself.
  * Gracefully catches `PermissionError` / `OSError` without crashing when files are locked or in active use.
  * Never touches personal documents, core binaries, or active lockfiles.
  * Full Scan/Preview mode reporting reclaimable space per category before/after cleaning.

### 3. Modern Desktop UI & Windows System Tray
* **Microsoft PC Manager Style UI:** Built with `customtkinter` featuring Dark/Light themes, smooth progress meters, and dynamic color states (Green <60%, Amber 60–75%, Coral/Red >75%).
* **Live Dashboard Metrics:**
  * RAM % gauge with Used GB / Total GB readout.
  * Standby / System Cache vs. In-Use vs. Free RAM breakdown.
  * **Deep Cleanup Card** displaying Local Disk (C:) used/total GB and reclaimable junk summary.
  * Manual **"🚀 Boost Now"** button with before/after reclaimed feedback.
  * Manual **"🧹 Deep Cleanup"** button with exact space reclaimed.
* **System Tray Integration (`pystray`):**
  * Minimizes to Windows System Tray upon closing (`X`).
  * Dynamic tray icon reflecting current RAM load.
  * Quick-access tray menu: Live RAM %, Boost Now, Deep Cleanup, Auto-Boost Toggle, Open Dashboard, and Exit.
* **Activity Log:** Keeps track of each manual, auto, and disk cleanup event with timestamps and MB/GB reclaimed.
* **Run on Windows Startup:** 1-click toggle registers the app in `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` with `--minimized` support.

---

## 📁 Project Structure

```
Free RAM/
├── main.py              # Application UI, System Tray, and background monitoring engine
├── memory_cleaner.py    # Native Windows API ctypes memory cleaner
├── disk_cleaner.py      # Deep Cleanup scanning and safe deletion engine
├── config.py            # Settings persistence (config.json) & Windows startup registry
├── config.json          # Configuration file
├── tray_manager.py      # System Tray icon and menu management (pystray)
├── create_icon.py       # Multi-resolution Windows .ico generator
├── app_icon.ico         # Generated high-resolution application icon
├── app.manifest         # Windows application manifest (requireAdministrator & Per-Monitor DPI)
├── build_exe.py         # PyInstaller build automation script with UAC manifest support
├── build.bat            # 1-Click packaging batch file
├── run.bat              # Quick-launch batch file
└── requirements.txt     # Python dependencies
```

---

## 🚀 Getting Started

### Prerequisites
* Windows 10 or Windows 11
* Python 3.10+

### Installation & Launch
1. Install dependencies:
   ```cmd
   pip install -r requirements.txt
   ```

2. Run the application:
   ```cmd
   python main.py
   ```
   *(Or double-click `run.bat`)*

---

## 🛠️ Packaging into a Standalone `.exe` with UAC Admin Manifest

To compile into a single `.exe` file that automatically requests Windows Administrator rights upon launch:

1. Run the build script:
   ```cmd
   python build_exe.py
   ```
   *(Or double-click `build.bat`)*

2. The standalone executable will be generated at:
   ```
   dist/WindowsPCOptimizer.exe
   ```

---

## ⚙️ Configuration Reference (`config.json`)

| Option | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `auto_boost_enabled` | bool | `true` | Enables automatic cleanup when threshold is exceeded. |
| `auto_boost_threshold`| float | `75.0` | RAM usage percentage (50% – 95%) that triggers cleanup. |
| `cooldown_seconds` | int | `60` | Cooldown period between auto-triggers to prevent thrashing. |
| `check_interval_seconds` | float | `3.0` | Monitoring poll rate in seconds. |
| `excluded_processes` | list | `["chrome.exe", ...]` | Custom whitelist of processes to exempt from trimming. |
| `clean_categories_enabled` | list | `["user_temp", ...]` | Enabled Deep Cleanup categories. |
| `start_minimized` | bool | `false` | Launch directly to system tray on startup. |
| `run_at_startup` | bool | `false` | Run automatically when logging into Windows. |
| `theme` | string | `"dark"` | UI appearance theme (`"dark"`, `"light"`, `"system"`). |
