@echo off
rem Double-click to build output\Camera_GUI\Camera_GUI.exe
rem (settings: auto-py-to-exe_Camera_GUI.json, script: build_exe.py)
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Cannot find .venv\Scripts\python.exe in %~dp0
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -c "import PyInstaller" 2>nul || ".venv\Scripts\python.exe" -m pip install pyinstaller
".venv\Scripts\python.exe" build_exe.py
echo.
pause
