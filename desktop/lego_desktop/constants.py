# -*- coding: utf-8 -*-
"""Shared constants, paths, and configuration discovery for LeGO Suite Desktop."""

import json
import os
import pwd
from pathlib import Path

from PyQt6.QtGui import QColor


SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent.parent
if not (PROJECT_ROOT / "py_modules").exists() and (SCRIPT_DIR.parent / "py_modules").exists():
    PROJECT_ROOT = SCRIPT_DIR.parent

ASSETS_DIR = PROJECT_ROOT / "assets"
LOGO_ICON_PATH = ASSETS_DIR / "logo.jpg"
LOGO_UI_PATH = ASSETS_DIR / "logo_ui.png"
STICK_PATH = ASSETS_DIR / "stick.png"
PLUGIN_JSON_PATH = PROJECT_ROOT / "plugin.json"


def _load_plugin_version() -> str:
    try:
        if PLUGIN_JSON_PATH.exists():
            data = json.loads(PLUGIN_JSON_PATH.read_text(encoding="utf-8"))
            ver = str(data.get("version") or "").strip()
            if ver:
                return ver
    except Exception:
        pass
    return "0.412"


APP_VERSION = _load_plugin_version()

RPC_HOST = "127.0.0.1"
RPC_PORT = 47392
SINGLE_INSTANCE_PORT = 47393

DEFAULT_BG_COLOR = "#0e1015"
DEFAULT_CONTENT_COLOR = "#181b24"
DEFAULT_CONTENT_COLOR_2 = "#1e2433"
DEFAULT_ACCENT_COLOR = "#3b82f6"
HWDB_SENSOR_FILE = Path("/etc/udev/hwdb.d/61-sensor-local.hwdb")
HWDB_SENSOR_CONTENT = (
    "sensor:modalias:platform:HID-SENSOR-200073*\n"
    " ACCEL_MOUNT_MATRIX=1, 0, 0; 0, 1, 0; 0, 0, 1\n"
)

REMAP_OPTIONS = [
    ("remap_disabled", "DISABLED"),
    ("A", "A"),
    ("B", "B"),
    ("X", "X"),
    ("Y", "Y"),
    ("remap_lb", "LEFT_BUMPER"),
    ("remap_lt", "LEFT_TRIGGER"),
    ("remap_rb", "RIGHT_BUMPER"),
    ("remap_rt", "RIGHT_TRIGGER"),
    ("remap_l3", "LEFT_STICK_CLICK"),
    ("remap_r3", "RIGHT_STICK_CLICK"),
    ("remap_dpad_up", "DPAD_UP"),
    ("remap_dpad_down", "DPAD_DOWN"),
    ("remap_dpad_left", "DPAD_LEFT"),
    ("remap_dpad_right", "DPAD_RIGHT"),
    ("remap_view", "VIEW"),
    ("remap_menu", "MENU"),
]

RGB_MODES = ["SOLID", "DYNAMIC", "PULSE", "SPIRAL"]
CHARGE_LIMIT_STEPS = [70, 75, 80, 85, 90, 95]
FAN_TEMPS = ["10", "20", "30", "40", "50", "60", "70", "80", "90", "100"]
DEFAULT_FAN_VALUES = {
    "10": 5,
    "20": 5,
    "30": 5,
    "40": 10,
    "50": 15,
    "60": 35,
    "70": 70,
    "80": 80,
    "90": 95,
    "100": 100,
}

THEME_PRESETS = [
    ("theme_preset_0", "#0e1015", "#181b24", "#1e2433"),
    ("theme_preset_1", "#000000", "#121216", "#1a1a24"),
    ("theme_preset_2", "#091326", "#132342", "#1b345f"),
    ("theme_preset_3", "#1c0b10", "#2e141d", "#421a28"),
    ("theme_preset_4", "#081c15", "#123026", "#184234"),
    ("theme_preset_5", "#1c1e24", "#2a2e39", "#383e4d"),
]


def get_real_user_info() -> tuple[Path, int, int]:
    """Return (home_dir, uid, gid) of the real desktop user even when elevated via pkexec/sudo."""
    pkexec_uid = os.environ.get("PKEXEC_UID")
    if pkexec_uid:
        try:
            pw = pwd.getpwuid(int(pkexec_uid))
            return Path(pw.pw_dir), pw.pw_uid, pw.pw_gid
        except Exception:
            pass
    sudo_user = os.environ.get("SUDO_USER")
    if sudo_user:
        try:
            pw = pwd.getpwnam(sudo_user)
            return Path(pw.pw_dir), pw.pw_uid, pw.pw_gid
        except Exception:
            pass
    return Path.home(), os.getuid(), os.getgid()


def get_real_user_home() -> Path:
    return get_real_user_info()[0]


def find_settings_dir() -> Path:
    env_dir = os.environ.get("DECKY_PLUGIN_SETTINGS_DIR")
    if env_dir:
        p = Path(env_dir)
        if p.exists() or p.parent.exists():
            return p

    real_home = get_real_user_home()
    candidates = [
        real_home / "homebrew" / "settings" / "LeGO Suite",
        Path.home() / "homebrew" / "settings" / "LeGO Suite",
    ]
    if os.geteuid() == 0:
        candidates.extend(sorted(Path("/home").glob("*/homebrew/settings/LeGO Suite")))
    candidates.append(real_home / ".config" / "lego-suite")
    for c in candidates:
        if (c / "settings.json").exists():
            return c
    for c in candidates:
        if c.parent.exists():
            try:
                c.mkdir(parents=True, exist_ok=True)
                return c
            except Exception:
                pass
    fallback = real_home / ".config" / "lego-suite"
    try:
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback
    except OSError:
        tmp_fb = Path("/tmp/lego-suite-settings")
        tmp_fb.mkdir(parents=True, exist_ok=True)
        return tmp_fb


def find_rpc_token_candidates(settings_dir: Path) -> list[Path]:
    real_home = get_real_user_home()
    candidates = [
        PROJECT_ROOT / ".rpc_token",
        settings_dir / ".rpc_token",
        real_home / "homebrew" / "plugins" / "LeGO Suite" / ".rpc_token",
        real_home / "homebrew" / "plugins" / "LeGO-Suite" / ".rpc_token",
        real_home / "homebrew" / "settings" / "LeGO Suite" / ".rpc_token",
    ]
    if os.geteuid() == 0:
        candidates.extend(sorted(Path("/home").glob("*/homebrew/plugins/LeGO Suite/.rpc_token")))
        candidates.extend(sorted(Path("/home").glob("*/homebrew/plugins/LeGO-Suite/.rpc_token")))
        candidates.extend(sorted(Path("/home").glob("*/homebrew/settings/LeGO Suite/.rpc_token")))
    seen = set()
    unique = []
    for p in candidates:
        if p not in seen:
            seen.add(p)
            unique.append(p)
    return unique


SETTINGS_DIR = find_settings_dir()
SETTINGS_FILE = SETTINGS_DIR / "settings.json"
TDP_FILE = SETTINGS_DIR / "tdp.json"


def lighten_hex(hex_color: str, factor: float = 1.25) -> str:
    c = QColor(hex_color)
    if not c.isValid():
        c = QColor(DEFAULT_CONTENT_COLOR)
    r = min(255, int(c.red() * factor + 14))
    g = min(255, int(c.green() * factor + 14))
    b = min(255, int(c.blue() * factor + 14))
    return f"#{r:02x}{g:02x}{b:02x}"
