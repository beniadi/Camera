# Camera

GUI for a Basler camera (pypylon): live preview with histogram and ROI window,
camera settings, single capture and exposure burst (linear or log spaced, with
averaged frames), English / Korean.

## Run

```
pip install -r requirements.txt
python Camera_GUI.py
```

Help -> How to use (F1) in the program explains every part.

## Build the .exe

Double-click `build_exe.bat` (needs the project's `.venv`). It runs
`build_exe.py` with the settings in `auto-py-to-exe_Camera_GUI.json` and writes
one file, `output/Camera_GUI/Camera_GUI.exe`. The same JSON can be loaded in
auto-py-to-exe (Settings -> Import Config From JSON File). The .exe makes
`Config/` and `Result/` next to itself.

## Files

| File | Content |
|---|---|
| `Camera_GUI.py` | the program |
| `gui_common.py` | shared look of the GUIs (stylesheet, plot format, window size) |
| `i18n.py` | language switch (English as written in the code, Korean from `i18n_ko.py`) |
| `i18n_ko.py` | Korean texts and the Korean help page |
| `build_exe.bat`, `build_exe.py`, `auto-py-to-exe_Camera_GUI.json` | build of the single-file .exe |
| `Config/camera_gui_settings.json` | the settings of the last session (written on exit) |
| `Result/Images/YYMMDD/` | default save folder: single captures directly in it, each burst (images, CSV, plot, `.pfs`) in its own `Burst_<n>_<HHMMSS>` (number of the burst that day + start time, e.g. `Burst_1_103010`) |
