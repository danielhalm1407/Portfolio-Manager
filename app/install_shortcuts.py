"""Add Start-menu and desktop shortcuts for the portfolio console (Windows). Run once:

    python app/install_shortcuts.py

Creates:
  Start menu > Portfolio console        runs app/start_console.py (stop any old one, start, open)
  Start menu > Stop portfolio console   runs app/stop_console.py
  Desktop    > Portfolio console        same as the first

Each shortcut runs the SAME Python that runs this script, so run it from the environment the
console needs (venv-stats). Re-running it overwrites the shortcuts, e.g. after moving the repo.
Remove them by deleting the three .lnk files; nothing else is installed.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent
ROOT = APP.parent


def _folder(name: str) -> Path:
    # Ask Windows for the real folder: the desktop is often redirected into OneDrive, so a
    # hard-coded %USERPROFILE%\Desktop would put the shortcut where it is never seen.
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          f"[Environment]::GetFolderPath('{name}')"],
                         capture_output=True, text=True, check=True)
    return Path(out.stdout.strip())


def _shortcut(lnk: Path, script: Path, description: str) -> None:
    # ============================================================================
    # ONE .lnk FILE, written through Windows' own WScript.Shell COM object (no extra package).
    # Target: python.exe <script>, started in the repo root, which main.py's paths expect.
    # Values are passed as environment variables, not pasted into the PowerShell text, so a
    # path with spaces or quotes cannot break the command.
    # ============================================================================
    ps = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK); "
          "$s.TargetPath = $env:PY; $s.Arguments = '\"' + $env:SCRIPT + '\"'; "
          "$s.WorkingDirectory = $env:ROOT; $s.Description = $env:DESC; "
          "$s.IconLocation = $env:PY + ',0'; $s.Save()")
    env = {**os.environ, "LNK": str(lnk), "PY": sys.executable,
           "SCRIPT": str(script), "ROOT": str(ROOT), "DESC": description}
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], env=env, check=True)
    print(f"  {lnk}")


def main() -> None:
    if sys.platform != "win32":
        sys.exit("Shortcuts are a Windows feature; on other systems run app/start_console.py.")
    programs, desktop = _folder("Programs"), _folder("Desktop")
    print("Creating shortcuts:")
    _shortcut(programs / "Portfolio console.lnk", APP / "start_console.py",
              "Start the local portfolio console and open it in the browser")
    _shortcut(programs / "Stop portfolio console.lnk", APP / "stop_console.py",
              "Stop the local portfolio console")
    _shortcut(desktop / "Portfolio console.lnk", APP / "start_console.py",
              "Start the local portfolio console and open it in the browser")
    print(f"They run {sys.executable}")


if __name__ == "__main__":
    main()
