"""Start (or restart) the local portfolio console, then open it in the browser.

    python app/start_console.py

WHAT IT DOES
------------
1. Stops any console already running on 127.0.0.1:8050 (app/stop_console.py), so the page
   always serves the code as it is on disk now, never an old process's copy.
2. Opens http://127.0.0.1:8050 in the default browser as soon as the console answers.
3. Runs app/main.py in THIS window. Ctrl+C (or closing the window) stops it; running this
   script again restarts it.

Works from any folder and with any activated environment: it runs main.py with the same Python
that runs this script, from the repo root, which is what main.py's relative paths expect.
"""

from __future__ import annotations

import os
import runpy
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

# The app folder on the path, so stop_console imports whether this is run from the repo root,
# from app/, or from a Start-menu shortcut.
APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP))

from stop_console import PORT, stop  # noqa: E402

URL = f"http://127.0.0.1:{PORT}/"


def _open_when_ready(timeout: float = 120.0) -> None:
    # ============================================================================
    # OPEN THE BROWSER ONCE THE CONSOLE IS LISTENING.
    # Runs on a daemon thread while main.py starts on the main thread: the first load reads every
    # price file and can take 20-30 seconds, and a browser opened before the port answers shows
    # "can't reach this page". Gives up quietly after `timeout`.
    # ============================================================================
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            # A plain TCP connect: succeeds the moment the server accepts connections.
            with socket.create_connection(("127.0.0.1", PORT), timeout=1):
                webbrowser.open(URL)
                return
        except OSError:
            time.sleep(1)


def main() -> None:
    # Step 1: free the port. If something that is not the console holds it, stop here rather
    # than fail later with a confusing "address already in use".
    if not stop():
        print(f"Port {PORT} is busy with another program; close it and run this again.")
        sys.exit(1)
    # Step 2: the browser opener, in the background.
    threading.Thread(target=_open_when_ready, daemon=True).start()
    print(f"Starting the console at {URL}  (Ctrl+C to stop)")
    # Step 3: run main.py as if started with `python app/main.py` from the repo root:
    # same interpreter, __name__ == "__main__" so its app.run(...) line executes.
    os.chdir(APP.parent)
    sys.argv = [str(APP / "main.py")]
    runpy.run_path(str(APP / "main.py"), run_name="__main__")


if __name__ == "__main__":
    main()
