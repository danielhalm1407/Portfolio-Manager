"""The view-only switch for the hosted console (plan 20-01): with CONSOLE_READ_ONLY on, nothing is
saved, no job starts and no order is sent.

Two halves. The first scans the code under app/ for anything that writes or starts work, so a new
save button cannot be added without the switch covering it. The second calls every writer with the
switch on, while every way of writing is rigged to fail the test, so even a broken switch could not
touch a real file or reach a broker from here.
"""

import ast
import os
import pathlib
import subprocess
import sys
import threading
from types import SimpleNamespace

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = ROOT / "app"
sys.path[:0] = [str(APP), str(ROOT / "src")]

import console_data as data  # noqa: E402
from components import orders_panel  # noqa: E402

from portutils.utils import config  # noqa: E402

# Run by hand on the PC and never loaded by the website: they start, stop or install the console.
LAUNCHERS = {"install_shortcuts.py", "start_console.py", "stop_console.py"}
# Functions outside console_data that start work, and refuse with a check of their own.
OWN_CHECK = {"start_job", "start_daily_rebalance"}
# Calls that change a file or start something, by the last part of the name being called.
WRITE_CALLS = {"write_text", "write_bytes", "to_csv", "to_parquet", "to_excel", "to_pickle", "unlink",
               "rmdir", "mkdir", "makedirs", "touch", "rmtree", "copyfile", "copy2", "move",
               "Popen", "check_call", "check_output", "system", "Thread", "Process"}


def _writes(call: ast.Call) -> bool:
    name = call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, "id", "")
    if name in WRITE_CALLS:
        return True
    if name == "run":                                    # subprocess.run, but not app.run
        return isinstance(call.func, ast.Attribute) and getattr(call.func.value, "id", "") == "subprocess"
    if name == "open":                                   # open(path, "w") or path.open("a")
        words = [a.value for a in [*call.args, *(k.value for k in call.keywords)]
                 if isinstance(a, ast.Constant) and isinstance(a.value, str)]
        return any(set(w) <= set("rwaxbt+") and set(w) & set("wax+") for w in words)
    return False


def _marked(fn) -> bool:
    return any(isinstance(d, ast.Call) and getattr(d.func, "id", "") == "_writer"
               for d in getattr(fn, "decorator_list", []))


def _unguarded(source: str) -> list[str]:
    # Top-level statements only: a nested function counts as part of the one that holds it.
    return [getattr(node, "name", f"line {node.lineno}") for node in ast.parse(source).body
            if any(isinstance(n, ast.Call) and _writes(n) for n in ast.walk(node))
            and not _marked(node) and getattr(node, "name", "") not in OWN_CHECK]


def _marked_writers() -> set[str]:
    return {n.name for n in ast.parse((APP / "console_data.py").read_text(encoding="utf-8")).body if _marked(n)}


def test_nothing_in_the_console_writes_without_the_switch():
    found = {p.relative_to(APP).as_posix(): names for p in APP.rglob("*.py")
             if p.name not in LAUNCHERS and (names := _unguarded(p.read_text(encoding="utf-8")))}
    assert found == {}, "mark these with @_writer (app/console_data.py)"


@pytest.mark.parametrize("line", ['p.write_text("x")', 'p.open("a")', 'open(p, mode="w")', "subprocess.run([])",
                                  "threading.Thread(target=f).start()"])
def test_the_scan_notices_an_unmarked_writer(line):
    # The scan above passes by finding nothing, so prove that it can find something.
    assert _unguarded(f"def save_it(p):\n    {line}") == ["save_it"]
    assert _unguarded(f"@_writer()\ndef save_it(p):\n    {line}") == []
    assert _unguarded('def read_it(p):\n    return p.open("r"), open(p, encoding="utf-8"), df.rename("a")') == []


# One call for each marked writer: its arguments, and what a refusal returns (None: it raises).
NO = config.READ_ONLY_MESSAGE
SPEC = SimpleNamespace(job_id="job-x", kind="add-calls", label="x", sub_themes=[], to_json=lambda: "{}")
WRITERS = {
    "save_theme_overrides": (({}, {}), None),
    "save_views": (([],), None),
    "save_user_portfolio": ((SimpleNamespace(name="x"),), None),
    "append_score_row": ((SimpleNamespace(to_json=dict),), None),
    "save_summary_version": (("row", "text"), None),
    "_append_jsonl": ((ROOT / "data" / "never.jsonl", {}), None),
    "set_text_approved": (("summary", "row", "text", True), None),
    "save_justification": (("key", "text"), None),
    "refresh_prices": ((["SPY"],), (False, NO)),
    "refresh_reference_levels": ((), NO),
    "start_scoring_job": ((SPEC,), (False, NO)),
    "ask_to_score": ((SPEC, 1), (None, NO)),
}


@pytest.fixture
def read_only(monkeypatch):
    # Switch on, and every route to a file, a process or a thread fails the test if it is reached.
    def reached(*_a, **_k):
        raise AssertionError("a writer ran with the switch on")
    real_open = pathlib.Path.open
    monkeypatch.setattr(config, "CONSOLE_READ_ONLY", True)
    monkeypatch.setattr(pathlib.Path, "open", lambda self, mode="r", *a, **k: (
        reached() if set(mode) & set("wax+") else real_open(self, mode, *a, **k)))
    for owner, name in [(pathlib.Path, "write_text"), (pathlib.Path, "mkdir"), (subprocess, "Popen"),
                        (subprocess, "run"), (threading.Thread, "start")]:
        monkeypatch.setattr(owner, name, reached)


def test_every_marked_writer_is_tried_here():
    assert _marked_writers() == set(WRITERS)


@pytest.mark.parametrize("name", WRITERS)
def test_a_writer_refuses(read_only, name):
    args, refusal = WRITERS[name]
    if refusal is None:
        with pytest.raises(config.ReadOnlyError, match=NO):
            getattr(data, name)(*args)
    else:
        assert getattr(data, name)(*args) == refusal


def test_no_order_job_starts(read_only):
    before = dict(orders_panel.JOB)
    assert orders_panel.start_job("Execute now", do_send=True, now=True) is False
    assert orders_panel.JOB == before


def test_with_the_switch_off_a_save_goes_through(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "CONSOLE_READ_ONLY", False)
    monkeypatch.setattr(data, "JUSTIFICATIONS", tmp_path / "j.jsonl")
    data.save_justification("key", "text")
    assert '"text": "text"' in (tmp_path / "j.jsonl").read_text(encoding="utf-8")


# The whole app, loaded as the website loads it: a fresh Python with only the environment set.
_APP_CHECK = """
import json, os, pathlib, sys, threading
sys.path[:0] = [r"{root}", r"{src}"]
from app import main
from portutils.utils import config

print("switch", config.CONSOLE_READ_ONLY)
main.start_daily_rebalance()
print("rebalance", any(t.name == "daily-rebalance" for t in threading.enumerate()))
print("popup", "view-only-note" in json.dumps(main.app.layout.to_plotly_json(), default=lambda o: o.to_plotly_json()))
if config.CONSOLE_READ_ONLY:
    # Press two real buttons through the web address a browser uses: Save as, and Refresh orders.
    client = main.server.test_client()
    client.get("/_dash-layout")
    def press(button, func):
        key, cb = next((k, c) for k, c in main.app.callback_map.items()
                       if any(i["id"] == button for i in c["inputs"]) and func in k)
        outs = [dict(zip(("id", "property"), o.rsplit(".", 1))) for o in key.strip(".").split("...")]
        fill = lambda i, v=None: [] if i["id"].startswith("{{") else dict(i, value=v)
        body = dict(output=key, outputs=outs if key.startswith("..") else outs[0],
                    inputs=[fill(i, 1 if i["id"] == button else None) for i in cb["inputs"]],
                    state=[fill(i, {{"view-saveas-name": "x"}}.get(i["id"])) for i in cb["state"]],
                    changedPropIds=[button + ".n_clicks"])
        r = client.post("/_dash-update-component", json=body)
        return r.status_code, r.get_data(as_text=True)
    print("saveas", *press("view-saveas", "view"))
    print("orders", *press("orders-refresh-btn", "orders-job"))
"""


def _load_app(value: str) -> str:
    code = _APP_CHECK.format(root=ROOT, src=ROOT / "src")
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120,
                          env={**os.environ, "CONSOLE_READ_ONLY": value, "PYTHONIOENCODING": "utf-8"})
    assert done.returncode == 0, done.stderr[-2000:]
    return done.stdout


def test_the_website_answers_view_only():
    out = _load_app("1")
    assert "switch True" in out and "rebalance False" in out and "popup True" in out
    # A refused save opens the pop-up; a refused order says so in the panel's status line.
    saveas = next(line for line in out.splitlines() if line.startswith("saveas"))
    assert '"view-only-note"' in saveas and '"displayed":true' in saveas.replace(" ", "")
    assert NO in next(line for line in out.splitlines() if line.startswith("orders"))


@pytest.mark.parametrize("value, on", [("", False), ("0", False), ("off", False), ("1", True), ("yess", True)])
def test_only_a_plain_off_word_turns_the_switch_off(value, on):
    # A mistyped value must lock the site, not open it.
    done = subprocess.run([sys.executable, "-c", "from portutils.utils import config; print(config.CONSOLE_READ_ONLY)"],
                          capture_output=True, text=True, timeout=60, env={
                              **os.environ, "CONSOLE_READ_ONLY": value, "PYTHONPATH": str(ROOT / "src")})
    assert done.stdout.strip() == str(on), done.stderr[-500:]
