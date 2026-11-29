# -*- coding: utf-8 -*-
"""Wayland / KWin (KDE Plasma 6) and X11 window management helpers."""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PyQt6.QtWidgets import QApplication


def is_wayland_platform() -> bool:
    """Return True if the active Qt platform is native Wayland."""
    try:
        app = QApplication.instance()
        if app is not None:
            return "wayland" in (app.platformName() or "").lower()
    except Exception:
        pass
    return "WAYLAND_DISPLAY" in os.environ and os.environ.get("QT_QPA_PLATFORM", "").lower() != "xcb"


def _has_kwin_dbus() -> bool:
    return shutil.which("qdbus6") is not None or shutil.which("qdbus") is not None


def _qdbus_bin() -> str:
    return shutil.which("qdbus6") or shutil.which("qdbus") or "qdbus6"


def _run_kwin_script(js_code: str, script_name: str = "lego_suite_wm") -> bool:
    """
    Execute a short one-shot KWin script via D-Bus on KDE Plasma 6 Wayland
    to position or configure our window without needing XWayland/xprop.
    """
    if not _has_kwin_dbus():
        return False

    qdbus = _qdbus_bin()
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix=f"{script_name}_",
            suffix=".js",
            delete=False,
        ) as tmp:
            tmp.write(js_code)
            tmp_path = Path(tmp.name)

        subprocess.run(
            [qdbus, "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting.unloadScript", script_name],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=1.5,
        )
        res = subprocess.run(
            [qdbus, "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting.loadScript", str(tmp_path), script_name],
            capture_output=True,
            text=True,
            check=False,
            timeout=1.5,
        )
        script_id = (res.stdout or "").strip()
        if res.returncode != 0 or not script_id or script_id == "-1":
            return False

        subprocess.run(
            [qdbus, "org.kde.KWin", f"/Scripting/Script{script_id}", "org.kde.kwin.Script.run"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=1.5,
        )
        subprocess.run(
            [qdbus, "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting.unloadScript", script_name],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=1.5,
        )
        return True
    except Exception:
        return False
    finally:
        if tmp_path:
            try:
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass


def kwin_configure_window(
    x: int | None = None,
    y: int | None = None,
    w: int | None = None,
    h: int | None = None,
    skip_taskbar: bool | None = None,
    keep_above: bool | None = None,
) -> bool:
    """
    Apply geometry, skipTaskbar, and keepAbove to the LeGO Suite window on KDE Plasma 6 Wayland
    using KWin Scripting D-Bus API. Returns False if not on KWin/Wayland.
    """
    if not is_wayland_platform():
        return False

    actions = []
    if keep_above is not None:
        actions.append(f"w.keepAbove = {'true' if keep_above else 'false'};")
    if skip_taskbar is not None:
        val = "true" if skip_taskbar else "false"
        actions.append(f"w.skipTaskbar = {val};")
        actions.append(f"w.skipPager = {val};")
    if x is not None and y is not None and w is not None and h is not None:
        actions.append(f"w.frameGeometry = {{ x: {int(x)}, y: {int(y)}, width: {int(w)}, height: {int(h)} }};")

    if not actions:
        return True

    js = (
        "var clients = workspace.windowList ? workspace.windowList() : workspace.clientList();\n"
        "for (var i = 0; i < clients.length; i++) {\n"
        "  var w = clients[i];\n"
        "  var cls = String(w.resourceClass || '').toLowerCase();\n"
        "  var cap = String(w.caption || '');\n"
        "  if (cls === 'lego-suite-desktop' || cap.indexOf('LeGO Suite') === 0) {\n"
        "    " + "\n    ".join(actions) + "\n"
        "  }\n"
        "}\n"
    )
    return _run_kwin_script(js)


def set_window_skip_taskbar(win_id: str, skip: bool) -> None:
    """Hide/show window in taskbar on both native Wayland (KWin D-Bus) and X11/XWayland (xprop)."""
    if is_wayland_platform():
        kwin_configure_window(skip_taskbar=skip)
        return

    if not win_id or win_id == "0":
        return
    try:
        if skip:
            subprocess.run(
                ["xprop", "-id", win_id, "-f", "_NET_WM_STATE", "32a", "-set", "_NET_WM_STATE", "_NET_WM_STATE_SKIP_TASKBAR"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        else:
            subprocess.run(
                ["xprop", "-id", win_id, "-remove", "_NET_WM_STATE"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
    except Exception:
        pass
