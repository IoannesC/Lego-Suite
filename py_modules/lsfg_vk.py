import json
import os
import re
import struct
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional, Tuple

try:
    import decky
except ImportError:
    try:
        import decky_plugin as decky
    except ImportError:
        decky = None

from plugin_settings import settings_directory

LSFG_LINKS_PATH = Path(settings_directory) / "lsfg_links.json"

# Matches ~/lsfg, ~/.lsfg, $HOME/lsfg, $HOME/.lsfg, /home/<user>/lsfg, /home/<user>/.lsfg (quoted or unquoted)
_LSFG_WRAPPER_TOKEN_RE = re.compile(
    r"""(?:"(?:~|\$HOME|/home/[^/"\s]+)/\.?lsfg"|'(?:~|\$HOME|/home/[^/'\s]+)/\.?lsfg'|(?:~|\$HOME|/home/[^/\s]+)/\.?lsfg)(?=\s|$)""",
    re.IGNORECASE,
)

_LSFG_ENV_TOKEN_RE = re.compile(
    r"""\bLSFG_PROCESS=(?:"[^"]*"|'[^']*'|\S+)""",
    re.IGNORECASE,
)

# Leading shell environment variable assignment: KEY=VALUE (supports quoted/escaped segments)
_LEADING_ENV_ASSIGNMENT_RE = re.compile(
    r"""^\s*([A-Za-z_][A-Za-z0-9_]*=(?:"(?:\\.|[^"])*"|'[^']*'|\\.|[^\s"'])*)(?:\s+|$)"""
)

_COMMAND_PLACEHOLDER_RE = re.compile(r"%command%", re.IGNORECASE)

_UNIFIDECK_TOKEN_RE = re.compile(
    r"\b(epic|gog|amazon|ubisoft|microsoft|ea|xcloud):([a-zA-Z0-9][a-zA-Z0-9._-]*)",
    re.IGNORECASE,
)


def _log_info(msg: str) -> None:
    try:
        decky.logger.info(msg)
    except Exception:
        pass


def _log_error(msg: str) -> None:
    try:
        decky.logger.error(msg)
    except Exception:
        pass


def _home_path() -> Path:
    user_home = (
        getattr(decky, "DECKY_USER_HOME", None)
        or os.environ.get("DECKY_USER_HOME")
        or getattr(decky, "HOME", None)
        or os.environ.get("HOME", "")
    )
    if user_home:
        return Path(str(user_home))
    return Path.home()


def _detect_lsfg_wrapper() -> Tuple[str, bool]:
    home = _home_path()
    if (home / "lsfg").is_file():
        return "~/lsfg", True
    if (home / ".lsfg").is_file():
        return "~/.lsfg", True
    return "~/lsfg", False


def _ensure_valid_lsfg_dll_path() -> None:
    """Auto-repair broken default `dll = "/games/..."` in ~/.config/lsfg-vk/conf.toml when Lossless.dll is found in Steam."""
    home = _home_path()
    conf_path = home / ".config" / "lsfg-vk" / "conf.toml"
    if not conf_path.is_file():
        return
    try:
        content = conf_path.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r'(?m)^(\s*dll\s*=\s*)"([^"]*)"', content)
        if not m:
            return
        current_dll = m.group(2).strip()
        if current_dll and Path(current_dll).is_file():
            return

        candidate_roots = [
            home / ".local" / "share" / "Steam" / "steamapps" / "common" / "Lossless Scaling" / "Lossless.dll",
            home / ".steam" / "steam" / "steamapps" / "common" / "Lossless Scaling" / "Lossless.dll",
            home / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam" / "steamapps" / "common" / "Lossless Scaling" / "Lossless.dll",
        ]
        found_dll: Optional[Path] = next((p for p in candidate_roots if p.is_file()), None)
        if not found_dll:
            vdf_candidates = [
                home / ".local" / "share" / "Steam" / "steamapps" / "libraryfolders.vdf",
                home / ".steam" / "steam" / "steamapps" / "libraryfolders.vdf",
                home / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam" / "steamapps" / "libraryfolders.vdf",
            ]
            for vdf in vdf_candidates:
                if not vdf.is_file():
                    continue
                for lib_match in re.finditer(r'"path"\s+"([^"]+)"', vdf.read_text(encoding="utf-8", errors="ignore")):
                    cand = Path(lib_match.group(1)) / "steamapps" / "common" / "Lossless Scaling" / "Lossless.dll"
                    if cand.is_file():
                        found_dll = cand
                        break
                if found_dll:
                    break
        if found_dll:
            updated = content[:m.start()] + f'{m.group(1)}"{found_dll}"' + content[m.end():]
            conf_path.write_text(updated, encoding="utf-8")
            _log_info(f"[LSFG-VK] Repaired broken dll path in {conf_path} -> {found_dll}")
    except Exception as exc:
        _log_warning(f"[LSFG-VK] Could not check/repair {conf_path}: {exc}")


def _load_links() -> Dict[str, dict]:
    if not LSFG_LINKS_PATH.exists():
        return {}
    try:
        with open(LSFG_LINKS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception as exc:
        _log_error(f"[LSFG-VK] Failed to read {LSFG_LINKS_PATH}: {exc}")
        return {}


def _save_links(data: Dict[str, dict]) -> None:
    try:
        LSFG_LINKS_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = LSFG_LINKS_PATH.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, LSFG_LINKS_PATH)
    except Exception as exc:
        _log_error(f"[LSFG-VK] Failed to write {LSFG_LINKS_PATH}: {exc}")


def has_lsfg_in_launch_options(opts: str) -> bool:
    if not opts or not opts.strip():
        return False
    text = opts.strip()
    if _LSFG_WRAPPER_TOKEN_RE.search(text):
        return True
    if _LSFG_ENV_TOKEN_RE.search(text):
        return True
    return False


def _split_leading_env_assignments(segment: str) -> Tuple[str, str]:
    """Split a shell prefix into (env_assignments, remainder)."""
    env_parts = []
    rest = segment.lstrip()
    while rest:
        match = _LEADING_ENV_ASSIGNMENT_RE.match(rest)
        if not match:
            break
        env_parts.append(match.group(1))
        rest = rest[match.end():]
    return " ".join(env_parts), rest.strip()


def _clean_unifideck_tokens(opts: str) -> str:
    """Strip ~/lsfg, LSFG env flags, and any stray %command% from a Unifideck launch option string."""
    cleaned = _LSFG_WRAPPER_TOKEN_RE.sub("", opts or "")
    cleaned = _LSFG_ENV_TOKEN_RE.sub("", cleaned)
    cleaned = _COMMAND_PLACEHOLDER_RE.sub("", cleaned)
    return re.sub(r"  +", " ", cleaned).strip()


def inject_lsfg_into_launch_options(
    opts: str, wrapper: str = "~/lsfg", source: str = ""
) -> str:
    """
    Insert the LSFG wrapper into Steam launch options safely:
    - For Unifideck (`store:id`), pass `~/lsfg` as an argument WITHOUT `%command%`
      (`store:id ~/lsfg`) so `unifideck-launcher` natively detects `*/lsfg`, sets
      `ENABLE_LSFG=1`, sources `~/lsfg`, and forwards it into `umu-run`.
    - For Steam / NonSteamLaunchers / Non-Steam, preserve leading KEY=VALUE env vars
      BEFORE ~/lsfg and preserve %command% + trailing arguments.
    """
    raw = (opts or "").strip()
    is_unifideck = (source == "unifideck") or bool(_UNIFIDECK_TOKEN_RE.search(raw))
    if is_unifideck:
        base = _clean_unifideck_tokens(raw)
        return f"{base} {wrapper}".strip() if base else wrapper

    if has_lsfg_in_launch_options(raw):
        return raw

    if not raw:
        return f"{wrapper} %command%"

    cmd_match = _COMMAND_PLACEHOLDER_RE.search(raw)
    if cmd_match:
        before = raw[:cmd_match.start()].strip()
        cmd_token = cmd_match.group(0)
        after = raw[cmd_match.end():].strip()

        env_prefix, other_wrappers = _split_leading_env_assignments(before)
        pieces = [p for p in (env_prefix, wrapper, other_wrappers, cmd_token, after) if p]
        return " ".join(pieces)

    # No %command% present (plain CLI flags like -windowed)
    env_prefix, rest_args = _split_leading_env_assignments(raw)
    pieces = [p for p in (env_prefix, wrapper, "%command%", rest_args) if p]
    return " ".join(pieces)


def remove_lsfg_from_launch_options(
    opts: str,
    saved_entry: Optional[dict] = None,
    source: Optional[str] = None,
) -> str:
    """
    Restore launch options by reverting to saved original_launch_options when unchanged,
    or surgically stripping ~/lsfg while preserving any other parameters/overrides.
    """
    raw = (opts or "").strip()
    is_unifideck = (source == "unifideck") or bool(_UNIFIDECK_TOKEN_RE.search(raw))
    if is_unifideck:
        return _clean_unifideck_tokens(raw)

    if saved_entry and isinstance(saved_entry, dict):
        saved_mod = str(saved_entry.get("modified_launch_options") or "").strip()
        if "original_launch_options" in saved_entry and raw == saved_mod:
            return str(saved_entry.get("original_launch_options") or "")

    if not raw:
        return ""

    cleaned = _LSFG_WRAPPER_TOKEN_RE.sub("", raw)
    cleaned = _LSFG_ENV_TOKEN_RE.sub("", cleaned)
    # Collapse duplicate unquoted spaces around removed tokens while preserving inner string spacing
    cleaned = re.sub(r"  +", " ", cleaned).strip()

    saved_orig = (
        str(saved_entry.get("original_launch_options") or "").strip()
        if isinstance(saved_entry, dict) and "original_launch_options" in saved_entry
        else None
    )

    # If only %command% remains and original did not explicitly have %command%, clear to empty
    if re.fullmatch(r"%command%", cleaned, flags=re.IGNORECASE):
        if saved_orig and re.fullmatch(r"%command%", saved_orig, flags=re.IGNORECASE):
            return saved_orig
        return ""

    # If original had no %command%, strip leading `%command% ` added during injection
    orig_lacked_cmd = saved_orig is not None and not _COMMAND_PLACEHOLDER_RE.search(saved_orig)
    if orig_lacked_cmd and re.match(r"^%command%\s+", cleaned, flags=re.IGNORECASE):
        cleaned = re.sub(r"^%command%\s+", "", cleaned, count=1, flags=re.IGNORECASE).strip()

    return cleaned


def _parse_shortcuts_vdf_for_appid(vdf_path: Path, target_appid: str) -> Optional[dict]:
    try:
        data = vdf_path.read_bytes()
    except Exception:
        return None

    pos = 0
    length = len(data)

    def read_cstring() -> str:
        nonlocal pos
        end = data.find(b"\x00", pos)
        if end == -1:
            end = length
        s = data[pos:end].decode("utf-8", errors="replace")
        pos = end + 1
        return s

    def read_map() -> dict:
        nonlocal pos
        result = {}
        while pos < length:
            val_type = data[pos]
            pos += 1
            if val_type == 0x08:
                break
            key = read_cstring()
            if val_type == 0x00:
                result[key] = read_map()
            elif val_type == 0x01:
                result[key] = read_cstring()
            elif val_type == 0x02:
                if pos + 4 > length:
                    break
                result[key] = struct.unpack_from("<I", data, pos)[0]
                pos += 4
            else:
                break
        return result

    root = read_map()
    shortcuts_map = root.get("shortcuts", root)
    if not isinstance(shortcuts_map, dict):
        return None

    for entry in shortcuts_map.values():
        if not isinstance(entry, dict):
            continue
        app_name = str(entry.get("AppName", "") or entry.get("appname", "")).strip()
        exe = str(entry.get("Exe", "") or entry.get("exe", "")).strip()
        appid = entry.get("appid")
        if not appid and exe and app_name:
            appid = (zlib.crc32((exe + app_name).encode("utf-8")) | 0x80000000) & 0xFFFFFFFF
        if str(appid) == str(target_appid):
            launch_options = str(entry.get("LaunchOptions", "") or "").strip()
            is_unifideck = bool(_UNIFIDECK_TOKEN_RE.search(launch_options))
            is_nsl = not is_unifideck and ("/compatdata/" in launch_options or "/compatdata/" in exe)
            source = "unifideck" if is_unifideck else ("nonsteamlaunchers" if is_nsl else "non_steam")
            return {
                "appid": str(appid),
                "name": app_name,
                "launch_options": launch_options,
                "source": source,
            }
    return None


def _lookup_shortcut_info(appid: str) -> Optional[dict]:
    home = _home_path()
    candidates = [
        home / ".local" / "share" / "Steam" / "userdata",
        home / ".steam" / "steam" / "userdata",
        home / ".var" / "app" / "com.valvesoftware.Steam" / "home" / ".local" / "share" / "Steam" / "userdata",
    ]
    seen = set()
    for userdata_dir in candidates:
        key = str(userdata_dir)
        if key in seen or not userdata_dir.is_dir():
            continue
        seen.add(key)
        for vdf_path in userdata_dir.glob("*/config/shortcuts.vdf"):
            found = _parse_shortcuts_vdf_for_appid(vdf_path, str(appid))
            if found:
                return found
    return None


def _resolve_effective_launch_options(
    appid: str,
    current_launch_options: str,
    has_live_launch_options: bool,
    source: str,
    saved_entry: Optional[dict],
) -> Tuple[str, str]:
    shortcut_info = _lookup_shortcut_info(str(appid))
    effective_source = source or (shortcut_info.get("source", "") if shortcut_info else "")
    vdf_opts = shortcut_info.get("launch_options", "") if shortcut_info else ""

    if has_live_launch_options:
        live_opts = (current_launch_options or "").strip()
        # Safety net: NSL and Unifideck shortcuts always require non-empty launch options
        if not live_opts and effective_source in ("nonsteamlaunchers", "unifideck") and vdf_opts:
            return vdf_opts, effective_source
        return live_opts, effective_source

    if current_launch_options and current_launch_options.strip():
        return current_launch_options.strip(), effective_source

    if saved_entry and isinstance(saved_entry, dict) and saved_entry.get("modified_launch_options"):
        return str(saved_entry["modified_launch_options"]), effective_source

    return vdf_opts, effective_source


def get_lsfg_game_status(
    appid: str,
    game_name: str = "",
    current_launch_options: str = "",
    has_live_launch_options: bool = False,
    source: str = "",
) -> dict:
    try:
        key = str(appid).strip()
        if not key:
            return {"status": "error", "message": "Missing appid"}

        wrapper, script_exists = _detect_lsfg_wrapper()
        _ensure_valid_lsfg_dll_path()
        links = _load_links()
        saved_entry = links.get(key)

        effective_opts, effective_source = _resolve_effective_launch_options(
            key, current_launch_options, has_live_launch_options, source, saved_entry
        )
        detected = has_lsfg_in_launch_options(effective_opts)

        if detected:
            if not saved_entry:
                # Already modified externally/previously: persist detected state & computed original options
                inferred_original = remove_lsfg_from_launch_options(
                    effective_opts, saved_entry=None, source=effective_source
                )
                saved_entry = {
                    "appid": key,
                    "name": game_name,
                    "source": effective_source,
                    "original_launch_options": inferred_original,
                    "modified_launch_options": effective_opts,
                    "detected_existing": True,
                    "linked_at": datetime.now(timezone.utc).isoformat(),
                }
                links[key] = saved_entry
                _save_links(links)
            linked = True
        else:
            if has_live_launch_options and saved_entry:
                # User manually removed ~/lsfg in Steam; sync saved state
                links.pop(key, None)
                _save_links(links)
                saved_entry = None
                linked = False
            else:
                linked = bool(saved_entry)

        return {
            "status": "success",
            "appid": key,
            "linked": linked,
            "detected_in_launch_options": detected,
            "launch_options": effective_opts,
            "original_launch_options": saved_entry.get("original_launch_options", "") if saved_entry else "",
            "wrapper": wrapper,
            "lsfg_script_exists": script_exists,
        }
    except Exception as exc:
        _log_error(f"[LSFG-VK] get_lsfg_game_status error for {appid}: {exc}")
        return {"status": "error", "message": str(exc)}


def link_game_lsfg(
    appid: str,
    game_name: str = "",
    current_launch_options: str = "",
    has_live_launch_options: bool = False,
    source: str = "",
) -> dict:
    try:
        key = str(appid).strip()
        if not key:
            return {"status": "error", "message": "Missing appid"}

        wrapper, script_exists = _detect_lsfg_wrapper()
        _ensure_valid_lsfg_dll_path()
        links = _load_links()
        existing_entry = links.get(key)

        effective_opts, effective_source = _resolve_effective_launch_options(
            key, current_launch_options, has_live_launch_options, source, existing_entry
        )

        is_unifideck = (effective_source == "unifideck") or bool(_UNIFIDECK_TOKEN_RE.search(effective_opts))
        if is_unifideck:
            original_opts = _clean_unifideck_tokens(effective_opts)
            modified_opts = inject_lsfg_into_launch_options(
                original_opts, wrapper=wrapper, source="unifideck"
            )
        elif has_lsfg_in_launch_options(effective_opts):
            original_opts = (
                existing_entry.get("original_launch_options")
                if existing_entry and "original_launch_options" in existing_entry
                else remove_lsfg_from_launch_options(effective_opts, saved_entry=None, source=effective_source)
            )
            modified_opts = effective_opts
        else:
            original_opts = effective_opts
            modified_opts = inject_lsfg_into_launch_options(
                effective_opts, wrapper=wrapper, source=effective_source
            )

        links[key] = {
            "appid": key,
            "name": game_name or (existing_entry.get("name", "") if existing_entry else ""),
            "source": effective_source,
            "original_launch_options": original_opts,
            "modified_launch_options": modified_opts,
            "detected_existing": False,
            "linked_at": datetime.now(timezone.utc).isoformat(),
        }
        _save_links(links)
        _log_info(f"[LSFG-VK] Linked appid={key} ({game_name}): {modified_opts}")

        return {
            "status": "success",
            "appid": key,
            "linked": True,
            "launch_options": modified_opts,
            "original_launch_options": original_opts,
            "wrapper": wrapper,
            "lsfg_script_exists": script_exists,
        }
    except Exception as exc:
        _log_error(f"[LSFG-VK] link_game_lsfg error for {appid}: {exc}")
        return {"status": "error", "message": str(exc)}


def unlink_game_lsfg(
    appid: str,
    game_name: str = "",
    current_launch_options: str = "",
    has_live_launch_options: bool = False,
    source: str = "",
) -> dict:
    try:
        key = str(appid).strip()
        if not key:
            return {"status": "error", "message": "Missing appid"}

        wrapper, script_exists = _detect_lsfg_wrapper()
        _ensure_valid_lsfg_dll_path()
        links = _load_links()
        saved_entry = links.get(key)

        effective_opts, effective_source = _resolve_effective_launch_options(
            key, current_launch_options, has_live_launch_options, source, saved_entry
        )

        restored_opts = remove_lsfg_from_launch_options(
            effective_opts,
            saved_entry=saved_entry,
            source=effective_source,
        )

        if key in links:
            links.pop(key, None)
            _save_links(links)

        _log_info(f"[LSFG-VK] Unlinked appid={key} ({game_name}): restored={restored_opts}")

        return {
            "status": "success",
            "appid": key,
            "linked": False,
            "launch_options": restored_opts,
            "wrapper": wrapper,
            "lsfg_script_exists": script_exists,
        }
    except Exception as exc:
        _log_error(f"[LSFG-VK] unlink_game_lsfg error for {appid}: {exc}")
        return {"status": "error", "message": str(exc)}
