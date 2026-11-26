"""
config.py - Configuration management and Windows registry persistence.
"""

import json
import os
import sys
import winreg
from dataclasses import dataclass, asdict, field
from typing import List

CONFIG_FILE_NAME = "config.json"
REG_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_REG_NAME = "WindowsPCOptimizer"
LEGACY_REG_NAME = "FreeRAMOptimizer"

@dataclass
class AppConfig:
    auto_boost_enabled: bool = True
    auto_boost_threshold: float = 75.0   # Percentage (50% - 95%)
    cooldown_seconds: int = 60           # Anti-thrashing cooldown (seconds)
    check_interval_seconds: float = 3.0  # Monitoring poll rate (seconds)
    excluded_processes: List[str] = field(default_factory=lambda: [
        "chrome.exe",
        "msedge.exe",
        "firefox.exe",
        "steam.exe",
        "code.exe"
    ])
    clean_categories_enabled: List[str] = field(default_factory=lambda: [
        "user_temp",
        "win_temp",
        "win_prefetch",
        "update_cache",
        "thumbnails",
        "crash_dumps",
        "shader_cache"
    ])
    start_minimized: bool = False
    run_at_startup: bool = False
    theme: str = "dark"                  # "dark", "light", or "system"
    log_history_limit: int = 100

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "AppConfig":
        valid_keys = cls.__dataclass_fields__.keys()
        filtered = {k: v for k, v in data.items() if k in valid_keys}
        return cls(**filtered)


def get_config_path() -> str:
    """Get absolute path to config.json in the application directory."""
    if getattr(sys, "frozen", False):
        base_dir = os.path.dirname(sys.executable)
    else:
        base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, CONFIG_FILE_NAME)


def load_config() -> AppConfig:
    """Load configuration from config.json or return defaults."""
    path = get_config_path()
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                config = AppConfig.from_dict(data)
                # Sync startup registry state
                config.run_at_startup = is_startup_enabled()
                return config
        except Exception as e:
            print(f"Error loading config ({e}), using defaults.")
    config = AppConfig()
    config.run_at_startup = is_startup_enabled()
    save_config(config)
    return config


def save_config(config: AppConfig) -> bool:
    """Save configuration to config.json."""
    path = get_config_path()
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(config.to_dict(), f, indent=4)
        return True
    except Exception as e:
        print(f"Error saving config: {e}")
        return False


def is_startup_enabled() -> bool:
    """Check if the app is registered in HKCU Run registry key."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, APP_REG_NAME)
            return bool(val)
    except FileNotFoundError:
        return False
    except Exception:
        return False


def set_startup_enabled(enable: bool) -> bool:
    """Register or remove the app from Windows Startup (HKCU Run)."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_WRITE | winreg.KEY_READ) as key:
            # Clean up any legacy registry entry
            try:
                winreg.DeleteValue(key, LEGACY_REG_NAME)
            except FileNotFoundError:
                pass

            if enable:
                base_dir = os.path.dirname(os.path.abspath(__file__))
                dist_exe = os.path.join(base_dir, "dist", "WindowsPCOptimizer.exe")
                root_exe = os.path.join(base_dir, "WindowsPCOptimizer.exe")

                if getattr(sys, "frozen", False):
                    app_cmd = f'"{sys.executable}" --minimized'
                elif os.path.exists(dist_exe):
                    app_cmd = f'"{dist_exe}" --minimized'
                elif os.path.exists(root_exe):
                    app_cmd = f'"{root_exe}" --minimized'
                else:
                    main_script = os.path.join(base_dir, "main.py")
                    python_exe = sys.executable
                    app_cmd = f'"{python_exe}" "{main_script}" --minimized'

                winreg.SetValueEx(key, APP_REG_NAME, 0, winreg.REG_SZ, app_cmd)
            else:
                try:
                    winreg.DeleteValue(key, APP_REG_NAME)
                except FileNotFoundError:
                    pass
            return True
    except Exception as e:
        print(f"Failed to update Windows Startup registry: {e}")
        return False
