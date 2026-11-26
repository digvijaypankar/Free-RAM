@echo off
title Building Windows PC Optimizer Executable
echo ========================================================
echo Installing Requirements and Building Standalone .EXE
echo ========================================================
python -m pip install -r requirements.txt
python build_exe.py
pause
