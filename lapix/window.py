"""The editor's own window: a page without the bars of a browser. On Linux WebKit shows it if it is there, on a Mac tools/window.swift, and otherwise Edge, Chrome
or another Chromium. Windows always has Edge."""
import os
import subprocess
import sys

from . import build, system

LOGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "editor", "static", "icon.png")
MAC_WINDOW = os.path.join(build.READY, system.HERE, "window")

# Runs in the computer's own Python, which knows its libraries
WEBKIT = r'''
import signal, sys
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gdk, GLib, Gtk, WebKit2
if sys.argv[1] == "try":
    sys.exit(0 if Gdk.Display.get_default() else 1)
GLib.set_prgname("lapix")
GLib.set_application_name("Lapix")
Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", True)
window, page = Gtk.Window(title="Lapix"), WebKit2.WebView()
window.set_default_size(1400, 880)
try:
    window.set_icon_from_file(sys.argv[2])
except GLib.Error:
    pass
how = page.get_settings()
how.set_enable_webgl(True)
how.set_javascript_can_access_clipboard(True)
how.set_enable_developer_extras(True)
back = Gdk.RGBA()
back.parse("#1d1f22")
page.set_background_color(back)
page.connect("notify::title", lambda *_: window.set_title(page.get_title() or "Lapix"))
page.connect("close", lambda *_: Gtk.main_quit())
page.connect("web-process-terminated", lambda *_: page.reload())
def allow(_, asked):
    asked.allow()
    return True
page.connect("permission-request", allow)
def leaves(_, decision, kind):
    """Other pages open in the browser."""
    if kind == WebKit2.PolicyDecisionType.RESPONSE:
        return False
    there = decision.get_navigation_action().get_request().get_uri()
    if there.startswith(HOME) or there.startswith("about:"):
        return False
    decision.ignore()
    Gtk.show_uri_on_window(None, there, Gdk.CURRENT_TIME)
    return True
HOME = sys.argv[1].split("?")[0]
page.connect("decide-policy", leaves)
asking = []
def closing(*_):
    """Asks about what isn't saved. A page's own question only comes after a click in it, so home.js is asked."""
    def answered(_, result):
        asking.clear()
        try:
            leaves = page.evaluate_javascript_finish(result).to_boolean()
        except GLib.Error:                  # There is no page
            leaves = True
        if leaves:
            Gtk.main_quit()
    if asking:                              # It doesn't answer any more
        Gtk.main_quit()
    asking.append(1)
    page.evaluate_javascript("!window.leave || leave()", -1, None, None, None, answered)
    return True
window.connect("delete-event", closing)
window.add(page)
window.show_all()
page.load_uri(sys.argv[1])
signal.signal(signal.SIGTERM, lambda *_: Gtk.main_quit())
GLib.timeout_add(500, lambda: True)         # So that Python hears the signal
Gtk.main()
'''


def show(address):
    """The program that shows the window, or None if this computer has none."""
    quiet = system.quiet()
    if system.MAC and os.path.isfile(MAC_WINDOW):
        return subprocess.Popen([MAC_WINDOW, address], **quiet)
    if system.NAME == "linux":
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        for python in dict.fromkeys(("/usr/bin/python3", sys.executable)):
            try:
                if subprocess.run([python, "-c", WEBKIT, "try"], env=env, timeout=20, **quiet).returncode == 0:
                    return subprocess.Popen([python, "-c", WEBKIT, address, LOGO], env=env, **quiet)
            except (OSError, subprocess.TimeoutExpired):
                continue
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            return None
    browser = system.chromium()
    if browser:
        # A folder of its own: otherwise it hands the page to a browser that runs already, and ends at once
        return subprocess.Popen([browser, "--app=" + address, "--user-data-dir=" + os.path.join(system.CACHE, "window"), "--no-first-run", "--no-default-browser-check", "--window-size=1400,880", "--class=lapix"], **quiet)
    return None
