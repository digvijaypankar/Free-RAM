"""
build_exe.py - Standalone executable compiler using PyInstaller with UAC Admin Manifest support.
"""

import os
import sys
import subprocess
import shutil

def build():
    print("=" * 60)
    print("Building Smart RAM Optimizer Standalone Executable (.exe)")
    print("=" * 60)

    base_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(base_dir)

    # 1. Ensure app_icon.ico exists
    icon_path = os.path.join(base_dir, "app_icon.ico")
    if not os.path.exists(icon_path):
        print("Generating application icon...")
        import create_icon
        create_icon.generate_app_icon(icon_path)

    # 2. PyInstaller command arguments
    pyinstaller_args = [
        sys.executable, "-m", "PyInstaller",
        "--noconsole",                           # Hide background console window
        "--onefile",                             # Bundle into single standalone .exe
        "--name=WindowsPCOptimizer",             # Binary output name
        f"--icon={icon_path}",                   # App icon
        "--uac-admin",                           # Request Windows UAC Administrator rights for Standby List & Prefetch
        "--collect-all=customtkinter",           # Include CustomTkinter theme assets & fonts
        "--collect-all=pystray",                 # Include pystray backends
        "--collect-all=PIL",                     # Include Pillow plugins
        "main.py"
    ]

    # Optional: include app.manifest if preferred
    manifest_path = os.path.join(base_dir, "app.manifest")
    if os.path.exists(manifest_path):
        pyinstaller_args.insert(-1, f"--manifest={manifest_path}")

    print("Running PyInstaller with arguments:")
    print(" ".join(pyinstaller_args))
    print("-" * 60)

    result = subprocess.run(pyinstaller_args)
    if result.returncode == 0:
        dist_exe = os.path.join(base_dir, "dist", "WindowsPCOptimizer.exe")
        print("\n" + "=" * 60)
        print("BUILD SUCCESSFUL!")
        print(f"Standalone Executable created at: {dist_exe}")
        if os.path.exists(dist_exe):
            size_mb = os.path.getsize(dist_exe) / (1024 * 1024)
            print(f"File Size: {size_mb:.2f} MB")
        print("=" * 60)
    else:
        print("\nPyInstaller build failed with exit code:", result.returncode)

if __name__ == "__main__":
    build()
