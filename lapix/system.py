"""What differs between Linux, Windows and Mac, all in one place."""
import contextlib
import os
import platform
import shutil
import subprocess
import sys

NAME = {"win32": "windows", "darwin": "mac"}.get(sys.platform, "linux")
WINDOWS, MAC = NAME == "windows", NAME == "mac"
MACHINE = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x86_64"
HERE = "mac-" + MACHINE if MAC else NAME                      # This computer's engine is in ready/HERE
ENGINES = {"linux": ["linux"], "windows": ["windows"], "mac": ["mac-arm64", "mac-x86_64"]}       # Which engines a game for a system brings along
EXE = ".exe" if WINDOWS else ""


def _folder(variable, linux, mac, windows):
    """Where programs keep things. The XDG variables count everywhere, so that a test can have folders of its own."""
    given = os.environ.get(variable)
    if given:
        return os.path.join(given, "lapix")
    if WINDOWS:
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local"), "Lapix", windows)
    return os.path.join(os.path.expanduser(mac), "Lapix") if MAC else os.path.join(os.path.expanduser(linux), "lapix")


CACHE = _folder("XDG_CACHE_HOME", "~/.cache", "~/Library/Caches", "cache")
DATA = _folder("XDG_DATA_HOME", "~/.local/share", "~/Library/Application Support", "data")
CONFIG = _folder("XDG_CONFIG_HOME", "~/.config", "~/Library/Application Support", "config")


def engine_name(where, debug=False):
    return "lapix" + "-debug" * debug + (".exe" if where == "windows" else "")


def library(name): return name + {"windows": ".dll", "mac": ".dylib"}.get(NAME, ".so")


@contextlib.contextmanager
def locked(path):
    """Only one program at a time gets through."""
    with open(path, "a+") as file:
        if WINDOWS:
            import msvcrt
            import time
            while True:
                try:
                    file.seek(0)
                    msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(0.1)
            try:
                yield
            finally:
                file.seek(0)
                msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(file, fcntl.LOCK_EX)
            yield


def pool(workers, *start):
    """Several parts of a calculation at the same time. Only Linux can simply double a running program. Elsewhere threads do it: most of the time is spent in C."""
    if NAME == "linux" and "LAPIX_THREADS" not in os.environ:
        from multiprocessing import get_context
        return get_context("fork").Pool(workers, *start)
    from multiprocessing.pool import ThreadPool
    return ThreadPool(workers, *start)


def apart():
    """For Popen: a program with all that it starts, which stop() ends together."""
    return dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP) if WINDOWS else dict(start_new_session=True)


def stop(program):
    """Ends a program that was started apart(), and what it started."""
    if program.poll() is not None:
        return
    if WINDOWS:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(program.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        import signal
        with contextlib.suppress(ProcessLookupError):
            os.killpg(program.pid, signal.SIGTERM)


def quiet():
    """For Popen and run: no input, no output, and no black window on Windows."""
    return dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **(dict(creationflags=subprocess.CREATE_NO_WINDOW) if WINDOWS else {}))


def show(folder):
    """Opens a folder in the computer's own file manager."""
    if WINDOWS:
        os.startfile(folder)
    else:
        subprocess.Popen(["open" if MAC else "xdg-open", folder], start_new_session=True, **quiet())


def chromium():
    """A browser that can show a page as a window of its own, or None."""
    if WINDOWS:
        places = [os.path.join(os.environ.get(root, ""), *rest) for rest in (("Microsoft", "Edge", "Application", "msedge.exe"), ("Google", "Chrome", "Application", "chrome.exe"))
                  for root in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
    elif MAC:
        places = ["/Applications/%s.app/Contents/MacOS/%s" % (name, name) for name in ("Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium")]
    else:
        places = [shutil.which(name) or "" for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "brave-browser", "microsoft-edge", "vivaldi")]
    return next((path for path in places if os.path.isabs(path) and os.path.isfile(path)), None)
