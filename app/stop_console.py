"""Stop the local portfolio console: whatever console process is listening on 127.0.0.1:8050.

    python app/stop_console.py

WHY THIS EXISTS
---------------
The console (app/main.py) is sometimes started in the background, with no terminal to press
Ctrl+C in, and an old process keeps serving old code until it is stopped. This finds the process
by the port it listens on and stops it.

SAFETY: it only stops a process whose command line runs this repo's console (``app/main.py`` or
``start_console.py``). Anything else on port 8050 is reported and left alone, so this can never
end an unrelated program that happens to use the same port.
"""

from __future__ import annotations

import sys

import psutil

# The console's address, as app/main.py binds it.
PORT = 8050
# Markers of a console process in its command line. Both slash styles: Windows shortcuts and
# shells pass "app\main.py", bash passes "app/main.py".
MARKERS = ("main.py", "start_console.py")


def console_processes(port: int = PORT) -> tuple[list[psutil.Process], list[str]]:
    # ============================================================================
    # WHO IS LISTENING ON THE PORT. Returns (console processes, descriptions of anything else).
    # Called by stop() below and by start_console.py before it starts a fresh console.
    # ============================================================================
    ours, others = [], []
    seen = set()
    for conn in psutil.net_connections(kind="tcp"):
        # Only listening sockets on our port; a browser's connection TO the console is not it.
        if conn.status != psutil.CONN_LISTEN or not conn.laddr or conn.laddr.port != port:
            continue
        if conn.pid is None or conn.pid in seen:
            continue
        seen.add(conn.pid)
        try:
            proc = psutil.Process(conn.pid)
            cmd = " ".join(proc.cmdline())
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            others.append(f"pid {conn.pid} (details not readable)")
            continue
        # A console is a python process running one of our entry points.
        is_console = "python" in proc.name().lower() and any(m in cmd.replace("\\", "/")
                                                              for m in MARKERS)
        (ours.append(proc) if is_console else others.append(f"pid {conn.pid}: {cmd}"))
    return ours, others


def stop(port: int = PORT, quiet: bool = False) -> bool:
    # ============================================================================
    # STOP EVERY CONSOLE PROCESS ON THE PORT. Returns True when the port is free afterwards.
    # Polite first (terminate), forceful only if a process has not exited after 5 seconds.
    # ============================================================================
    say = (lambda *_: None) if quiet else print
    ours, others = console_processes(port)
    for proc in ours:
        say(f"Stopping console (pid {proc.pid})...")
        proc.terminate()
    # Wait for them to exit; kill any that ignore the polite request.
    _, alive = psutil.wait_procs(ours, timeout=5)
    for proc in alive:
        proc.kill()
    psutil.wait_procs(alive, timeout=5)
    if others:
        # Not ours: report it and leave it running.
        say(f"Port {port} is used by something that is not the console; left running:")
        for line in others:
            say("  " + line)
        return False
    say("Console stopped." if ours else f"No console was running on port {port}.")
    return True


if __name__ == "__main__":
    sys.exit(0 if stop() else 1)
