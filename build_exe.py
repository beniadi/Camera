"""Build output\\Camera_GUI\\Camera_GUI.exe with PyInstaller.

Reads the same settings auto-py-to-exe uses (auto-py-to-exe_Camera_GUI.json),
so the GUI tool and this script always build the same .exe.  Run it from the
project's .venv (build_exe.bat does that on double-click).
"""
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "auto-py-to-exe_Camera_GUI.json")
OUT_DIR = os.path.join(HERE, "output", "Camera_GUI")
WORK_DIR = os.path.join(HERE, "build")

# auto-py-to-exe optionDest -> PyInstaller flag
FLAGS = {
    "noconfirm": "--noconfirm", "onefile": "--onefile", "clean_build": "--clean",
    "name": "--name", "icon_file": "--icon", "hiddenimports": "--hidden-import",
    "excludes": "--exclude-module", "collect_all": "--collect-all",
    "collect_data": "--collect-data", "collect_binaries": "--collect-binaries",
    "datas": "--add-data", "binaries": "--add-binary",
}


def pyinstaller_args(cfg):
    script, args = None, []
    for opt in cfg["pyinstallerOptions"]:
        dest, value = opt["optionDest"], opt["value"]
        if dest == "filenames":
            script = os.path.join(HERE, value)
        elif dest == "console":
            args.append("--console" if value else "--windowed")
        elif dest in FLAGS:
            if value is True:
                args.append(FLAGS[dest])
            elif value not in (False, None, ""):
                args += [FLAGS[dest], str(value)]
        else:
            print("ignored option:", dest)
    manual = cfg.get("nonPyinstallerOptions", {}).get("manualArguments", "")
    args += manual.split()
    args += ["--distpath", OUT_DIR, "--workpath", WORK_DIR, "--specpath", WORK_DIR]
    return args + [script]


def main():
    with open(CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    if cfg.get("nonPyinstallerOptions", {}).get("increaseRecursionLimit"):
        sys.setrecursionlimit(5000)
    try:
        import PyInstaller.__main__
    except ImportError:
        print("PyInstaller is not installed in this Python:\n  %s -m pip install pyinstaller" % sys.executable)
        return 1
    args = pyinstaller_args(cfg)
    print("pyinstaller " + " ".join(args))
    PyInstaller.__main__.run(args)
    shutil.rmtree(WORK_DIR, ignore_errors=True)
    exe = os.path.join(OUT_DIR, "Camera_GUI.exe")
    print("\nDone: %s" % exe if os.path.exists(exe) else "\nBuild failed: no .exe")
    return 0 if os.path.exists(exe) else 1


if __name__ == "__main__":
    sys.exit(main())
