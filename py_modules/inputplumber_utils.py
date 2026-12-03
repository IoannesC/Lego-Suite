import os
import re
import subprocess
import time
import json
import yaml

try:
    import decky_plugin
except ImportError:
    class _DummyDecky:
        class logger:
            @staticmethod
            def info(*args): print("[INFO]", *args)
            @staticmethod
            def error(*args): print("[ERROR]", *args)
            @staticmethod
            def warning(*args): print("[WARN]", *args)
            @staticmethod
            def debug(*args): pass
    decky_plugin = _DummyDecky()

STATE_FILE = f"/tmp/.inputplumber_{os.getuid()}.state"
ACTIVE_PROFILE_TMP = f"/tmp/legosuite_active_profile_{os.getuid()}.yaml"
DEFAULT_SYSTEM_PROFILE = "/usr/share/inputplumber/profiles/default.yaml"
PROFILES_DIR = os.path.join(os.path.dirname(__file__), "inputplumber_profiles")

_BUSCTL_DEST = "org.shadowblip.InputPlumber"
_BUSCTL_PATH_DEFAULT = "/org/shadowblip/InputPlumber/CompositeDevice0"
_BUSCTL_IFACE = "org.shadowblip.Input.CompositeDevice"

CONTROLLER_MODES = [
    {"data": "default", "label_es": "Por Defecto (Nativo Legion Go)", "label_en": "Default (Native Legion Go)"},
    {"data": "xbox-elite", "label_es": "Xbox Elite", "label_en": "Xbox Elite"},
    {"data": "xbox-series", "label_es": "Xbox Series X|S", "label_en": "Xbox Series X|S"},
    {"data": "ds5", "label_es": "PlayStation DualSense (PS5)", "label_en": "PlayStation DualSense (PS5)"},
    {"data": "ds5-edge", "label_es": "PlayStation DualSense Edge", "label_en": "PlayStation DualSense Edge"},
    {"data": "deck-uhid", "label_es": "Steam Deck (Virtual)", "label_en": "Steam Deck (Virtual)"},
    {"data": "hori-steam", "label_es": "Hori Steam Controller", "label_en": "Hori Steam Controller"},
    {"data": "8bitdo-u2", "label_es": "8BitDo Ultimate 2", "label_en": "8BitDo Ultimate 2"},
]

def _get_env():
    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = ""
    return env

def _get_settings_candidates() -> list:
    candidates = []
    env_dir = os.environ.get("DECKY_PLUGIN_SETTINGS_DIR")
    if env_dir:
        candidates.append(os.path.join(env_dir, "settings.json"))
    candidates.extend([
        os.path.expanduser("~/homebrew/settings/LeGO Suite/settings.json"),
        os.path.expanduser("~/.config/lego-suite/settings.json"),
        "/tmp/lego-suite-settings/settings.json"
    ])
    if os.geteuid() == 0:
        import glob as _glob
        for p in sorted(_glob.glob("/home/*/homebrew/settings/LeGO Suite/settings.json")):
            if p not in candidates:
                candidates.append(p)
        for p in sorted(_glob.glob("/home/*/.config/lego-suite/settings.json")):
            if p not in candidates:
                candidates.append(p)
    return candidates

def _read_setting(key: str, default=None):
    try:
        import plugin_settings
        saved = plugin_settings.get_saved_settings()
        if isinstance(saved, dict) and key in saved:
            return saved.get(key)
    except Exception:
        pass

    for path in _get_settings_candidates():
        try:
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if key in data:
                        return data.get(key)
        except Exception:
            pass
    return default

def _write_setting(key: str, value) -> bool:
    success = False
    try:
        import plugin_settings
        plugin_settings.set_setting(key, value)
        success = True
    except Exception:
        pass

    candidates = _get_settings_candidates()
    written_any = False
    for path in candidates:
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                data[key] = value
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=4)
                written_any = True
                success = True
            except Exception as e:
                decky_plugin.logger.error(f"Error updating setting in {path}: {e}")

    if not written_any and candidates:
        for primary in candidates:
            try:
                os.makedirs(os.path.dirname(primary), exist_ok=True)
                data = {}
                if os.path.isfile(primary):
                    try:
                        with open(primary, "r", encoding="utf-8") as f:
                            data = json.load(f)
                    except Exception:
                        pass
                data[key] = value
                with open(primary, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=4)
                success = True
                break
            except Exception as e:
                decky_plugin.logger.warning(f"Could not write to candidate {primary}: {e}")
                continue

    return success

def is_service_active() -> bool:
    try:
        res = subprocess.run(["systemctl", "is-active", "inputplumber"], capture_output=True, text=True, check=False)
        return res.stdout.strip() == "active"
    except Exception:
        return False

def get_composite_device_paths() -> list:
    paths = []
    try:
        res = subprocess.run(
            ["busctl", "tree", _BUSCTL_DEST, "--no-pager"],
            capture_output=True, text=True, check=False, timeout=1.5, env=_get_env()
        )
        if res.returncode == 0:
            for line in res.stdout.splitlines():
                idx = line.find("/org/shadowblip/InputPlumber/CompositeDevice")
                if idx != -1:
                    clean_path = line[idx:].strip()
                    if clean_path and clean_path not in paths:
                        paths.append(clean_path)
    except Exception:
        pass
    if not paths:
        paths = [_BUSCTL_PATH_DEFAULT]
    return paths

def is_dbus_ready() -> bool:
    paths = get_composite_device_paths()
    path = paths[0] if paths else _BUSCTL_PATH_DEFAULT
    try:
        res = subprocess.run(
            ["busctl", "get-property", _BUSCTL_DEST, path, _BUSCTL_IFACE, "ProfileName"],
            capture_output=True, text=True, check=False, timeout=1.5, env=_get_env()
        )
        return res.returncode == 0
    except Exception:
        return False

def get_current_mode() -> str:
    mode = _read_setting("inputPlumberMode")
    if mode:
        return mode

    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                m = f.read().strip()
                if m:
                    return m
        except Exception:
            pass
    return "default"

def set_controller_mode(mode: str) -> bool:
    try:
        decky_plugin.logger.info(f"Setting InputPlumber controller mode: {mode}")
        _write_setting("inputPlumberMode", mode)

        target_gamepad = "xbox-elite" if mode == "default" else mode
        ok = False

        if os.path.isfile("/usr/bin/inputplumber"):
            try:
                paths = get_composite_device_paths()
                for idx in range(max(1, len(paths))):
                    res = subprocess.run(
                        ["/usr/bin/inputplumber", "device", str(idx), "targets", "set", target_gamepad, "mouse", "keyboard", "touchpad"],
                        capture_output=True, text=True, check=False, timeout=3.0, env=_get_env()
                    )
                    if res.returncode == 0:
                        ok = True
            except Exception as e:
                decky_plugin.logger.warning(f"CLI targets set note: {e}")

        if not ok:
            paths = get_composite_device_paths()
            args = f'4 "{target_gamepad}" mouse keyboard touchpad'
            for path in paths:
                cmd = f'busctl call {_BUSCTL_DEST} {path} {_BUSCTL_IFACE} SetTargetDevices "as" {args}'
                res = subprocess.run(cmd, shell=True, check=False, capture_output=True, text=True, env=_get_env())
                if res.returncode == 0:
                    ok = True
                else:
                    decky_plugin.logger.error(f"busctl error setting mode on {path}: {res.stderr}")

        if mode == "default":
            if os.path.exists(STATE_FILE):
                try:
                    os.remove(STATE_FILE)
                except Exception:
                    pass
        else:
            try:
                with open(STATE_FILE, "w") as f:
                    f.write(mode)
            except Exception:
                pass

        apply_active_profiles()
        return ok
    except Exception as e:
        decky_plugin.logger.error(f"Error set_controller_mode {mode}: {e}")
        return False

def load_preset_profiles() -> list:
    profiles = []
    if not os.path.isdir(PROFILES_DIR):
        return profiles
    for filename in sorted(os.listdir(PROFILES_DIR)):
        if not filename.endswith(".yaml"):
            continue
        p_id = filename.replace(".yaml", "")
        p_path = os.path.join(PROFILES_DIR, filename)
        try:
            with open(p_path, "r") as f:
                data = yaml.safe_load(f)
            name = data.get("name", p_id)
            desc = data.get("description", "")
            profiles.append({
                "id": p_id,
                "name": name,
                "name_es": data.get("name_es", name),
                "name_en": data.get("name_en", name),
                "description": desc,
                "description_es": data.get("description_es", desc),
                "description_en": data.get("description_en", desc),
                "isPreset": True,
            })
        except Exception as e:
            decky_plugin.logger.error(f"Failed loading profile {filename}: {e}")
    return profiles

ACTIVE_PROFILE_NAME = "LeGO Suite Active Profile"
MENU_SWAP_CONFLICTS = {
    "swap_menu_buttons": {"swap_select_start", "swap_guide_quickaccess"},
    "swap_select_start": {"swap_menu_buttons"},
    "swap_guide_quickaccess": {"swap_menu_buttons"},
}

def sanitize_profile_ids(active_profile_ids: list) -> list:
    if not isinstance(active_profile_ids, list):
        return []
    cleaned = []
    for pid in active_profile_ids:
        if not isinstance(pid, str) or not pid:
            continue
        conflicts = MENU_SWAP_CONFLICTS.get(pid, set())
        cleaned = [existing for existing in cleaned if existing not in conflicts and existing != pid]
        cleaned.append(pid)
    return cleaned

def get_active_profiles() -> list:
    active = _read_setting("inputPlumberActiveProfiles")
    if isinstance(active, list):
        return sanitize_profile_ids(active)
    return []

def set_active_profiles(active_profile_ids: list) -> bool:
    profile_list = sanitize_profile_ids(list(active_profile_ids) if active_profile_ids is not None else [])
    decky_plugin.logger.info(f"Setting active profiles: {profile_list}")
    _write_setting("inputPlumberActiveProfiles", profile_list)
    return apply_active_profiles(profile_list)

def apply_active_profiles(active_profile_ids: list = None) -> bool:
    if active_profile_ids is None:
        active_profile_ids = get_active_profiles()
    else:
        active_profile_ids = sanitize_profile_ids(active_profile_ids)

    decky_plugin.logger.info(f"Applying active profiles to InputPlumber: {active_profile_ids}")
    paths = get_composite_device_paths()

    if not active_profile_ids:
        default_path = DEFAULT_SYSTEM_PROFILE if os.path.isfile(DEFAULT_SYSTEM_PROFILE) else None
        overall_ok = False
        for path in paths:
            path_ok = False
            if default_path:
                try:
                    cmd = ["busctl", "call", _BUSCTL_DEST, path, _BUSCTL_IFACE, "LoadProfilePath", "s", default_path]
                    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=2.0, env=_get_env())
                    if res.returncode == 0:
                        decky_plugin.logger.info(f"Restored default profile on {path}")
                        path_ok = True
                        overall_ok = True
                except Exception as e:
                    decky_plugin.logger.error(f"Error restoring default profile on {path}: {e}")

            if not path_ok:
                try:
                    fallback_yaml = yaml.dump({
                        "version": 1,
                        "kind": "DeviceProfile",
                        "name": "Default",
                        "mapping": []
                    }, default_flow_style=False)
                    cmd = ["busctl", "call", _BUSCTL_DEST, path, _BUSCTL_IFACE, "LoadProfileFromYaml", "s", fallback_yaml]
                    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=2.0, env=_get_env())
                    if res.returncode == 0:
                        path_ok = True
                        overall_ok = True
                except Exception:
                    pass

        if not overall_ok and os.path.isfile("/usr/bin/inputplumber") and default_path:
            for idx in range(len(paths)):
                res = subprocess.run(["/usr/bin/inputplumber", "device", str(idx), "profile", "load", default_path],
                                     capture_output=True, check=False, env=_get_env())
                if res.returncode == 0:
                    overall_ok = True

        return overall_ok

    all_mappings = []
    if os.path.isfile(DEFAULT_SYSTEM_PROFILE):
        try:
            with open(DEFAULT_SYSTEM_PROFILE, "r") as f:
                base_data = yaml.safe_load(f)
                if isinstance(base_data, dict) and "mapping" in base_data:
                    all_mappings.extend(base_data["mapping"])
        except Exception as e:
            decky_plugin.logger.warning(f"Could not read default profile base mappings: {e}")

    for pid in active_profile_ids:
        p_path = os.path.join(PROFILES_DIR, f"{pid}.yaml")
        if os.path.isfile(p_path):
            try:
                with open(p_path, "r") as f:
                    data = yaml.safe_load(f)
                if isinstance(data, dict) and "mapping" in data:
                    all_mappings.extend(data["mapping"])
            except Exception as e:
                decky_plugin.logger.error(f"Error reading profile {pid}: {e}")

    combined = {
        "version": 1,
        "kind": "DeviceProfile",
        "name": ACTIVE_PROFILE_NAME,
        "mapping": all_mappings,
    }
    yaml_str = yaml.dump(combined, default_flow_style=False, sort_keys=False)

    try:
        with open(ACTIVE_PROFILE_TMP, "w", encoding="utf-8") as f:
            f.write(yaml_str)
    except Exception as e:
        decky_plugin.logger.error(f"Failed writing {ACTIVE_PROFILE_TMP}: {e}")

    overall_ok = False
    for path in paths:
        path_ok = False
        try:
            cmd = ["busctl", "call", _BUSCTL_DEST, path, _BUSCTL_IFACE, "LoadProfilePath", "s", ACTIVE_PROFILE_TMP]
            res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=2.0, env=_get_env())
            if res.returncode == 0:
                decky_plugin.logger.info(f"Loaded profile via LoadProfilePath on {path}")
                path_ok = True
                overall_ok = True
                continue
        except Exception:
            pass

        if not path_ok:
            try:
                cmd = ["busctl", "call", _BUSCTL_DEST, path, _BUSCTL_IFACE, "LoadProfileFromYaml", "s", yaml_str]
                res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=2.0, env=_get_env())
                if res.returncode == 0:
                    decky_plugin.logger.info(f"Loaded profile via LoadProfileFromYaml on {path}")
                    path_ok = True
                    overall_ok = True
                else:
                    decky_plugin.logger.error(f"LoadProfileFromYaml failed on {path}: {res.stderr}")
            except Exception as e:
                decky_plugin.logger.error(f"Error calling LoadProfileFromYaml on {path}: {e}")

    if not overall_ok and os.path.isfile("/usr/bin/inputplumber") and os.path.isfile(ACTIVE_PROFILE_TMP):
        for idx in range(len(paths)):
            res = subprocess.run(["/usr/bin/inputplumber", "device", str(idx), "profile", "load", ACTIVE_PROFILE_TMP],
                                 capture_output=True, check=False, env=_get_env())
            if res.returncode == 0:
                overall_ok = True

    return overall_ok

def _parse_dbus_string(output: str) -> str:
    txt = (output or "").strip()
    if txt.startswith('s "') and txt.endswith('"'):
        return txt[3:-1]
    return ""

def get_live_profile_name(path: str = None) -> str:
    target_path = path or _BUSCTL_PATH_DEFAULT
    try:
        res = subprocess.run(
            ["busctl", "get-property", _BUSCTL_DEST, target_path, _BUSCTL_IFACE, "ProfileName"],
            capture_output=True, text=True, check=False, timeout=1.5, env=_get_env()
        )
        if res.returncode == 0:
            return _parse_dbus_string(res.stdout)
    except Exception:
        pass
    return ""

def get_live_gamepad_type(path: str = None) -> str:
    target_path = path or _BUSCTL_PATH_DEFAULT
    try:
        res = subprocess.run(
            ["busctl", "get-property", _BUSCTL_DEST, target_path, _BUSCTL_IFACE, "TargetDevices"],
            capture_output=True, text=True, check=False, timeout=1.5, env=_get_env()
        )
        if res.returncode != 0:
            return ""
        matches = re.findall(r'"(/org/shadowblip/InputPlumber/devices/target/gamepad\d+)"', res.stdout)
        for gp_path in matches:
            res_gp = subprocess.run(
                ["busctl", "get-property", _BUSCTL_DEST, gp_path, "org.shadowblip.Input.Target", "DeviceType"],
                capture_output=True, text=True, check=False, timeout=1.5, env=_get_env()
            )
            if res_gp.returncode == 0:
                dtype = _parse_dbus_string(res_gp.stdout)
                if dtype:
                    return dtype
    except Exception:
        pass
    return ""

def ensure_saved_state_applied() -> bool:
    """
    Checks whether InputPlumber's live CompositeDevice state matches the user's
    saved controller mode and active profiles, and re-applies them if InputPlumber
    or steamos-manager recreated/reset the CompositeDevice (e.g. after boot USB
    re-enumeration, controller wake/re-attach, or system suspend/resume).
    """
    saved_mode = _read_setting("inputPlumberMode")
    saved_profiles = get_active_profiles()

    has_custom_mode = bool(saved_mode and saved_mode != "default")
    has_custom_profiles = bool(saved_profiles)
    if not has_custom_mode and not has_custom_profiles:
        return False

    paths = get_composite_device_paths()
    reapplied = False

    for path in paths:
        live_prof = get_live_profile_name(path)
        if not live_prof:
            # CompositeDevice is not currently active on D-Bus (e.g. controllers asleep)
            continue

        if has_custom_mode:
            live_gp = get_live_gamepad_type(path)
            if live_gp and live_gp != saved_mode:
                decky_plugin.logger.info(
                    f"InputPlumber target reset detected on {path} (live={live_gp}, saved={saved_mode}); restoring mode and profiles"
                )
                set_controller_mode(saved_mode)
                return True

        if has_custom_profiles and live_prof != ACTIVE_PROFILE_NAME:
            decky_plugin.logger.info(
                f"InputPlumber profile reset detected on {path} (live={live_prof!r}); re-applying saved profiles {saved_profiles}"
            )
            if apply_active_profiles(saved_profiles):
                reapplied = True

    return reapplied

def get_inputplumber_info() -> dict:
    return {
        "serviceActive": is_service_active(),
        "dbusReady": is_dbus_ready(),
        "currentMode": get_current_mode(),
        "modes": CONTROLLER_MODES,
        "presetProfiles": load_preset_profiles(),
        "activeProfiles": get_active_profiles(),
    }
