"""
setup_startup.py - Registers WindowsPCOptimizer to automatically launch on Windows Startup.
"""

import os
import sys
import winreg
import subprocess

REG_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_REG_NAME = "WindowsPCOptimizer"

def enable_startup(target_exe=None):
    base_dir = os.path.dirname(os.path.abspath(__file__))
    
    if target_exe is None:
        dist_exe = os.path.join(base_dir, "dist", "WindowsPCOptimizer.exe")
        root_exe = os.path.join(base_dir, "WindowsPCOptimizer.exe")
        if os.path.exists(dist_exe):
            target_exe = dist_exe
        elif os.path.exists(root_exe):
            target_exe = root_exe
        else:
            main_script = os.path.join(base_dir, "main.py")
            target_exe = f'"{sys.executable}" "{main_script}"'

    if not target_exe.startswith('"') and not target_exe.endswith('"'):
        launch_cmd = f'"{target_exe}" --minimized'
    else:
        launch_cmd = f'{target_exe} --minimized'

    # 1. Register in HKCU Run key
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_SET_VALUE | winreg.KEY_READ) as key:
            winreg.SetValueEx(key, APP_REG_NAME, 0, winreg.REG_SZ, launch_cmd)
        print(f"[OK] Registered in HKCU Run Key: {launch_cmd}")
    except Exception as e:
        print(f"[Error] Failed to register in HKCU Run: {e}")
        return False

    # 2. Register in Task Scheduler (allows elevated app to start on login without UAC blocking)
    try:
        sch_cmd = [
            "schtasks", "/create",
            "/tn", APP_REG_NAME,
            "/tr", launch_cmd,
            "/sc", "onlogon",
            "/f"
        ]
        res = subprocess.run(sch_cmd, capture_output=True, text=True)
        if res.returncode == 0:
            print("[OK] Registered in Windows Task Scheduler (onlogon)")
        else:
            print(f"[Notice] Task Scheduler returned code {res.returncode}: {res.stderr.strip() or res.stdout.strip()}")
    except Exception as e:
        print(f"[Notice] Could not register Task Scheduler: {e}")

    return True

def verify_startup():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, APP_REG_NAME)
            print(f"[Verified] Active Startup Registry Value: {val}")
            return True
    except FileNotFoundError:
        print("[Not Found] Not registered in HKCU Run.")
        return False
    except Exception as e:
        print(f"[Error] {e}")
        return False

if __name__ == "__main__":
    enable_startup()
    verify_startup()
