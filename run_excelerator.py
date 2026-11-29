"""
run_excelerator.py
------------------
Entry point for the packaged Excelerator.exe - a genuine desktop app, not a
"this opens your browser to localhost" launcher.

Fixes the exact problem you hit (close the window, backend keeps running,
relaunching does nothing):

  - The Streamlit server runs in a background thread of THIS SAME process,
    not a spawned child process. There is exactly one process; nothing can
    be left orphaned.
  - It's shown in a real native window (via pywebview) instead of a browser
    tab, so "close the window" is an event we can actually observe.
  - Closing that window hard-exits the whole process immediately
    (os._exit), which also takes the server thread down with it - guaranteed,
    not "hopefully the browser tells the server to stop".
  - Startup picks a free TCP port rather than a fixed one, so even if some
    older orphaned process were somehow still around, a fresh launch still
    succeeds instead of failing to bind.
  - Double-clicking the exe while Excelerator is already open doesn't spawn
    a confusing second backend - it opens a second window pointed at the
    SAME already-running server (like opening another window of any normal
    app), detected via a small PID+port lock file.

Running this directly (python run_excelerator.py) works the same way and is
the fastest way to sanity-check the launcher before packaging - see the
README's "smoke test before building" section.
"""

import json
import os
import socket
import sys
import tempfile
import threading
import time
import urllib.request

try:
    import psutil
except ImportError:  # only truly required in the frozen exe; dev machines
    psutil = None    # without it just skip the "already running" check


def resource_path(relative_path: str) -> str:
    """
    Resolve a bundled file's path.

    PyInstaller unpacks bundled data into a temp dir and records it in
    sys._MEIPASS; outside a bundle we just use this file's own directory.
    """
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


def _lock_path() -> str:
    # The lock is throwaway state, so it lives in the per-user temp folder
    # (always writable) rather than Roaming AppData, which locked-down
    # corporate machines sometimes refuse writes to.
    return os.path.join(tempfile.gettempdir(), "Excelerator.lock")


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _read_lock():
    path = _lock_path()
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None


def _write_lock(port: int) -> None:
    # Best-effort. Without a lock the only consequence is that opening the
    # exe a second time starts its own server instead of attaching to this
    # one - still works, so never let this fail startup.
    try:
        with open(_lock_path(), "w", encoding="utf-8") as f:
            json.dump({"pid": os.getpid(), "port": port}, f)
    except OSError:
        pass


def _clear_lock() -> None:
    try:
        os.remove(_lock_path())
    except OSError:
        pass


def _existing_instance_port():
    """
    Returns a port to attach to if a previous instance is genuinely still
    alive and serving, else None (meaning: start a fresh instance).
    """
    info = _read_lock()
    if not info:
        return None
    pid, port = info.get("pid"), info.get("port")
    if pid is None or port is None:
        return None
    if psutil is not None and not psutil.pid_exists(pid):
        return None  # stale lock from a process that's gone
    return port if _wait_until_healthy(port, timeout=2.0) else None


def _wait_until_healthy(port: int, timeout: float = 25.0) -> bool:
    deadline = time.time() + timeout
    url = f"http://127.0.0.1:{port}/_stcore/health"
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.3)
    return False


def _show_error(title: str, message: str) -> None:
    """Native-ish error dialog with no extra GUI dependency beyond stdlib."""
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(title, message)
        root.destroy()
    except Exception:
        # Last resort if even Tk isn't available in this environment.
        print(f"{title}: {message}")


def _run_streamlit_server(app_path: str, port: int, error_box: list) -> None:
    """Runs in a background thread for the lifetime of the process."""
    bundle_dir = os.path.dirname(app_path)
    if bundle_dir not in sys.path:
        sys.path.insert(0, bundle_dir)

    # Streamlit's bootstrap registers a SIGTERM handler on startup, which
    # Python only allows from the main thread of the main interpreter - and
    # we're deliberately running the server in a background thread so the
    # native window can own the main thread instead. We don't need that
    # handler anyway: shutdown here happens via os._exit() at the whole-
    # process level when the window closes, which bypasses Python signal
    # handling entirely. So make signal.signal a harmless no-op when called
    # somewhere it can't actually work, instead of letting it crash startup.
    import signal
    _original_signal = signal.signal

    def _safe_signal(signalnum, handler):
        try:
            return _original_signal(signalnum, handler)
        except ValueError:
            return None

    signal.signal = _safe_signal

    try:
        from streamlit.web import cli as stcli

        sys.argv = [
            "streamlit", "run", app_path,
            "--global.developmentMode=false",
            "--server.headless=true",
            f"--server.port={port}",
            "--server.address=127.0.0.1",
            "--browser.gatherUsageStats=false",
            "--server.fileWatcherType=none",
            "--client.toolbarMode=minimal",   # hides the "Deploy" button / dev menu
            "--theme.base=light",
            "--theme.primaryColor=#1F4E78",
        ]
        stcli.main(standalone_mode=False)
    except SystemExit:
        pass
    except Exception as e:
        error_box.append(str(e))


def _open_window(port: int, owns_server: bool) -> None:
    import webview

    icon_path = resource_path("excelerator.ico")
    window = webview.create_window(
        "Excelerator",
        f"http://127.0.0.1:{port}",
        width=1360,
        height=900,
        min_size=(1000, 700),
    )

    def _on_closed():
        # Hard-exit the WHOLE process immediately. If we own the server it
        # lives in a daemon thread of this same process, so nothing survives
        # this - that guarantee is the actual fix for the reported bug. If
        # we're just a second window attached to someone else's server, this
        # only ends our own small process and leaves the original untouched.
        if owns_server:
            _clear_lock()
        os._exit(0)

    window.events.closed += _on_closed

    try:
        webview.start(icon=icon_path if os.path.exists(icon_path) else None)
    except TypeError:
        # Older pywebview versions don't accept icon= here - window icon is
        # cosmetic, so just start without it rather than failing the launch.
        webview.start()


def main():
    # --- Case 1: another instance is genuinely running - attach to it ---
    existing_port = _existing_instance_port()
    if existing_port is not None:
        _open_window(existing_port, owns_server=False)
        return

    # --- Case 2: fresh start ---
    app_path = resource_path("app.py")
    if not os.path.exists(app_path):
        _show_error("Excelerator", f"Could not find app.py at:\n{app_path}")
        sys.exit(1)

    port = _find_free_port()
    _write_lock(port)

    error_box = []
    server_thread = threading.Thread(
        target=_run_streamlit_server, args=(app_path, port, error_box), daemon=True
    )
    server_thread.start()

    if not _wait_until_healthy(port):
        _clear_lock()
        detail = error_box[0] if error_box else "The local server did not respond in time."
        _show_error("Excelerator", f"Excelerator failed to start.\n\n{detail}")
        sys.exit(1)

    _open_window(port, owns_server=True)
    _clear_lock()  # belt-and-braces in case _on_closed's cleanup didn't run


if __name__ == "__main__":
    main()
