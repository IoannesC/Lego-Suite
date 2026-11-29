try:
    import decky
except ImportError:
    import decky_plugin as decky
import os
import subprocess
import json
import shutil
import re
import filecmp
import hashlib
import asyncio
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    from plugin_settings import settings_directory
except ImportError:
    settings_directory = ""

OPTISCALER_ARCHIVE_ASSET = {
    "name": "Optiscaler_0.9.5-final.20261116.7z",
    "sha256": "77e3ed76bed04e1fb32bacb5a72799ff172f3da22ed5231c0cf3e84fe6761662",
    "version": "0.9.5-final.20261116",
}

FSR4_INT8_ASSET = {
    "name": "amd_fidelityfx_upscaler_dx12.dll",
    "sha256": "c7720bc16bede334f59a1a32cd22edbcbbb159685ed5240e61350a5fb0bc8a94",
    "version": "4.0.2c",
}

FSR4_OFFICIAL_411_ASSET = {
    "name": "amdxcffx64.dll",
    "sha256": "a2b136b6affd35a49b141a936be935f7d5ddc8d8f9b8c9afbe62ff9ddb2538a0",
    "version": "4.1.1-official",
}

FSR4_VALVE_411_ASSET = {
    "name": "amdxcffx64_valve_2.3.0.2913.dll",
    "sha256": "4e7dc37aebea3a90e3d3cc43e24cb2b54176b2535315f20dbe63b3b7cfc56b1e",
    "version": "4.1.1-valve-2.3.0.2913",
}

AMDXC64_RDNA2_ASSET = {
    "name": "amdxc64.dll",
    "sha256": "a0a0af61d475e30a70966b3459f3793df772faf8f26ae3261d10554ff592cbd5",
    "version": "8.18.10.0474",
}

OPTISCALER_PRE10_ASSET = {
    "name": "OptiScaler_0.10.0-pre1.20260622_135940.dll",
    "sha256": "b374b19081cc066365d0c6da4808d768e16469b0cbdfc478b6e95999947d5364",
    "version": "0.10.0-pre1.20260622_135940",
}

OPTIPATCHER_ASSET = {
    "name": "OptiPatcher_rolling.asi",
    "sha256": "88b9e1be3559737cd205fdf5f2c8550cf1923fb1def4c603e5bf03c3e84131b1",
    "version": "rolling",
}

FSR4_UPSCALER_FILENAME = "amd_fidelityfx_upscaler_dx12.dll"
FSR4_UPSCALER_VK_FILENAME = "amd_fidelityfx_upscaler_vk.dll"
FSR4_FG_VK_FILENAME = "amd_fidelityfx_framegeneration_vk.dll"
FSR4_DRIVER_OVERRIDE_FILENAME = "amdxcffx64.dll"
FSR4_NATIVE_412_SHA256 = "aad4fccccb29084a655f9a4f9f613bd22c8c03fb4a0f8840148cc6543b4ccace"
FSR4_NATIVE_412_VERSION = "4.1.2.4555"
INSTALL_MANIFEST_FILENAME = "install-manifest.json"
VERSION_FILENAME = "version.txt"
DEFAULT_FSR4_VARIANT = "fsr412-int8-lite"

FSR4_VARIANTS = {
    "fsr412-int8-lite": {
        "label": "4.1.2 | INT8 Lite (Handheld / APU)",
        "dir_name": "fsr4-412-int8-lite",
        "sha256": FSR4_NATIVE_412_SHA256,
        "source_asset_name": OPTISCALER_ARCHIVE_ASSET["name"],
        "source_version": FSR4_NATIVE_412_VERSION,
        "uses_archive_native": True,
        "extra_files": [],
        "config_overrides": {
            "FSR.Fsr4ForceEnableInt8": "3",
            "FSR.Fsr4ForceModel": "auto",
            "Plugins.LoadCustomAmdxc64OnRdna2": "false",
        },
    },
    "rdna4-native": {
        "label": "4.1.2 | FFX 2.4 SDK (Auto)",
        "dir_name": "fsr4-rdna4",
        "sha256": FSR4_NATIVE_412_SHA256,
        "source_asset_name": OPTISCALER_ARCHIVE_ASSET["name"],
        "source_version": FSR4_NATIVE_412_VERSION,
        "uses_archive_native": True,
        "extra_files": [],
        "config_overrides": {
            "FSR.Fsr4ForceEnableInt8": "auto",
            "FSR.Fsr4ForceModel": "auto",
            "Plugins.LoadCustomAmdxc64OnRdna2": "false",
        },
    },
    "fsr412-int8-full": {
        "label": "4.1.2 | INT8 Full (RDNA3 Quality)",
        "dir_name": "fsr4-412-int8-full",
        "sha256": FSR4_NATIVE_412_SHA256,
        "source_asset_name": OPTISCALER_ARCHIVE_ASSET["name"],
        "source_version": FSR4_NATIVE_412_VERSION,
        "uses_archive_native": True,
        "extra_files": [],
        "config_overrides": {
            "FSR.Fsr4ForceEnableInt8": "1",
            "FSR.Fsr4ForceModel": "auto",
            "Plugins.LoadCustomAmdxc64OnRdna2": "false",
        },
    },
    "fsr412-int8-rdna2": {
        "label": "4.1.2 | INT8 RDNA2 (Z2 Go / RX 6000)",
        "dir_name": "fsr4-412-int8-rdna2",
        "sha256": FSR4_NATIVE_412_SHA256,
        "source_asset_name": OPTISCALER_ARCHIVE_ASSET["name"],
        "source_version": FSR4_NATIVE_412_VERSION,
        "uses_archive_native": True,
        "extra_files": [],
        "config_overrides": {
            "FSR.Fsr4ForceEnableInt8": "2",
            "FSR.Fsr4ForceModel": "auto",
            "Plugins.LoadCustomAmdxc64OnRdna2": "false",
        },
    },
    "rdna23-int8": {
        "label": "4.0.2c | RDNA2/3 Compatibility",
        "dir_name": "fsr4-rdna2-3",
        "sha256": "c7720bc16bede334f59a1a32cd22edbcbbb159685ed5240e61350a5fb0bc8a94",
        "source_asset_name": FSR4_INT8_ASSET["name"],
        "source_version": FSR4_INT8_ASSET["version"],
        "uses_archive_native": False,
        "extra_files": [],
        "config_overrides": {
            "FSR.Fsr4ForceEnableInt8": "auto",
            "FSR.Fsr4ForceModel": "auto",
            "Plugins.LoadCustomAmdxc64OnRdna2": "false",
        },
    },
    "rdna34-official-411": {
        "label": "4.1.1 | Driver Override",
        "dir_name": "fsr4-rdna3-4-official-411",
        "sha256": FSR4_NATIVE_412_SHA256,
        "source_asset_name": OPTISCALER_ARCHIVE_ASSET["name"],
        "source_version": OPTISCALER_ARCHIVE_ASSET["version"],
        "uses_archive_native": True,
        "extra_files": [
            {
                "name": FSR4_DRIVER_OVERRIDE_FILENAME,
                "sha256": FSR4_OFFICIAL_411_ASSET["sha256"],
                "source_asset_name": FSR4_OFFICIAL_411_ASSET["name"],
                "source_version": FSR4_OFFICIAL_411_ASSET["version"],
            }
        ],
        "config_overrides": {
            "FSR.Fsr4ForceEnableInt8": "auto",
            "FSR.Fsr4ForceModel": "auto",
            "Plugins.LoadCustomAmdxc64OnRdna2": "false",
        },
    },
    "rdna2-valve-411-pre10": {
        "label": "4.1.1 | Valve RDNA2 Compatibility",
        "dir_name": "fsr4-rdna2-valve-411-pre10",
        "sha256": FSR4_NATIVE_412_SHA256,
        "source_asset_name": OPTISCALER_ARCHIVE_ASSET["name"],
        "source_version": OPTISCALER_ARCHIVE_ASSET["version"],
        "uses_archive_native": True,
        "injector": {
            "name": "OptiScaler.dll",
            "sha256": OPTISCALER_PRE10_ASSET["sha256"],
            "source_asset_name": OPTISCALER_PRE10_ASSET["name"],
            "source_version": OPTISCALER_PRE10_ASSET["version"],
        },
        "extra_files": [
            {
                "name": FSR4_DRIVER_OVERRIDE_FILENAME,
                "sha256": FSR4_VALVE_411_ASSET["sha256"],
                "source_asset_name": FSR4_VALVE_411_ASSET["name"],
                "source_version": FSR4_VALVE_411_ASSET["version"],
            },
            {
                "name": "amdxc64.dll",
                "sha256": AMDXC64_RDNA2_ASSET["sha256"],
                "source_asset_name": AMDXC64_RDNA2_ASSET["name"],
                "source_version": AMDXC64_RDNA2_ASSET["version"],
            }
        ],
        "config_overrides": {
            "FSR.Fsr4ForceEnableInt8": "auto",
            "FSR.Fsr4ForceModel": "2",
            "Plugins.LoadCustomAmdxc64OnRdna2": "true",
        },
    },
}
VARIANT_EXTRA_FILENAMES = sorted(
    {
        extra_file["name"]
        for variant in FSR4_VARIANTS.values()
        for extra_file in variant.get("extra_files", [])
    }
)

PROXY_DLL_BACKUPS = [
    "dxgi.dll",
    "winmm.dll",
    "dbghelp.dll",
    "version.dll",
    "wininet.dll",
    "winhttp.dll",
    "OptiScaler.asi",
]

VALID_DLL_NAMES = set(PROXY_DLL_BACKUPS)

INJECTOR_FILENAMES = [
    *PROXY_DLL_BACKUPS,
    "nvngx.dll",
    "_nvngx.dll",
    "nvngx-wrapper.dll",
    "dlss-enabler.dll",
    "OptiScaler.dll",
]

PATCH_CLEANUP_FILES = [
    *INJECTOR_FILENAMES,
    *VARIANT_EXTRA_FILENAMES,
    "nvapi64.dll",
    "nvapi64.dll.b",
    "nvngx.ini",
    "dlss-enabler-upscaler.dll",
    "fakenvapi.log",
    "OptiScaler.log",
    "dlssg_to_fsr3.log",
    "dlssg_to_fsr3_amd_is_better-3.0.dll",
]

PATCH_FINGERPRINT_FILES = [
    "FRAMEGEN_PATCH",
    "OptiScaler.ini",
    "fakenvapi.dll",
    "fakenvapi.ini",
    "dlssg_to_fsr3_amd_is_better.dll",
    "D3D12_Optiscaler",
]

ORIGINAL_DLL_BACKUPS = [
    "d3dcompiler_47.dll",
    "amd_fidelityfx_dx12.dll",
    "amd_fidelityfx_framegeneration_dx12.dll",
    FSR4_FG_VK_FILENAME,
    FSR4_UPSCALER_FILENAME,
    FSR4_UPSCALER_VK_FILENAME,
    FSR4_DRIVER_OVERRIDE_FILENAME,
    "amdxc64.dll",
    "amd_fidelityfx_vk.dll",
]

RESTORABLE_BACKUP_FILES = [
    *PROXY_DLL_BACKUPS,
    *ORIGINAL_DLL_BACKUPS,
]

SUPPORT_FILES = [
    "libxess.dll",
    "libxess_dx11.dll",
    "libxess_fg.dll",
    "libxell.dll",
    "amd_fidelityfx_dx12.dll",
    "amd_fidelityfx_framegeneration_dx12.dll",
    FSR4_FG_VK_FILENAME,
    FSR4_UPSCALER_VK_FILENAME,
    "amd_fidelityfx_vk.dll",
    "dlssg_to_fsr3_amd_is_better.dll",
    "fakenvapi.dll",
    "fakenvapi.ini",
]

MARKER_FILENAME = "FRAMEGEN_PATCH"

BAD_EXE_SUBSTRINGS = [
    "crashreport",
    "crashreportclient",
    "eac",
    "easyanticheat",
    "beclient",
    "eosbootstrap",
    "benchmark",
    "uninstall",
    "setup",
    "launcher",
    "updater",
    "bootstrap",
    "_redist",
    "prereq",
]

LEGACY_FILES = [
    "dlssg_to_fsr3.ini",
    "dlssg_to_fsr3.log",
    "nvapi64.dll",
    "nvapi64.dll.b",
    "fakenvapi.log",
    "dlss-enabler.dll",
    "dlss-enabler-upscaler.dll",
    "dlss-enabler.log",
    "nvngx.ini",
    "nvngx-wrapper.dll",
    "_nvngx.dll",
    "dlssg_to_fsr3_amd_is_better-3.0.dll",
    "OptiScaler.asi",
    "OptiScaler.ini",
    "OptiScaler.log",
]

class OptiscalerInjectorModule:
    def __init__(self):
        self._cache_lock = threading.Lock()
        self._cached_games: list[dict] | None = None
        self._cached_at: float | None = None
        self._scan_task: asyncio.Task | None = None
        self._load_disk_games_cache()

    def _games_cache_file_path(self) -> Path | None:
        if settings_directory:
            return Path(settings_directory) / "optiscaler_games_cache.json"
        try:
            return self._home_path() / "homebrew" / "settings" / "LeGO Suite" / "optiscaler_games_cache.json"
        except Exception:
            return None

    def _load_disk_games_cache(self) -> None:
        cache_path = self._games_cache_file_path()
        if not cache_path or not cache_path.exists():
            return
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            if isinstance(payload, dict) and isinstance(payload.get("games"), list):
                with self._cache_lock:
                    self._cached_games = payload["games"]
                    self._cached_at = float(payload.get("cached_at") or 0.0) or None
        except Exception as exc:
            try:
                decky.logger.warning(f"[Framegen] Failed to load disk games cache: {exc}")
            except Exception:
                pass

    def _save_disk_games_cache(self, games: list[dict], cached_at: float) -> None:
        cache_path = self._games_cache_file_path()
        if not cache_path:
            return
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = cache_path.with_suffix(".tmp")
            payload = {
                "schema_version": 1,
                "cached_at": cached_at,
                "updated_iso": datetime.now(timezone.utc).isoformat(),
                "games": games,
            }
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
            os.replace(tmp_path, cache_path)
            self._chown_to_user(cache_path)
        except Exception as exc:
            try:
                decky.logger.warning(f"[Framegen] Failed to save disk games cache: {exc}")
            except Exception:
                pass

    async def _main(self):
        decky.logger.info("Framegen plugin loaded")
        self._start_background_games_scan()

    async def _unload(self):
        if self._scan_task and not self._scan_task.done():
            self._scan_task.cancel()
        decky.logger.info("Framegen plugin unloaded.")

    def _start_background_games_scan(self) -> asyncio.Task | None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return None
        if self._scan_task and not self._scan_task.done():
            return self._scan_task
        self._scan_task = loop.create_task(self._refresh_games_cache_async())
        return self._scan_task

    async def _refresh_games_cache_async(self) -> list[dict]:
        start_ts = time.monotonic()
        games = await asyncio.to_thread(self._scan_all_installed_games_sync)
        now = time.time()
        with self._cache_lock:
            self._cached_games = games
            self._cached_at = now
        await asyncio.to_thread(self._save_disk_games_cache, games, now)
        elapsed_ms = int((time.monotonic() - start_ts) * 1000)
        decky.logger.info(f"[Framegen] Cached {len(games)} installed games across all 4 lists in {elapsed_ms}ms")
        return games
        
    def _create_renamed_copies(self, source_file, renames_dir):
        """Create renamed copies of the OptiScaler.dll file"""
        try:
            renames_dir.mkdir(exist_ok=True)
            
            rename_files = [
                "dxgi.dll",
                "winmm.dll",
                "dbghelp.dll",
                "version.dll",
                "wininet.dll",
                "winhttp.dll",
                "OptiScaler.asi"
            ]
            
            if source_file.exists():
                for rename_file in rename_files:
                    dest_file = renames_dir / rename_file
                    shutil.copy2(source_file, dest_file)
                    decky.logger.info(f"Created renamed copy: {dest_file}")
                return True
            else:
                decky.logger.error(f"Source file {source_file} does not exist")
                return False
                
        except Exception as e:
            decky.logger.error(f"Failed to create renamed copies: {e}")
            return False
    
    def _copy_launcher_scripts(self, assets_dir, extract_path):
        """Copy launcher scripts from assets directory"""
        try:
            # Copy fgmod script
            fgmod_script_src = assets_dir / "fgmod.sh"
            fgmod_script_dest = extract_path / "fgmod"
            if fgmod_script_src.exists():
                shutil.copy2(fgmod_script_src, fgmod_script_dest)
                fgmod_script_dest.chmod(0o755)
                decky.logger.info(f"Copied fgmod script to {fgmod_script_dest}")
            
            # Copy uninstaller script
            uninstaller_src = assets_dir / "fgmod-uninstaller.sh"
            uninstaller_dest = extract_path / "fgmod-uninstaller.sh"
            if uninstaller_src.exists():
                shutil.copy2(uninstaller_src, uninstaller_dest)
                uninstaller_dest.chmod(0o755)
                decky.logger.info(f"Copied uninstaller script to {uninstaller_dest}")

            # Copy optiscaler config updater script
            optiscaler_config_updater_src = assets_dir / "update-optiscaler-config.py"
            optiscaler_config_updater_dest = extract_path / "update-optiscaler-config.py"
            if optiscaler_config_updater_src.exists():
                shutil.copy2(optiscaler_config_updater_src, optiscaler_config_updater_dest)
                optiscaler_config_updater_dest.chmod(0o755)
                decky.logger.info(f"Copied update-optiscaler-config.py script to {optiscaler_config_updater_dest}")
                
            return True
        except Exception as e:
            decky.logger.error(f"Failed to copy launcher scripts: {e}")
            return False
    
    def _files_match(self, file_a: Path, file_b: Path) -> bool:
        try:
            return file_a.exists() and file_b.exists() and filecmp.cmp(file_a, file_b, shallow=False)
        except Exception:
            return False

    def _is_bundled_proxy_copy(self, file_path: Path, fgmod_path: Path) -> bool:
        bundled_copy = fgmod_path / "renames" / file_path.name
        return self._files_match(file_path, bundled_copy)

    def _has_patch_fingerprint(self, directory: Path) -> bool:
        return any((directory / filename).exists() for filename in PATCH_FINGERPRINT_FILES)

    def _backup_preexisting_proxy_files(self, directory: Path, fgmod_path: Path) -> list[str]:
        backed_up: list[str] = []
        already_patched = self._has_patch_fingerprint(directory)
        for filename in PROXY_DLL_BACKUPS:
            source = directory / filename
            backup = directory / f"{filename}.b"
            if not source.exists() or backup.exists():
                continue
            if already_patched or self._is_bundled_proxy_copy(source, fgmod_path):
                continue
            shutil.move(source, backup)
            backed_up.append(filename)
        return backed_up

    def _file_sha256(self, path: Path) -> str:
        digest = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def _read_json_file(self, path: Path) -> dict:
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _write_json_file(self, path: Path, payload: dict) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)

    def _extract_archive(self, archive_path: Path, output_dir: Path, members: list[str] | None = None) -> None:
        output_dir.mkdir(parents=True, exist_ok=True)
        extract_cmd = [
            "7z",
            "x",
            "-y",
            "-o" + str(output_dir),
            str(archive_path),
        ]
        if members:
            extract_cmd.extend(members)

        clean_env = os.environ.copy()
        clean_env["LD_LIBRARY_PATH"] = ""
        result = subprocess.run(
            extract_cmd,
            capture_output=True,
            text=True,
            check=False,
            env=clean_env,
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr or result.stdout or f"Failed to extract {archive_path.name}")

    def _verify_bundled_asset(self, path: Path, expected_sha256: str, description: str) -> str:
        actual_sha256 = self._file_sha256(path)
        if actual_sha256.lower() != expected_sha256.lower():
            raise RuntimeError(
                f"{description} hash mismatch: expected {expected_sha256}, got {actual_sha256}"
            )
        return actual_sha256

    def _install_manifest_path(self, fgmod_path: Path) -> Path:
        return fgmod_path / INSTALL_MANIFEST_FILENAME

    def _load_install_manifest(self, fgmod_path: Path) -> dict:
        return self._read_json_file(self._install_manifest_path(fgmod_path))

    def _normalize_fsr4_variant(self, fsr4_variant: str | None) -> str:
        variant = str(fsr4_variant or "").strip()
        if variant in FSR4_VARIANTS:
            return variant
        return DEFAULT_FSR4_VARIANT

    def _selected_fsr4_variant(self, fgmod_path: Path, requested_variant: str | None = None) -> str:
        normalized_requested = str(requested_variant or "").strip()
        if normalized_requested in FSR4_VARIANTS:
            return normalized_requested
        manifest = self._load_install_manifest(fgmod_path)
        manifest_variant = str(manifest.get("selected_default_variant") or "").strip()
        if manifest_variant in FSR4_VARIANTS:
            return manifest_variant
        return DEFAULT_FSR4_VARIANT

    def _fsr4_variant_info(self, fsr4_variant: str | None) -> dict:
        return FSR4_VARIANTS[self._normalize_fsr4_variant(fsr4_variant)]

    def _fsr4_variant_dir(self, fgmod_path: Path, fsr4_variant: str | None) -> Path:
        variant_id = self._normalize_fsr4_variant(fsr4_variant)
        return fgmod_path / FSR4_VARIANTS[variant_id]["dir_name"]

    def _fsr4_variant_path(self, fgmod_path: Path, fsr4_variant: str | None) -> Path:
        return self._fsr4_variant_dir(fgmod_path, fsr4_variant) / FSR4_UPSCALER_FILENAME

    def _fsr4_variant_extra_files(self, fsr4_variant: str | None) -> list[dict]:
        variant = self._fsr4_variant_info(fsr4_variant)
        return list(variant.get("extra_files") or [])

    def _fsr4_variant_extra_file_path(self, fgmod_path: Path, fsr4_variant: str | None, filename: str) -> Path:
        return self._fsr4_variant_dir(fgmod_path, fsr4_variant) / filename

    def _fsr4_variant_injector_info(self, fsr4_variant: str | None) -> dict | None:
        variant = self._fsr4_variant_info(fsr4_variant)
        injector = variant.get("injector")
        return injector if isinstance(injector, dict) else None

    def _fsr4_variant_injector_path(self, fgmod_path: Path, fsr4_variant: str | None) -> Path | None:
        injector = self._fsr4_variant_injector_info(fsr4_variant)
        if not injector:
            return None
        return self._fsr4_variant_dir(fgmod_path, fsr4_variant) / injector.get("name", "OptiScaler.dll")

    def _fsr4_variant_renamed_proxy_path(self, fgmod_path: Path, fsr4_variant: str | None, dll_name: str) -> Path | None:
        if not self._fsr4_variant_injector_info(fsr4_variant):
            return None
        return self._fsr4_variant_dir(fgmod_path, fsr4_variant) / "renames" / dll_name

    def _fsr4_variant_config_overrides(self, fsr4_variant: str | None) -> dict:
        variant = self._fsr4_variant_info(fsr4_variant)
        overrides = variant.get("config_overrides") or {}
        return dict(overrides) if isinstance(overrides, dict) else {}

    def _split_ini_override_key(self, raw_key: str) -> tuple[str | None, str]:
        key = str(raw_key).strip()
        if "." in key:
            section, section_key = key.split(".", 1)
            section = section.strip()
            section_key = section_key.strip()
            if section and section_key:
                return section, section_key
        return None, key

    def _apply_optiscaler_ini_overrides(self, ini_file: Path, overrides: dict) -> bool:
        if not overrides:
            return True
        try:
            content = ini_file.read_text(encoding="utf-8", errors="replace")
            newline = "\r\n" if "\r\n" in content else "\n"
            lines = content.splitlines(keepends=True)
            section_pattern = re.compile(r"^\s*\[(?P<section>[^\]]+)\]\s*$")

            def ensure_trailing_newline() -> None:
                if lines and not lines[-1].endswith(("\n", "\r")):
                    lines[-1] += newline

            def upsert(section: str | None, key: str, value: str) -> None:
                replacement = f"{key}={value}"
                key_pattern = re.compile(rf"^(\s*{re.escape(key)}\s*)=.*$")

                if section is None:
                    for idx, line in enumerate(lines):
                        if key_pattern.match(line):
                            line_ending = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else newline)
                            lines[idx] = f"{replacement}{line_ending}"
                            return
                    ensure_trailing_newline()
                    lines.append(f"{replacement}{newline}")
                    return

                in_section = False
                insert_at = None
                for idx, line in enumerate(lines):
                    match = section_pattern.match(line.strip())
                    if match:
                        if in_section:
                            insert_at = idx
                            break
                        if match.group("section") == section:
                            in_section = True
                            continue
                    if in_section and key_pattern.match(line):
                        line_ending = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else newline)
                        lines[idx] = f"{replacement}{line_ending}"
                        return

                if in_section:
                    if insert_at is None:
                        ensure_trailing_newline()
                        insert_at = len(lines)
                    lines.insert(insert_at, f"{replacement}{newline}")
                    return

                ensure_trailing_newline()
                if lines and lines[-1].strip():
                    lines.append(newline)
                lines.append(f"[{section}]{newline}")
                lines.append(f"{replacement}{newline}")

            for raw_key, raw_value in overrides.items():
                section, key = self._split_ini_override_key(str(raw_key))
                value = str(raw_value).strip()
                if key:
                    upsert(section, key, value)

            ini_file.write_text("".join(lines), encoding="utf-8")
            return True
        except Exception as exc:
            decky.logger.error(f"Failed to apply OptiScaler.ini overrides to {ini_file}: {exc}")
            return False

    def _link_or_copy_file(self, src: Path, dst: Path) -> None:
        if dst.exists() or dst.is_symlink():
            dst.unlink()
        try:
            os.link(src, dst)
        except OSError:
            shutil.copy2(src, dst)

    def _ensure_archive_native_variant_dirs(self, fgmod_path: Path) -> None:
        """Populate any missing pure archive-native 4.1.2 variant directories from fsr4-rdna4."""
        if not fgmod_path.exists():
            return
        donor_upscaler = fgmod_path / FSR4_VARIANTS["rdna4-native"]["dir_name"] / FSR4_UPSCALER_FILENAME
        if not donor_upscaler.exists():
            return
        try:
            if self._file_sha256(donor_upscaler).lower() != FSR4_NATIVE_412_SHA256.lower():
                return
        except Exception:
            return

        for variant_id, variant in FSR4_VARIANTS.items():
            if not variant.get("uses_archive_native") or variant.get("extra_files") or variant.get("injector"):
                continue
            variant_dir = fgmod_path / variant["dir_name"]
            variant_upscaler = variant_dir / FSR4_UPSCALER_FILENAME
            if variant_upscaler.exists():
                continue
            try:
                variant_dir.mkdir(parents=True, exist_ok=True)
                self._link_or_copy_file(donor_upscaler, variant_upscaler)
                self._chown_to_user(variant_dir, recursive=True)
            except Exception as exc:
                decky.logger.warning(f"Failed to backfill archive-native variant dir {variant_id}: {exc}")

    def _sync_variant_root_extra_files(self, fgmod_path: Path, fsr4_variant: str | None) -> None:
        selected_extra_files = {extra_file["name"]: extra_file for extra_file in self._fsr4_variant_extra_files(fsr4_variant)}
        for filename in VARIANT_EXTRA_FILENAMES:
            root_path = fgmod_path / filename
            if filename not in selected_extra_files:
                if root_path.exists():
                    root_path.unlink()
                continue
            source_path = self._fsr4_variant_extra_file_path(fgmod_path, fsr4_variant, filename)
            if not source_path.exists():
                raise FileNotFoundError(f"Prepared FSR4 variant extra file missing: {source_path}")
            if root_path.exists():
                root_path.unlink()
            shutil.copy2(source_path, root_path)
            self._chown_to_user(root_path)

    def _activate_default_fsr4_variant(self, fgmod_path: Path, fsr4_variant: str | None) -> str:
        self._ensure_archive_native_variant_dirs(fgmod_path)
        variant_id = self._normalize_fsr4_variant(fsr4_variant)
        variant_path = self._fsr4_variant_path(fgmod_path, variant_id)
        if not variant_path.exists():
            raise FileNotFoundError(f"Prepared FSR4 variant missing: {variant_path}")
        root_upscaler = fgmod_path / FSR4_UPSCALER_FILENAME
        if root_upscaler.exists() or root_upscaler.is_symlink():
            root_upscaler.unlink()
        shutil.copy2(variant_path, root_upscaler)
        self._chown_to_user(root_upscaler)
        self._sync_variant_root_extra_files(fgmod_path, variant_id)
        return variant_id

    def _read_ini_key_in_section(self, ini_file: Path, target_section: str, target_key: str) -> str | None:
        if not ini_file.exists():
            return None
        try:
            content = ini_file.read_text(encoding="utf-8", errors="ignore")
            section_pattern = re.compile(r"^\s*\[(?P<section>[^\]]+)\]\s*$")
            key_pattern = re.compile(rf"^\s*{re.escape(target_key)}\s*=\s*(?P<val>[^;\r\n#]+)", re.IGNORECASE)
            in_section = False
            for line in content.splitlines():
                sec_match = section_pattern.match(line.strip())
                if sec_match:
                    in_section = sec_match.group("section").strip().lower() == target_section.lower()
                    continue
                if in_section:
                    kv_match = key_pattern.match(line)
                    if kv_match:
                        return kv_match.group("val").strip()
        except Exception:
            pass
        return None

    def _detect_fsr4_variant(self, directory: Path, upscaler_sha256: str | None) -> str | None:
        for variant_id, variant in FSR4_VARIANTS.items():
            extra_files = list(variant.get("extra_files") or [])
            if not extra_files:
                continue
            if not upscaler_sha256 or str(variant.get("sha256") or "").lower() != str(upscaler_sha256).lower():
                continue
            all_match = True
            for extra_file in extra_files:
                file_path = directory / extra_file["name"]
                if not file_path.exists() or self._file_sha256(file_path).lower() != extra_file["sha256"].lower():
                    all_match = False
                    break
            if all_match:
                return variant_id

        if not upscaler_sha256:
            return None
        normalized_sha = str(upscaler_sha256).lower()
        if normalized_sha == FSR4_NATIVE_412_SHA256.lower():
            force_int8 = (self._read_ini_key_in_section(directory / "OptiScaler.ini", "FSR", "Fsr4ForceEnableInt8") or "").lower()
            if force_int8 == "3":
                return "fsr412-int8-lite"
            if force_int8 == "1":
                return "fsr412-int8-full"
            if force_int8 == "2":
                return "fsr412-int8-rdna2"
            if force_int8 in ("0", "auto"):
                return "rdna4-native"
            return None

        for variant_id, variant in FSR4_VARIANTS.items():
            if variant.get("extra_files"):
                continue
            if str(variant.get("sha256") or "").lower() == normalized_sha:
                return variant_id
        return None

    def _fgmod_version(self, fgmod_path: Path) -> str | None:
        manifest = self._load_install_manifest(fgmod_path)
        optiscaler = manifest.get("optiscaler") if isinstance(manifest, dict) else None
        if isinstance(optiscaler, dict) and optiscaler.get("version"):
            return str(optiscaler.get("version"))
        version_file = fgmod_path / VERSION_FILENAME
        try:
            if version_file.exists():
                return version_file.read_text(encoding="utf-8").strip() or None
        except Exception:
            return None
        return None

    def _managed_support_candidate_paths(self, fgmod_path: Path, filename: str) -> list[Path]:
        candidates: list[Path] = []
        if filename == FSR4_UPSCALER_FILENAME:
            candidates.append(fgmod_path / FSR4_UPSCALER_FILENAME)
            for variant_id in FSR4_VARIANTS:
                candidates.append(self._fsr4_variant_path(fgmod_path, variant_id))
        else:
            candidates.append(fgmod_path / filename)
            for variant_id in FSR4_VARIANTS:
                for extra_file in self._fsr4_variant_extra_files(variant_id):
                    if extra_file["name"] == filename:
                        candidates.append(self._fsr4_variant_extra_file_path(fgmod_path, variant_id, filename))
        unique: list[Path] = []
        seen: set[str] = set()
        for candidate in candidates:
            key = str(candidate)
            if key not in seen:
                unique.append(candidate)
                seen.add(key)
        return unique

    def _is_managed_support_file(self, path: Path, fgmod_path: Path) -> bool:
        if not path.exists():
            return False
        for candidate in self._managed_support_candidate_paths(fgmod_path, path.name):
            if self._files_match(path, candidate):
                return True
        return False

    def _migrate_optiscaler_ini(self, ini_file):
        """Migrate pre-v0.9-final OptiScaler.ini: replace FGType with FGInput + FGOutput.

        v0.9-final split the single FGType key into separate FGInput and FGOutput keys.
        Games already patched with an older build will have FGType=<value> in their
        per-game INI but no FGInput/FGOutput entries, causing the new DLL to silently
        fall back to nofg.  This migration runs at patch-time and at every fgmod.sh
        launch so users never have to manually touch their INI.
        """
        try:
            if not ini_file.exists():
                return False

            with open(ini_file, 'r') as f:
                content = f.read()

            fg_type_match = re.search(r'^FGType\s*=\s*(\S+)', content, re.MULTILINE)
            if not fg_type_match:
                return True  # Nothing to migrate

            fg_value = fg_type_match.group(1)

            if re.search(r'^FGInput\s*=', content, re.MULTILINE):
                # FGInput already present (INI already in v0.9-final format);
                # just remove the now-unknown FGType line.
                content = re.sub(r'^FGType\s*=\s*\S+\n?', '', content, flags=re.MULTILINE)
                decky.logger.info(f"Removed stale FGType from {ini_file} (FGInput already present)")
            else:
                # Replace the single FGType=X line with FGInput=X then FGOutput=X
                content = re.sub(
                    r'^FGType\s*=\s*\S+',
                    f'FGInput={fg_value}\nFGOutput={fg_value}',
                    content,
                    flags=re.MULTILINE
                )
                decky.logger.info(f"Migrated FGType={fg_value} → FGInput={fg_value}, FGOutput={fg_value} in {ini_file}")

            with open(ini_file, 'w') as f:
                f.write(content)
            return True
        except Exception as e:
            decky.logger.error(f"Failed to migrate OptiScaler.ini: {e}")
            return False

    def _disable_hq_font_auto(self, ini_file):
        """Disable the new HQ font auto mode to avoid missing font assertions on Wine/Proton."""
        try:
            if not ini_file.exists():
                decky.logger.warning(f"OptiScaler.ini not found at {ini_file}")
                return False

            with open(ini_file, 'r') as f:
                content = f.read()

            updated_content = re.sub(r'UseHQFont\s*=\s*auto', 'UseHQFont=false', content)
            if updated_content != content:
                with open(ini_file, 'w') as f:
                    f.write(updated_content)
                decky.logger.info("Set UseHQFont=false to avoid missing font assertions")

            return True
        except Exception as e:
            decky.logger.error(f"Failed to update HQ font setting in OptiScaler.ini: {e}")
            return False

    def _modify_optiscaler_ini(self, ini_file):
        """Modify OptiScaler.ini to set FG defaults, ASI plugin settings, and safe font defaults."""
        try:
            if ini_file.exists():
                with open(ini_file, 'r') as f:
                    content = f.read()
                
                # Replace FGInput=auto with FGInput=nukems (final v0.9+ split FGType into FGInput/FGOutput)
                updated_content = re.sub(r'FGInput\s*=\s*auto', 'FGInput=nukems', content)

                # Replace FGOutput=auto with FGOutput=nukems
                updated_content = re.sub(r'FGOutput\s*=\s*auto', 'FGOutput=nukems', updated_content)
                
                # Replace Fsr4Update=auto with Fsr4Update=true
                updated_content = re.sub(r'Fsr4Update\s*=\s*auto', 'Fsr4Update=true', updated_content)
                
                # Replace LoadAsiPlugins=auto with LoadAsiPlugins=true
                updated_content = re.sub(r'LoadAsiPlugins\s*=\s*auto', 'LoadAsiPlugins=true', updated_content)

                # Disable new HQ font auto mode to avoid missing font assertions on Proton
                updated_content = re.sub(r'UseHQFont\s*=\s*auto', 'UseHQFont=false', updated_content)
                
                with open(ini_file, 'w') as f:
                    f.write(updated_content)
                
                decky.logger.info("Modified OptiScaler.ini to set FGInput=nukems, FGOutput=nukems, Fsr4Update=true, LoadAsiPlugins=true, UseHQFont=false")
                return True
            else:
                decky.logger.warning(f"OptiScaler.ini not found at {ini_file}")
                return False
        except Exception as e:
            decky.logger.error(f"Failed to modify OptiScaler.ini: {e}")
            return False

    async def extract_static_optiscaler(self, selected_default_variant: str = DEFAULT_FSR4_VARIANT) -> dict:
        """Prepare the shared ~/fgmod bundle with all bundled FSR4 runtime variants."""
        try:
            decky.logger.info("Starting extract_static_optiscaler method")

            bin_path = Path(decky.DECKY_PLUGIN_DIR) / "bin"
            extract_path = self._home_path() / "fgmod"
            assets_dir = Path(decky.DECKY_PLUGIN_DIR) / "assets"
            selected_default_variant = self._normalize_fsr4_variant(selected_default_variant)

            if not bin_path.exists():
                return {"status": "error", "message": f"Bin directory not found: {bin_path}"}

            optiscaler_archive = bin_path / OPTISCALER_ARCHIVE_ASSET["name"]
            fsr4_int8_src = bin_path / FSR4_INT8_ASSET["name"]
            fsr4_official_411_src = bin_path / FSR4_OFFICIAL_411_ASSET["name"]
            fsr4_valve_411_src = bin_path / FSR4_VALVE_411_ASSET["name"]
            amdxc64_rdna2_src = bin_path / AMDXC64_RDNA2_ASSET["name"]
            optiscaler_pre10_src = bin_path / OPTISCALER_PRE10_ASSET["name"]
            optipatcher_src = bin_path / OPTIPATCHER_ASSET["name"]
            for required_path, asset in [
                (optiscaler_archive, OPTISCALER_ARCHIVE_ASSET),
                (fsr4_int8_src, FSR4_INT8_ASSET),
                (fsr4_official_411_src, FSR4_OFFICIAL_411_ASSET),
                (fsr4_valve_411_src, FSR4_VALVE_411_ASSET),
                (amdxc64_rdna2_src, AMDXC64_RDNA2_ASSET),
                (optiscaler_pre10_src, OPTISCALER_PRE10_ASSET),
                (optipatcher_src, OPTIPATCHER_ASSET),
            ]:
                if not required_path.exists():
                    return {
                        "status": "error",
                        "message": f"Required bundled asset missing: {asset['name']}",
                    }
                self._verify_bundled_asset(required_path, asset["sha256"], asset["name"])

            if extract_path.exists():
                shutil.rmtree(extract_path)
            extract_path.mkdir(parents=True, exist_ok=True)

            self._extract_archive(optiscaler_archive, extract_path)

            source_file = extract_path / "OptiScaler.dll"
            renames_dir = extract_path / "renames"
            if not self._create_renamed_copies(source_file, renames_dir):
                return {"status": "error", "message": "Failed to prepare renamed OptiScaler proxies."}

            if not self._copy_launcher_scripts(assets_dir, extract_path):
                return {"status": "error", "message": "Failed to copy launcher scripts."}

            plugins_dir = extract_path / "plugins"
            plugins_dir.mkdir(parents=True, exist_ok=True)
            optipatcher_dst = plugins_dir / "OptiPatcher.asi"
            shutil.copy2(optipatcher_src, optipatcher_dst)
            optipatcher_sha256 = self._verify_bundled_asset(
                optipatcher_dst,
                OPTIPATCHER_ASSET["sha256"],
                "Prepared OptiPatcher plugin",
            )

            ini_file = extract_path / "OptiScaler.ini"
            self._modify_optiscaler_ini(ini_file)

            native_upscaler_root = extract_path / FSR4_UPSCALER_FILENAME
            native_upscaler_sha256 = self._verify_bundled_asset(
                native_upscaler_root,
                FSR4_VARIANTS["rdna4-native"]["sha256"],
                "Archive-native FSR4 upscaler",
            )

            rdna4_dir = extract_path / FSR4_VARIANTS["rdna4-native"]["dir_name"]
            rdna4_dir.mkdir(parents=True, exist_ok=True)
            rdna4_upscaler = rdna4_dir / FSR4_UPSCALER_FILENAME
            shutil.copy2(native_upscaler_root, rdna4_upscaler)
            self._verify_bundled_asset(
                rdna4_upscaler,
                FSR4_VARIANTS["rdna4-native"]["sha256"],
                "Prepared rdna4-native FSR4 upscaler",
            )

            for native_variant_id in ("fsr412-int8-lite", "fsr412-int8-full", "fsr412-int8-rdna2"):
                native_dir = extract_path / FSR4_VARIANTS[native_variant_id]["dir_name"]
                native_dir.mkdir(parents=True, exist_ok=True)
                native_dst = native_dir / FSR4_UPSCALER_FILENAME
                self._link_or_copy_file(rdna4_upscaler, native_dst)
                self._verify_bundled_asset(
                    native_dst,
                    FSR4_VARIANTS[native_variant_id]["sha256"],
                    f"Prepared {native_variant_id} FSR4 upscaler",
                )

            official_411_dir = extract_path / FSR4_VARIANTS["rdna34-official-411"]["dir_name"]
            official_411_dir.mkdir(parents=True, exist_ok=True)
            official_411_upscaler = official_411_dir / FSR4_UPSCALER_FILENAME
            self._link_or_copy_file(rdna4_upscaler, official_411_upscaler)
            self._verify_bundled_asset(
                official_411_upscaler,
                FSR4_VARIANTS["rdna34-official-411"]["sha256"],
                "Prepared rdna34-official-411 FSR4 upscaler",
            )
            self._verify_bundled_asset(
                fsr4_official_411_src,
                FSR4_OFFICIAL_411_ASSET["sha256"],
                "Bundled rdna34-official-411 driver override",
            )
            official_411_driver = official_411_dir / FSR4_DRIVER_OVERRIDE_FILENAME
            shutil.copy2(fsr4_official_411_src, official_411_driver)
            self._verify_bundled_asset(
                official_411_driver,
                FSR4_OFFICIAL_411_ASSET["sha256"],
                "Prepared rdna34-official-411 driver override",
            )

            rdna2_valve_dir = extract_path / FSR4_VARIANTS["rdna2-valve-411-pre10"]["dir_name"]
            rdna2_valve_dir.mkdir(parents=True, exist_ok=True)
            rdna2_valve_upscaler = rdna2_valve_dir / FSR4_UPSCALER_FILENAME
            self._link_or_copy_file(rdna4_upscaler, rdna2_valve_upscaler)
            self._verify_bundled_asset(
                rdna2_valve_upscaler,
                FSR4_VARIANTS["rdna2-valve-411-pre10"]["sha256"],
                "Prepared rdna2-valve-411-pre10 FSR4 upscaler",
            )
            self._verify_bundled_asset(
                fsr4_valve_411_src,
                FSR4_VALVE_411_ASSET["sha256"],
                "Bundled rdna2-valve-411-pre10 driver override",
            )
            rdna2_valve_driver = rdna2_valve_dir / FSR4_DRIVER_OVERRIDE_FILENAME
            shutil.copy2(fsr4_valve_411_src, rdna2_valve_driver)
            self._verify_bundled_asset(
                rdna2_valve_driver,
                FSR4_VALVE_411_ASSET["sha256"],
                "Prepared rdna2-valve-411-pre10 driver override",
            )
            self._verify_bundled_asset(
                amdxc64_rdna2_src,
                AMDXC64_RDNA2_ASSET["sha256"],
                "Bundled rdna2-valve-411-pre10 amdxc64 override",
            )
            rdna2_valve_amdxc64 = rdna2_valve_dir / "amdxc64.dll"
            shutil.copy2(amdxc64_rdna2_src, rdna2_valve_amdxc64)
            self._verify_bundled_asset(
                rdna2_valve_amdxc64,
                AMDXC64_RDNA2_ASSET["sha256"],
                "Prepared rdna2-valve-411-pre10 amdxc64 override",
            )
            self._verify_bundled_asset(
                optiscaler_pre10_src,
                OPTISCALER_PRE10_ASSET["sha256"],
                "Bundled rdna2-valve-411-pre10 OptiScaler injector",
            )
            rdna2_valve_injector = rdna2_valve_dir / "OptiScaler.dll"
            shutil.copy2(optiscaler_pre10_src, rdna2_valve_injector)
            self._verify_bundled_asset(
                rdna2_valve_injector,
                OPTISCALER_PRE10_ASSET["sha256"],
                "Prepared rdna2-valve-411-pre10 OptiScaler injector",
            )
            if not self._create_renamed_copies(rdna2_valve_injector, rdna2_valve_dir / "renames"):
                return {"status": "error", "message": "Failed to prepare renamed pre10 OptiScaler proxies."}

            rdna23_dir = extract_path / FSR4_VARIANTS["rdna23-int8"]["dir_name"]
            rdna23_dir.mkdir(parents=True, exist_ok=True)
            self._verify_bundled_asset(
                fsr4_int8_src,
                FSR4_VARIANTS["rdna23-int8"]["sha256"],
                "Bundled rdna23-int8 FSR4 upscaler",
            )
            shutil.copy2(fsr4_int8_src, rdna23_dir / FSR4_UPSCALER_FILENAME)
            self._verify_bundled_asset(
                rdna23_dir / FSR4_UPSCALER_FILENAME,
                FSR4_VARIANTS["rdna23-int8"]["sha256"],
                "Prepared rdna23-int8 FSR4 upscaler",
            )

            selected_default_variant = self._activate_default_fsr4_variant(extract_path, selected_default_variant)
            active_upscaler_sha256 = self._file_sha256(extract_path / FSR4_UPSCALER_FILENAME)

            version_file = extract_path / VERSION_FILENAME
            version_file.write_text(OPTISCALER_ARCHIVE_ASSET["version"], encoding="utf-8")

            install_manifest = {
                "schema_version": 1,
                "installed_at": datetime.now(timezone.utc).isoformat(),
                "optiscaler": {
                    "asset_name": OPTISCALER_ARCHIVE_ASSET["name"],
                    "version": OPTISCALER_ARCHIVE_ASSET["version"],
                    "sha256": OPTISCALER_ARCHIVE_ASSET["sha256"],
                    "native_upscaler_sha256": native_upscaler_sha256,
                },
                "optipatcher": {
                    "asset_name": OPTIPATCHER_ASSET["name"],
                    "version": OPTIPATCHER_ASSET["version"],
                    "sha256": optipatcher_sha256,
                    "target_path": str(optipatcher_dst.relative_to(extract_path)),
                },
                "fsr4_variants": {
                    variant_id: {
                        "label": variant["label"],
                        "dir_name": variant["dir_name"],
                        "path": str((Path(variant["dir_name"]) / FSR4_UPSCALER_FILENAME).as_posix()),
                        "sha256": variant["sha256"],
                        "source_asset_name": variant["source_asset_name"],
                        "source_version": variant["source_version"],
                        "uses_archive_native": bool(variant["uses_archive_native"]),
                        "injector": (
                            {
                                "name": variant["injector"]["name"],
                                "sha256": variant["injector"]["sha256"],
                                "source_asset_name": variant["injector"]["source_asset_name"],
                                "source_version": variant["injector"]["source_version"],
                                "path": str((Path(variant["dir_name"]) / variant["injector"]["name"]).as_posix()),
                            }
                            if isinstance(variant.get("injector"), dict)
                            else None
                        ),
                        "config_overrides": dict(variant.get("config_overrides") or {}),
                        "extra_files": [
                            {
                                "name": extra_file["name"],
                                "sha256": extra_file["sha256"],
                                "source_asset_name": extra_file["source_asset_name"],
                                "source_version": extra_file["source_version"],
                                "path": str((Path(variant["dir_name"]) / extra_file["name"]).as_posix()),
                            }
                            for extra_file in variant.get("extra_files", [])
                        ],
                    }
                    for variant_id, variant in FSR4_VARIANTS.items()
                },
                "selected_default_variant": selected_default_variant,
                "active_root_upscaler": {
                    "path": FSR4_UPSCALER_FILENAME,
                    "sha256": active_upscaler_sha256,
                    "variant": selected_default_variant,
                },
            }
            self._write_json_file(self._install_manifest_path(extract_path), install_manifest)
            self._chown_to_user(extract_path, recursive=True)

            return {
                "status": "success",
                "message": f"Successfully extracted OptiScaler {OPTISCALER_ARCHIVE_ASSET['version']} to ~/fgmod",
                "version": OPTISCALER_ARCHIVE_ASSET["version"],
                "selected_default_variant": selected_default_variant,
                "selected_default_variant_label": FSR4_VARIANTS[selected_default_variant]["label"],
            }
        except Exception as e:
            decky.logger.error(f"Extract failed with exception: {str(e)}")
            import traceback
            decky.logger.error(f"Traceback: {traceback.format_exc()}")
            return {"status": "error", "message": f"Extract failed: {str(e)}"}

    async def run_uninstall_fgmod(self) -> dict:
        try:
            # Remove fgmod directory
            fgmod_path = self._home_path() / "fgmod"
            
            if fgmod_path.exists():
                shutil.rmtree(fgmod_path)
                decky.logger.info(f"Removed directory: {fgmod_path}")
                return {
                    "status": "success", 
                    "output": "Successfully removed fgmod directory"
                }
            else:
                return {
                    "status": "success", 
                    "output": "No fgmod directory found to remove"
                }
            
        except Exception as e:
            decky.logger.error(f"Uninstall error: {str(e)}")
            return {
                "status": "error", 
                "message": f"Uninstall failed: {str(e)}", 
                "output": str(e)
            }

    async def set_default_fsr4_variant(self, selected_default_variant: str = DEFAULT_FSR4_VARIANT) -> dict:
        try:
            fgmod_path = self._home_path() / "fgmod"
            if not fgmod_path.exists():
                return {"status": "error", "message": "OptiScaler bundle not installed. Run Install first."}

            selected_default_variant = self._normalize_fsr4_variant(selected_default_variant)
            manifest = self._load_install_manifest(fgmod_path)
            if not manifest:
                return {"status": "error", "message": "Install manifest missing. Reinstall OptiScaler."}

            selected_default_variant = self._activate_default_fsr4_variant(fgmod_path, selected_default_variant)
            active_upscaler_sha256 = self._file_sha256(fgmod_path / FSR4_UPSCALER_FILENAME)
            manifest["selected_default_variant"] = selected_default_variant
            manifest["active_root_upscaler"] = {
                "path": FSR4_UPSCALER_FILENAME,
                "sha256": active_upscaler_sha256,
                "variant": selected_default_variant,
            }
            manifest["updated_at"] = datetime.now(timezone.utc).isoformat()
            self._write_json_file(self._install_manifest_path(fgmod_path), manifest)
            return {
                "status": "success",
                "output": f"Default FSR4 runtime switched to {FSR4_VARIANTS[selected_default_variant]['label']}.",
                "version": self._fgmod_version(fgmod_path),
                "selected_default_variant": selected_default_variant,
                "selected_default_variant_label": FSR4_VARIANTS[selected_default_variant]["label"],
            }
        except Exception as e:
            decky.logger.error(f"Failed to switch default FSR4 runtime: {e}")
            return {"status": "error", "message": f"Failed to switch default FSR4 runtime: {e}"}

    async def run_install_fgmod(self, selected_default_variant: str = DEFAULT_FSR4_VARIANT) -> dict:
        try:
            decky.logger.info("Starting OptiScaler installation from static bundle")
            selected_default_variant = self._normalize_fsr4_variant(selected_default_variant)

            extract_result = await self.extract_static_optiscaler(selected_default_variant)
            if extract_result["status"] != "success":
                return {
                    "status": "error",
                    "message": f"OptiScaler extraction failed: {extract_result.get('message', 'Unknown error')}"
                }

            return {
                "status": "success",
                "output": (
                    "Successfully installed OptiScaler "
                    f"{extract_result.get('version', OPTISCALER_ARCHIVE_ASSET['version'])} "
                    f"with {extract_result.get('selected_default_variant_label', FSR4_VARIANTS[selected_default_variant]['label'])}."
                ),
                "version": extract_result.get("version", OPTISCALER_ARCHIVE_ASSET["version"]),
                "selected_default_variant": extract_result.get("selected_default_variant", selected_default_variant),
                "selected_default_variant_label": extract_result.get(
                    "selected_default_variant_label",
                    FSR4_VARIANTS[selected_default_variant]["label"],
                ),
            }

        except Exception as e:
            decky.logger.error(f"Unexpected error during installation: {str(e)}")
            return {
                "status": "error",
                "message": f"Installation failed: {str(e)}"
            }

    async def check_fgmod_path(self) -> dict:
        path = self._home_path() / "fgmod"
        required_files = [
            "OptiScaler.dll",
            "OptiScaler.ini",
            "dlssg_to_fsr3_amd_is_better.dll",
            "fakenvapi.dll",
            "fakenvapi.ini",
            "amd_fidelityfx_dx12.dll",
            "amd_fidelityfx_framegeneration_dx12.dll",
            FSR4_FG_VK_FILENAME,
            FSR4_UPSCALER_FILENAME,
            FSR4_UPSCALER_VK_FILENAME,
            "amd_fidelityfx_vk.dll",
            "libxess.dll",
            "libxess_dx11.dll",
            "libxess_fg.dll",
            "libxell.dll",
            "fgmod",
            "fgmod-uninstaller.sh",
            "update-optiscaler-config.py",
            INSTALL_MANIFEST_FILENAME,
        ]

        if not path.exists():
            return {"exists": False}

        self._ensure_archive_native_variant_dirs(path)

        for file_name in required_files:
            if not path.joinpath(file_name).exists():
                return {"exists": False}

        plugins_dir = path / "plugins"
        if not plugins_dir.exists() or not (plugins_dir / "OptiPatcher.asi").exists():
            return {"exists": False}

        for variant_id, variant in FSR4_VARIANTS.items():
            variant_dir = path / variant["dir_name"]
            variant_path = variant_dir / FSR4_UPSCALER_FILENAME
            if not variant_path.exists():
                return {"exists": False}
            injector = variant.get("injector")
            if isinstance(injector, dict):
                if not (variant_dir / injector.get("name", "OptiScaler.dll")).exists():
                    return {"exists": False}
                if not (variant_dir / "renames" / "dxgi.dll").exists():
                    return {"exists": False}
            for extra_file in variant.get("extra_files", []):
                if not (variant_dir / extra_file["name"]).exists():
                    return {"exists": False}

        manifest = self._load_install_manifest(path)
        selected_variant = self._selected_fsr4_variant(path)
        return {
            "exists": True,
            "version": self._fgmod_version(path),
            "selected_fsr4_variant": selected_variant,
            "selected_fsr4_variant_label": FSR4_VARIANTS[selected_variant]["label"],
            "install_manifest_present": bool(manifest),
        }

    def _resolve_target_directory(self, directory: str) -> Path:
        decky.logger.info(f"Resolving target directory: {directory}")
        target = (self._home_path() / directory[2:]) if directory.startswith("~/") else (self._home_path() if directory == "~" else Path(directory).expanduser())
        if not target.exists():
            raise FileNotFoundError(f"Target directory does not exist: {directory}")
        if not target.is_dir():
            raise NotADirectoryError(f"Target path is not a directory: {directory}")
        if not os.access(target, os.W_OK | os.X_OK):
            raise PermissionError(f"Insufficient permissions for {directory}")
        decky.logger.info(f"Resolved directory {directory} to absolute path {target}")
        return target

    def _manual_patch_directory_impl(
        self,
        directory: Path,
        dll_name: str = "dxgi.dll",
        fsr4_variant: str | None = None,
        allow_managed_support_cleanup: bool = False,
    ) -> dict:
        fgmod_path = self._home_path() / "fgmod"
        if not fgmod_path.exists():
            return {
                "status": "error",
                "message": "OptiScaler bundle not installed. Run Install first.",
            }

        optiscaler_dll = fgmod_path / "OptiScaler.dll"
        if not optiscaler_dll.exists():
            return {
                "status": "error",
                "message": "OptiScaler.dll not found in ~/fgmod. Reinstall OptiScaler.",
            }

        if dll_name == "dxgi.dll" and any(p.name.lower() == "rdr2.exe" for p in directory.glob("*.exe")):
            decky.logger.info(f"[Framegen] Auto-selecting winmm.dll for Red Dead Redemption 2 at {directory}")
            dll_name = "winmm.dll"

        self._ensure_archive_native_variant_dirs(fgmod_path)

        preserve_ini = True
        previous_marker_metadata = self._read_marker(directory / MARKER_FILENAME)
        previous_variant = str(previous_marker_metadata.get("fsr4_variant") or "").strip()
        selected_variant = self._selected_fsr4_variant(fgmod_path, fsr4_variant)
        selected_variant_info = FSR4_VARIANTS[selected_variant]
        selected_config_overrides = self._fsr4_variant_config_overrides(selected_variant)
        if previous_variant == "rdna2-valve-411-pre10" and selected_variant != previous_variant:
            selected_config_overrides.setdefault("FSR.Fsr4ForceModel", "auto")
            selected_config_overrides.setdefault("Plugins.LoadCustomAmdxc64OnRdna2", "false")
        if previous_variant and previous_variant != selected_variant:
            selected_config_overrides.setdefault("FSR.Fsr4ForceEnableInt8", "auto")
        selected_upscaler_src = self._fsr4_variant_path(fgmod_path, selected_variant)
        if not selected_upscaler_src.exists():
            selected_upscaler_src = fgmod_path / FSR4_UPSCALER_FILENAME
        if not selected_upscaler_src.exists():
            return {
                "status": "error",
                "message": f"FSR4 upscaler variant not found for {selected_variant}. Reinstall OptiScaler.",
            }
        selected_extra_files = self._fsr4_variant_extra_files(selected_variant)
        optiscaler_version = self._fgmod_version(fgmod_path)
        selected_upscaler_sha256 = self._file_sha256(selected_upscaler_src)

        try:
            decky.logger.info(
                f"Manual patch started for {directory} with FSR4 variant {selected_variant} ({selected_variant_info['label']})"
            )

            backed_up_proxies = self._backup_preexisting_proxy_files(directory, fgmod_path)
            decky.logger.info(
                f"Backed up pre-existing proxy files: {backed_up_proxies}"
                if backed_up_proxies
                else "No pre-existing proxy files required backup"
            )

            removed_patch_files = []
            for filename in dict.fromkeys(PATCH_CLEANUP_FILES):
                path = directory / filename
                if path.exists():
                    path.unlink()
                    removed_patch_files.append(filename)
            decky.logger.info(
                f"Removed stale patch files: {removed_patch_files}"
                if removed_patch_files
                else "No stale patch files found to remove"
            )

            backed_up_originals = []
            removed_managed_support = []
            for dll in ORIGINAL_DLL_BACKUPS:
                source = directory / dll
                backup = directory / f"{dll}.b"
                if not source.exists() or backup.exists():
                    continue
                if allow_managed_support_cleanup and self._is_managed_support_file(source, fgmod_path):
                    source.unlink()
                    removed_managed_support.append(dll)
                    continue
                shutil.move(source, backup)
                backed_up_originals.append(dll)
            if removed_managed_support:
                decky.logger.info(f"Removed managed support files before repatch: {removed_managed_support}")
            decky.logger.info(
                f"Backed up original game DLLs: {backed_up_originals}"
                if backed_up_originals
                else "No original game DLLs required backup"
            )

            variant_renamed = self._fsr4_variant_renamed_proxy_path(fgmod_path, selected_variant, dll_name)
            variant_injector = self._fsr4_variant_injector_path(fgmod_path, selected_variant)
            root_renamed = fgmod_path / "renames" / dll_name
            destination_dll = directory / dll_name
            if variant_renamed and variant_renamed.exists():
                source_for_copy = variant_renamed
            elif variant_injector and variant_injector.exists():
                source_for_copy = variant_injector
            elif root_renamed.exists():
                source_for_copy = root_renamed
            else:
                source_for_copy = optiscaler_dll
            shutil.copy2(source_for_copy, destination_dll)
            decky.logger.info(f"Copied injector DLL from {source_for_copy} to {destination_dll}")

            target_ini = directory / "OptiScaler.ini"
            source_ini = fgmod_path / "OptiScaler.ini"
            if preserve_ini and target_ini.exists():
                decky.logger.info(f"Preserving existing OptiScaler.ini at {target_ini}")
            elif source_ini.exists():
                shutil.copy2(source_ini, target_ini)
                decky.logger.info(f"Copied OptiScaler.ini from {source_ini} to {target_ini}")
            else:
                decky.logger.warning("No OptiScaler.ini found to copy")

            if target_ini.exists():
                self._migrate_optiscaler_ini(target_ini)
                self._disable_hq_font_auto(target_ini)
                self._apply_optiscaler_ini_overrides(target_ini, selected_config_overrides)
                self._apply_game_specific_rules(directory, target_ini)

            plugins_src = fgmod_path / "plugins"
            plugins_dest = directory / "plugins"
            if plugins_src.exists():
                shutil.copytree(plugins_src, plugins_dest, dirs_exist_ok=True)
                decky.logger.info(f"Synced plugins directory from {plugins_src} to {plugins_dest}")
            else:
                decky.logger.warning("Plugins directory missing in fgmod bundle")

            d3d12_src = fgmod_path / "D3D12_Optiscaler"
            d3d12_dest = directory / "D3D12_Optiscaler"
            if d3d12_src.exists():
                shutil.copytree(d3d12_src, d3d12_dest, dirs_exist_ok=True)
                decky.logger.info(f"Copied D3D12_Optiscaler directory to {d3d12_dest}")
            else:
                decky.logger.warning("D3D12_Optiscaler directory missing in fgmod bundle")

            copied_support = []
            missing_support = []
            for filename in SUPPORT_FILES:
                source = fgmod_path / filename
                dest = directory / filename
                if source.exists():
                    shutil.copy2(source, dest)
                    copied_support.append(filename)
                else:
                    missing_support.append(filename)

            upscaler_dest = directory / FSR4_UPSCALER_FILENAME
            shutil.copy2(selected_upscaler_src, upscaler_dest)
            copied_support.append(FSR4_UPSCALER_FILENAME)

            for extra_file in selected_extra_files:
                source = self._fsr4_variant_extra_file_path(fgmod_path, selected_variant, extra_file["name"])
                dest = directory / extra_file["name"]
                if source.exists():
                    shutil.copy2(source, dest)
                    copied_support.append(extra_file["name"])
                else:
                    missing_support.append(extra_file["name"])

            if copied_support:
                decky.logger.info(f"Copied support files: {copied_support}")
            if missing_support:
                decky.logger.warning(f"Support files missing from fgmod bundle: {missing_support}")

            self._chown_to_user(destination_dll)
            if target_ini.exists():
                try:
                    target_ini.chmod(0o644)
                except Exception:
                    pass
                self._chown_to_user(target_ini)
            if plugins_dest.exists():
                self._chown_to_user(plugins_dest, recursive=True)
            if d3d12_dest.exists():
                self._chown_to_user(d3d12_dest, recursive=True)
            for filename in copied_support:
                self._chown_to_user(directory / filename)

            decky.logger.info(f"Manual patch complete for {directory}")
            return {
                "status": "success",
                "dll_name": dll_name,
                "message": (
                    f"OptiScaler files copied to {directory} using "
                    f"{selected_variant_info['label']}"
                ),
                "fsr4_variant": selected_variant,
                "fsr4_variant_label": selected_variant_info["label"],
                "fsr4_upscaler_sha256": selected_upscaler_sha256,
                "optiscaler_version": optiscaler_version,
            }

        except PermissionError as exc:
            decky.logger.error(f"Manual patch permission error: {exc}")
            return {
                "status": "error",
                "message": f"Permission error while patching: {exc}",
            }
        except Exception as exc:
            decky.logger.error(f"Manual patch failed: {exc}")
            return {
                "status": "error",
                "message": f"Manual patch failed: {exc}",
            }

    def _manual_unpatch_directory_impl(self, directory: Path) -> dict:
        try:
            decky.logger.info(f"Manual unpatch started for {directory}")

            removed_files = []
            for filename in set(INJECTOR_FILENAMES + SUPPORT_FILES + VARIANT_EXTRA_FILENAMES + [FSR4_UPSCALER_FILENAME]):
                path = directory / filename
                if path.exists():
                    path.unlink()
                    removed_files.append(filename)
            decky.logger.info(f"Removed injector/support files: {removed_files}" if removed_files else "No injector/support files found to remove")

            legacy_removed = []
            for legacy in LEGACY_FILES:
                path = directory / legacy
                if path.exists():
                    try:
                        path.unlink()
                    except IsADirectoryError:
                        shutil.rmtree(path, ignore_errors=True)
                    legacy_removed.append(legacy)
            decky.logger.info(f"Removed legacy artifacts: {legacy_removed}" if legacy_removed else "No legacy artifacts present")

            plugins_dir = directory / "plugins"
            if plugins_dir.exists():
                shutil.rmtree(plugins_dir, ignore_errors=True)
                decky.logger.info(f"Removed plugins directory at {plugins_dir}")

            d3d12_dir = directory / "D3D12_Optiscaler"
            if d3d12_dir.exists():
                shutil.rmtree(d3d12_dir, ignore_errors=True)
                decky.logger.info(f"Removed D3D12_Optiscaler directory from {d3d12_dir}")

            restored_backups = []
            for dll in dict.fromkeys(RESTORABLE_BACKUP_FILES):
                backup = directory / f"{dll}.b"
                original = directory / dll
                if backup.exists():
                    if original.exists():
                        original.unlink()
                    shutil.move(backup, original)
                    restored_backups.append(dll)
            decky.logger.info(f"Restored backups: {restored_backups}" if restored_backups else "No backups found to restore")

            uninstaller = directory / "fgmod-uninstaller.sh"
            if uninstaller.exists():
                uninstaller.unlink()
                decky.logger.info(f"Removed fgmod uninstaller at {uninstaller}")

            decky.logger.info(f"Manual unpatch complete for {directory}")
            return {
                "status": "success",
                "message": f"OptiScaler files removed from {directory}",
            }

        except PermissionError as exc:
            decky.logger.error(f"Manual unpatch permission error: {exc}")
            return {
                "status": "error",
                "message": f"Permission error while unpatching: {exc}",
            }
        except Exception as exc:
            decky.logger.error(f"Manual unpatch failed: {exc}")
            return {
                "status": "error",
                "message": f"Manual unpatch failed: {exc}",
            }

    # ── Steam library discovery ───────────────────────────────────────────────

    def _home_path(self) -> Path:
        user_home = getattr(decky, "DECKY_USER_HOME", None) or os.environ.get("DECKY_USER_HOME") or getattr(decky, "HOME", None) or os.environ.get("HOME", "")
        return Path(str(user_home))

    def _chown_to_user(self, path: Path, recursive: bool = False) -> None:
        try:
            if os.geteuid() != 0 or not path.exists():
                return
            st = self._home_path().stat()
            uid, gid = st.st_uid, st.st_gid
            if uid == 0 and gid == 0:
                return
            os.chown(path, uid, gid)
            if recursive and path.is_dir():
                for root, dirs, files in os.walk(path):
                    for d in dirs:
                        try:
                            os.chown(os.path.join(root, d), uid, gid)
                        except Exception:
                            pass
                    for f in files:
                        try:
                            os.chown(os.path.join(root, f), uid, gid)
                        except Exception:
                            pass
        except Exception as exc:
            decky.logger.warning(f"[Framegen] chown failed for {path}: {exc}")

    def _steam_root_candidates(self) -> list[Path]:
        home = self._home_path()
        candidates = [
            home / ".local" / "share" / "Steam",
            home / ".steam" / "steam",
            home / ".steam" / "root",
            home / ".var" / "app" / "com.valvesoftware.Steam" / "home" / ".local" / "share" / "Steam",
            home / ".var" / "app" / "com.valvesoftware.Steam" / "home" / ".steam" / "steam",
        ]
        unique: list[Path] = []
        seen: set[str] = set()
        for c in candidates:
            key = str(c)
            if key not in seen:
                unique.append(c)
                seen.add(key)
        return unique

    def _steam_library_paths(self) -> list[Path]:
        library_paths: list[Path] = []
        seen: set[str] = set()
        for steam_root in self._steam_root_candidates():
            if steam_root.exists():
                key = str(steam_root)
                if key not in seen:
                    library_paths.append(steam_root)
                    seen.add(key)
            library_file = steam_root / "steamapps" / "libraryfolders.vdf"
            if not library_file.exists():
                continue
            try:
                with open(library_file, "r", encoding="utf-8", errors="replace") as f:
                    for line in f:
                        if '"path"' not in line:
                            continue
                        path = line.split('"path"', 1)[1].strip().strip('"').replace("\\\\", "/")
                        candidate = Path(path)
                        key = str(candidate)
                        if key not in seen:
                            library_paths.append(candidate)
                            seen.add(key)
            except Exception as exc:
                decky.logger.error(f"[Framegen] failed to parse libraryfolders: {library_file}: {exc}")
        return library_paths

    def _find_installed_games(self, appid: str | None = None) -> list[dict]:
        games: list[dict] = []
        for library_path in self._steam_library_paths():
            steamapps_path = library_path / "steamapps"
            if not steamapps_path.exists():
                continue
            for appmanifest in steamapps_path.glob("appmanifest_*.acf"):
                game_info: dict = {"appid": "", "name": "", "library_path": str(library_path), "install_path": ""}
                install_dir = ""
                try:
                    with open(appmanifest, "r", encoding="utf-8", errors="replace") as f:
                        for line in f:
                            if '"appid"' in line:
                                game_info["appid"] = line.split('"appid"', 1)[1].strip().strip('"')
                            elif '"name"' in line:
                                game_info["name"] = line.split('"name"', 1)[1].strip().strip('"')
                            elif '"installdir"' in line:
                                install_dir = line.split('"installdir"', 1)[1].strip().strip('"')
                except Exception as exc:
                    decky.logger.error(f"[Framegen] skipping manifest {appmanifest}: {exc}")
                    continue
                if not game_info["appid"] or not game_info["name"]:
                    continue
                if "Proton" in game_info["name"] or "Steam Linux Runtime" in game_info["name"]:
                    continue
                install_path = steamapps_path / "common" / install_dir if install_dir else Path()
                game_info["install_path"] = str(install_path)
                if appid is None or str(game_info["appid"]) == str(appid):
                    games.append(game_info)
        deduped: dict[str, dict] = {}
        for game in games:
            deduped[str(game["appid"])] = game
        return sorted(deduped.values(), key=lambda g: g["name"].lower())

    def _game_record(self, appid: str) -> dict | None:
        target_id = str(appid)
        with self._cache_lock:
            cached = list(self._cached_games) if self._cached_games else None
        if cached:
            for game in cached:
                if str(game.get("appid")) == target_id:
                    install_path = game.get("install_dir") or game.get("install_path") or ""
                    if install_path:
                        return {
                            "appid": str(game["appid"]),
                            "launcher_appid": str(game.get("launcher_appid") or ""),
                            "name": game["name"],
                            "install_path": install_path,
                            "source": game.get("source"),
                            "launch_options": game.get("launch_options", ""),
                        }

        matches = self._find_installed_games(appid)
        if matches:
            return matches[0]
        for game in self._find_unifideck_games():
            if str(game.get("appid")) == str(appid) and game.get("install_dir"):
                return {
                    "appid": str(game["appid"]),
                    "launcher_appid": str(game.get("launcher_appid") or ""),
                    "name": game["name"],
                    "install_path": game["install_dir"],
                    "source": game.get("source"),
                    "launch_options": game.get("launch_options", ""),
                }
        return None

    # ── Patch target auto-detection ───────────────────────────────────────────

    def _normalized_path_string(self, value: str) -> str:
        normalized = value.lower().replace("\\", "/")
        normalized = normalized.replace("z:/", "/")
        normalized = normalized.replace("//", "/")
        return normalized

    def _candidate_executables(self, install_root: Path) -> list[Path]:
        if not install_root.exists():
            return []
        candidates: list[Path] = []
        try:
            for exe in install_root.rglob("*.exe"):
                if exe.is_file():
                    candidates.append(exe)
        except Exception as exc:
            decky.logger.error(f"[Framegen] exe scan failed for {install_root}: {exc}")
        return candidates

    def _exe_score(self, exe: Path, install_root: Path, game_name: str) -> int:
        normalized = self._normalized_path_string(str(exe))
        name = exe.name.lower()
        score = 0
        if normalized.endswith("-win64-shipping.exe"):
            score += 300
        if "shipping.exe" in name:
            score += 220
        if "/binaries/win64/" in normalized:
            score += 200
        if "/win64/" in normalized:
            score += 80
        if exe.parent == install_root:
            score += 20
        sanitized_game = re.sub(r"[^a-z0-9]", "", game_name.lower())
        sanitized_name = re.sub(r"[^a-z0-9]", "", exe.stem.lower())
        sanitized_root = re.sub(r"[^a-z0-9]", "", install_root.name.lower())
        if sanitized_game and sanitized_game in sanitized_name:
            score += 120
        if sanitized_root and sanitized_root in sanitized_name:
            score += 90
        for bad in BAD_EXE_SUBSTRINGS:
            if bad in normalized:
                score -= 200
        score -= len(exe.parts)
        return score

    def _best_running_executable(self, candidates: list[Path]) -> Path | None:
        if not candidates:
            return None
        try:
            result = subprocess.run(["ps", "-eo", "args="], capture_output=True, text=True, check=False)
            process_lines = result.stdout.splitlines()
        except Exception as exc:
            decky.logger.error(f"[Framegen] running exe scan failed: {exc}")
            return None
        normalized_candidates = [(exe, self._normalized_path_string(str(exe))) for exe in candidates]
        matches: list[tuple[int, Path]] = []
        for line in process_lines:
            normalized_line = self._normalized_path_string(line)
            for exe, normalized_exe in normalized_candidates:
                if normalized_exe in normalized_line:
                    matches.append((len(normalized_exe), exe))
        if not matches:
            return None
        matches.sort(key=lambda item: item[0], reverse=True)
        return matches[0][1]

    def _guess_patch_target(self, game_info: dict) -> tuple[Path, Path | None]:
        install_root = Path(game_info["install_path"])
        candidates = self._candidate_executables(install_root)
        if not candidates:
            return install_root, None
        running_exe = self._best_running_executable(candidates)
        if running_exe:
            return running_exe.parent, running_exe
        best = max(candidates, key=lambda exe: self._exe_score(exe, install_root, game_info["name"]))
        return best.parent, best

    def _is_game_running(self, game_info: dict) -> bool:
        install_root = Path(game_info["install_path"])
        candidates = self._candidate_executables(install_root)
        return self._best_running_executable(candidates) is not None

    # ── Marker file tracking ──────────────────────────────────────────────────

    def _find_marker(self, install_root: Path) -> Path | None:
        if not install_root.exists():
            return None
        try:
            for marker in install_root.rglob(MARKER_FILENAME):
                if marker.is_file():
                    return marker
        except Exception:
            pass
        return None

    def _read_marker(self, marker_path: Path) -> dict:
        try:
            with open(marker_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _write_marker(
        self,
        marker_path: Path,
        *,
        appid: str,
        game_name: str,
        dll_name: str,
        target_dir: Path,
        original_launch_options: str,
        backed_up_files: list[str],
        optiscaler_version: str | None = None,
        fsr4_variant: str | None = None,
        fsr4_upscaler_sha256: str | None = None,
    ) -> None:
        normalized_variant = self._normalize_fsr4_variant(fsr4_variant)
        variant_info = FSR4_VARIANTS[normalized_variant]
        payload = {
            "appid": str(appid),
            "game_name": game_name,
            "dll_name": dll_name,
            "target_dir": str(target_dir),
            "original_launch_options": original_launch_options,
            "backed_up_files": backed_up_files,
            "optiscaler_version": optiscaler_version,
            "fsr4_variant": normalized_variant,
            "fsr4_variant_label": variant_info["label"],
            "fsr4_upscaler_sha256": fsr4_upscaler_sha256,
            "managed_files": [
                {
                    "path": str(target_dir / FSR4_UPSCALER_FILENAME),
                    "sha256": fsr4_upscaler_sha256,
                    "kind": "fsr4-upscaler",
                    "variant": normalized_variant,
                }
            ],
            "patched_at": datetime.now(timezone.utc).isoformat(),
        }
        self._write_json_file(marker_path, payload)
        self._chown_to_user(marker_path)

    # ── Launch options helpers ────────────────────────────────────────────────

    def _build_managed_launch_options(self, dll_name: str) -> str:
        if dll_name == "OptiScaler.asi":
            return "SteamDeck=0 %command%"
        base = dll_name.replace(".dll", "")
        return f"WINEDLLOVERRIDES={base}=n,b SteamDeck=0 %command%"

    def _is_managed_launch_options(self, opts: str) -> bool:
        if not opts or not opts.strip():
            return False
        normalized = " ".join(opts.strip().split())
        for dll_name in VALID_DLL_NAMES:
            if dll_name == "OptiScaler.asi":
                continue
            base = dll_name.replace(".dll", "")
            if f"WINEDLLOVERRIDES={base}=n,b" in normalized:
                return True
        if "fgmod/fgmod" in normalized:
            return True
        return False

    def _parse_shortcuts_vdf(self, vdf_path: Path) -> list[dict]:
        """Parse Steam's binary shortcuts.vdf without external dependencies."""
        import struct
        import zlib

        data = vdf_path.read_bytes()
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
                if val_type == 0x08:  # End of map
                    break
                key = read_cstring()
                if val_type == 0x00:  # Nested map
                    result[key] = read_map()
                elif val_type == 0x01:  # String
                    result[key] = read_cstring()
                elif val_type == 0x02:  # Int32
                    result[key] = struct.unpack_from("<I", data, pos)[0]
                    pos += 4
                else:
                    # Unknown type; abort parsing this map safely
                    break
            return result

        root = read_map()
        shortcuts_map = root.get("shortcuts", root)
        if not isinstance(shortcuts_map, dict):
            return []

        unifideck_pattern = re.compile(
            r"\b(epic|gog|amazon|ubisoft|microsoft|ea|xcloud):([a-zA-Z0-9][a-zA-Z0-9._-]*)",
            re.IGNORECASE,
        )
        compat_path_pattern = re.compile(
            r'STEAM_COMPAT_DATA_PATH\s*=\s*"?([^"\s]+)"?',
            re.IGNORECASE,
        )
        games = []
        for entry in shortcuts_map.values():
            if not isinstance(entry, dict):
                continue
            launch_options = str(entry.get("LaunchOptions", "") or "").strip()
            is_unifideck = bool(unifideck_pattern.search(launch_options))
            app_name = str(entry.get("AppName", "") or entry.get("appname", "")).strip()
            exe = str(entry.get("Exe", "") or entry.get("exe", "")).strip()
            appid = entry.get("appid")
            if not appid and exe and app_name:
                appid = (zlib.crc32((exe + app_name).encode("utf-8")) | 0x80000000) & 0xFFFFFFFF
            if appid and app_name:
                start_dir = str(entry.get("StartDir", "") or "").strip().strip('"')
                exe_clean = exe.strip('"')
                compat_match = compat_path_pattern.search(launch_options)
                compat_path = compat_match.group(1).rstrip("/") if compat_match else ""
                if not compat_path:
                    for path_str in (start_dir, exe_clean):
                        dir_match = re.search(r"(.*/compatdata/[^/]+)", path_str)
                        if dir_match:
                            compat_path = dir_match.group(1).rstrip("/")
                            break
                is_nsl = False
                if not is_unifideck and compat_path and "/compatdata/" in compat_path:
                    if self._is_nonsteamlaunchers_launcher_shortcut(app_name, exe_clean, launch_options):
                        games.append({
                            "appid": str(appid),
                            "name": app_name,
                            "install_found": True,
                            "source": "_nsl_launcher",
                            "compat_path": compat_path,
                            "launch_options": launch_options,
                            "install_dir": "",
                        })
                        continue
                    is_nsl = True

                install_dir = ""
                if is_nsl:
                    install_dir = self._resolve_nonsteamlaunchers_install_dir(
                        compat_path, app_name, exe_clean, start_dir
                    )
                elif not is_unifideck:
                    candidate = start_dir or (str(Path(exe_clean).parent) if exe_clean else "")
                    if candidate and Path(candidate).exists():
                        install_dir = self._resolve_unifideck_install_dir(candidate)

                source = "unifideck" if is_unifideck else ("nonsteamlaunchers" if is_nsl else "non_steam")
                games.append({
                    "appid": str(appid),
                    "name": app_name,
                    "install_found": bool(install_dir) if is_nsl else True,
                    "source": source,
                    "launch_options": launch_options,
                    "install_dir": install_dir,
                })
        return games

    def _is_nonsteamlaunchers_launcher_shortcut(self, app_name: str, exe_clean: str, launch_options: str) -> bool:
        """Return True if a NonSteamLaunchers shortcut is a launcher/utility rather than a game."""
        name_lower = app_name.strip().lower()
        launcher_names = {
            "nonsteamlaunchers",
            "ea app",
            "repair ea app",
            "epic games",
            "epic games launcher",
            "gog galaxy",
            "rockstar games launcher",
            "ubisoft connect",
            "battle.net",
            "amazon games",
            "itch.io",
            "legacy games",
            "humble games collection",
            "indiegala client",
            "glyph",
            "minecraft launcher",
            "playstation plus",
            "vk play",
            "hoyoplay",
            "game jolt client",
            "artix game launcher",
            "vortex",
        }
        if name_lower in launcher_names:
            return True

        # Check if there are any arguments after %command% (games launched via URI/args have them)
        after_cmd = ""
        cmd_match = re.search(r"%command%(.*)", launch_options, re.IGNORECASE)
        if cmd_match:
            after_cmd = cmd_match.group(1).strip()

        exe_name = Path(exe_clean).name.lower() if exe_clean else ""
        launcher_exes = {
            "ealauncher.exe",
            "eaappinstaller.exe",
            "epicgameslauncher.exe",
            "galaxyclient.exe",
            "launcher.exe",
            "upc.exe",
            "battle.net.exe",
            "battle.net launcher.exe",
            "amazongames.exe",
        }
        if not after_cmd and (exe_name in launcher_exes or not exe_name.endswith(".exe")):
            return True
        return False

    def _resolve_nonsteamlaunchers_install_dir(
        self, compat_path: str, app_name: str, exe_clean: str, start_dir: str
    ) -> str:
        """Resolve the actual game installation directory inside a NonSteamLaunchers prefix."""
        launcher_exes = {
            "ealauncher.exe",
            "ealaunchhelper.exe",
            "eaappinstaller.exe",
            "epicgameslauncher.exe",
            "galaxyclient.exe",
            "launcher.exe",
            "upc.exe",
            "battle.net.exe",
            "battle.net launcher.exe",
            "amazongames.exe",
        }
        exe_path = Path(exe_clean) if exe_clean else None
        if exe_path and exe_path.name.lower().endswith(".exe") and exe_path.name.lower() not in launcher_exes:
            if exe_path.parent.exists():
                return self._resolve_unifideck_install_dir(str(exe_path.parent))

        drive_c = Path(compat_path) / "pfx" / "drive_c"
        if not drive_c.exists():
            return ""

        dedicated_roots = [
            drive_c / "Program Files" / "EA Games",
            drive_c / "Program Files" / "Epic Games",
            drive_c / "Program Files" / "Rockstar Games",
            drive_c / "Program Files" / "GOG Galaxy" / "Games",
            drive_c / "Program Files (x86)" / "GOG Galaxy" / "Games",
            drive_c / "GOG Games",
            drive_c / "Program Files (x86)" / "Ubisoft" / "Ubisoft Game Launcher" / "games",
            drive_c / "Program Files" / "Ubisoft" / "Ubisoft Game Launcher" / "games",
            drive_c / "Program Files (x86)" / "Origin Games",
            drive_c / "Program Files (x86)" / "Battle.net",
            drive_c / "Games",
        ]
        generic_roots = [
            drive_c / "Program Files",
            drive_c / "Program Files (x86)",
        ]
        skip_dirs = {
            "launcher",
            "ea desktop",
            "electronic arts",
            "gog galaxy",
            "epic games",
            "rockstar games",
            "ubisoft",
            "common files",
            "internet explorer",
            "windows defender",
            "windows media player",
            "windows nt",
            "windows photo viewer",
            "windows portable devices",
            "windows sidebar",
            "windowsapps",
            "reference assemblies",
            "msbuild",
            "microsoft",
            "directx",
            "directxredist",
            "epic online services",
            "launcherprereq",
        }

        def sanitize(text: str) -> str:
            cleaned = re.sub(r"[™®©]", "", text.lower())
            cleaned = re.sub(r"[^a-z0-9]", "", cleaned)
            return cleaned

        target_sanitized = sanitize(app_name)
        best_dir: Path | None = None
        best_score = 0

        def evaluate_root(root: Path, bonus: int) -> None:
            nonlocal best_dir, best_score
            if not root.is_dir():
                return
            try:
                for child in root.iterdir():
                    if not child.is_dir():
                        continue
                    if child.name.lower() in skip_dirs:
                        continue
                    child_sanitized = sanitize(child.name)
                    if not child_sanitized or not target_sanitized:
                        continue
                    score = 0
                    if child_sanitized == target_sanitized:
                        score = 100 + bonus
                    elif target_sanitized in child_sanitized:
                        score = 80 + bonus
                    elif child_sanitized in target_sanitized:
                        score = 60 + bonus
                    if score > 0:
                        has_exe = any(child.glob("*.exe")) or any(child.glob("*/*.exe")) or any(child.glob("*/Binaries/Win64/*.exe"))
                        if has_exe:
                            score += 20
                        if score > best_score:
                            best_score = score
                            best_dir = child
            except Exception:
                pass

        for root in dedicated_roots:
            evaluate_root(root, bonus=20)
        if not best_dir:
            for root in generic_roots:
                evaluate_root(root, bonus=0)

        if best_dir:
            return self._resolve_unifideck_install_dir(str(best_dir))
        return ""

    def _load_unifideck_installed_map(self, home_path: Path) -> dict[str, str]:
        """Load installed store:id -> install_dir from ~/.local/share/unifideck/games.map."""
        games_map = home_path / ".local" / "share" / "unifideck" / "games.map"
        if not games_map.exists():
            return {}
        installed_map: dict[str, str] = {}
        try:
            for line in games_map.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if not line or "|" not in line:
                    continue
                parts = line.split("|")
                store_id = parts[0].strip().lower()
                install_dir = parts[2].strip() if len(parts) >= 3 else ""
                if store_id:
                    installed_map[store_id] = install_dir
        except Exception as exc:
            decky.logger.warning(f"Failed to read Unifideck games.map: {exc}")
        return installed_map

    def _resolve_unifideck_install_dir(self, install_dir: str) -> str:
        """Resolve Unreal Engine */Binaries/Win64 directory when present."""
        if not install_dir:
            return install_dir
        base = Path(install_dir)
        if not base.exists():
            return install_dir
        for win64_dir in base.glob("*/Binaries/Win64"):
            if win64_dir.parent.parent.name.lower() == "engine":
                continue
            if win64_dir.is_dir() and any(win64_dir.glob("*.exe")):
                return str(win64_dir)
        return install_dir

    def _scan_nsl_compatdata_games(
        self,
        home_path: Path,
        launcher_by_pfx: dict[str, dict],
        seen_install_dirs: set[str],
    ) -> list[dict]:
        """Scan compatdata/*Launcher and NonSteamLaunchers prefixes directly for installed games without dedicated Steam shortcuts."""
        import zlib

        compat_roots = [
            home_path / ".local" / "share" / "Steam" / "steamapps" / "compatdata",
            home_path / ".steam" / "steam" / "steamapps" / "compatdata",
        ]
        skip_dirs = {
            "launcher",
            "social club",
            "ea desktop",
            "electronic arts",
            "gog galaxy",
            "epic games",
            "rockstar games",
            "ubisoft",
            "ubisoft game launcher",
            "battle.net",
            "common files",
            "internet explorer",
            "windows defender",
            "windows media player",
            "windows nt",
            "windows photo viewer",
            "windows portable devices",
            "windows sidebar",
            "windowsapps",
            "reference assemblies",
            "msbuild",
            "microsoft",
            "directx",
            "directxredist",
            "epic online services",
            "launcherprereq",
        }

        discovered: list[dict] = []
        visited_prefixes: set[str] = set()

        for compat_root in compat_roots:
            if not compat_root.is_dir():
                continue
            try:
                entries = sorted(compat_root.iterdir(), key=lambda p: p.name.lower())
            except Exception:
                continue

            for prefix_dir in entries:
                name_lower = prefix_dir.name.lower()
                if not (name_lower.endswith("launcher") or name_lower == "nonsteamlaunchers"):
                    continue
                try:
                    resolved_pfx = str(prefix_dir.resolve())
                except Exception:
                    resolved_pfx = str(prefix_dir)
                if resolved_pfx in visited_prefixes:
                    continue
                visited_prefixes.add(resolved_pfx)

                drive_c = prefix_dir / "pfx" / "drive_c"
                if not drive_c.is_dir():
                    continue

                dedicated_roots = [
                    drive_c / "Program Files" / "EA Games",
                    drive_c / "Program Files" / "Epic Games",
                    drive_c / "Program Files" / "Rockstar Games",
                    drive_c / "Program Files" / "GOG Galaxy" / "Games",
                    drive_c / "Program Files (x86)" / "GOG Galaxy" / "Games",
                    drive_c / "GOG Games",
                    drive_c / "Program Files (x86)" / "Ubisoft" / "Ubisoft Game Launcher" / "games",
                    drive_c / "Program Files" / "Ubisoft" / "Ubisoft Game Launcher" / "games",
                    drive_c / "Program Files (x86)" / "Origin Games",
                    drive_c / "Games",
                ]

                launcher_info = launcher_by_pfx.get(resolved_pfx, {})
                default_lo = f'STEAM_COMPAT_DATA_PATH="{prefix_dir}/" %command%'

                for game_root in dedicated_roots:
                    if not game_root.is_dir():
                        continue
                    try:
                        children = sorted(game_root.iterdir(), key=lambda p: p.name.lower())
                    except Exception:
                        continue
                    for child in children:
                        if not child.is_dir() or child.name.lower() in skip_dirs:
                            continue
                        has_exe = (
                            any(child.glob("*.exe"))
                            or any(child.glob("*/*.exe"))
                            or any(child.glob("*/Binaries/Win64/*.exe"))
                        )
                        if not has_exe:
                            continue
                        install_dir = self._resolve_unifideck_install_dir(str(child))
                        try:
                            resolved_install = str(Path(install_dir).resolve())
                        except Exception:
                            resolved_install = install_dir
                        if resolved_install in seen_install_dirs:
                            continue
                        seen_install_dirs.add(resolved_install)

                        synthetic_appid = (zlib.crc32(resolved_install.encode("utf-8")) | 0x80000000) & 0xFFFFFFFF
                        discovered.append({
                            "appid": str(synthetic_appid),
                            "launcher_appid": str(launcher_info.get("appid") or ""),
                            "name": child.name,
                            "install_found": True,
                            "source": "nonsteamlaunchers",
                            "launch_options": launcher_info.get("launch_options") or default_lo,
                            "install_dir": install_dir,
                        })
        return discovered

    def _find_unifideck_games(self) -> list[dict]:
        """Discover installed Unifideck and NonSteamLaunchers games from Steam userdata and compatdata."""
        try:
            home_path = self._home_path()
        except TypeError:
            home_path = self._home_path()

        userdata_dir = home_path / ".local" / "share" / "Steam" / "userdata"
        installed_map = self._load_unifideck_installed_map(home_path)
        unifideck_pattern = re.compile(
            r"\b(epic|gog|amazon|ubisoft|microsoft|ea|xcloud):([a-zA-Z0-9][a-zA-Z0-9._-]*)",
            re.IGNORECASE,
        )

        games = []
        seen_appids = set()
        launcher_by_pfx: dict[str, dict] = {}
        seen_nsl_dirs: set[str] = set()

        if userdata_dir.exists():
            for vdf_path in userdata_dir.glob("*/config/shortcuts.vdf"):
                try:
                    for game in self._parse_shortcuts_vdf(vdf_path):
                        if game.get("source") == "_nsl_launcher":
                            cp = game.get("compat_path", "")
                            if cp:
                                try:
                                    resolved_cp = str(Path(cp).resolve())
                                except Exception:
                                    resolved_cp = cp
                                if resolved_cp not in launcher_by_pfx:
                                    launcher_by_pfx[resolved_cp] = {
                                        "appid": game["appid"],
                                        "launch_options": game.get("launch_options", ""),
                                    }
                            continue
                        if game.get("source") == "unifideck":
                            if installed_map:
                                match = unifideck_pattern.search(game.get("launch_options", ""))
                                if not match:
                                    continue
                                key = f"{match.group(1).lower()}:{match.group(2).lower()}"
                                if key not in installed_map:
                                    continue
                                game["install_dir"] = self._resolve_unifideck_install_dir(installed_map[key])
                        if game.get("source") == "nonsteamlaunchers" and game.get("install_dir"):
                            try:
                                seen_nsl_dirs.add(str(Path(game["install_dir"]).resolve()))
                            except Exception:
                                seen_nsl_dirs.add(game["install_dir"])
                        if game["appid"] not in seen_appids:
                            seen_appids.add(game["appid"])
                            games.append(game)
                except Exception as exc:
                    decky.logger.warning(f"Failed to parse {vdf_path}: {exc}")

        for scanned_game in self._scan_nsl_compatdata_games(home_path, launcher_by_pfx, seen_nsl_dirs):
            if scanned_game["appid"] not in seen_appids:
                seen_appids.add(scanned_game["appid"])
                games.append(scanned_game)

        return games

    def _scan_all_installed_games_sync(self) -> list[dict]:
        games: list[dict] = []
        for game in self._find_installed_games():
            install_root = Path(game["install_path"])
            games.append({
                "appid": str(game["appid"]),
                "name": game["name"],
                "install_found": install_root.exists(),
                "source": "steam",
                "install_dir": str(install_root),
            })
        games.extend(self._find_unifideck_games())
        return games

    async def list_installed_games(self, force_refresh: bool = False) -> dict:
        try:
            if not force_refresh:
                with self._cache_lock:
                    cached = list(self._cached_games) if self._cached_games is not None else None
                    cached_at = self._cached_at
                if cached is not None:
                    # If cache was only loaded from disk and startup scan hasn't finished yet, ensure scan is running
                    if self._scan_task is None:
                        self._start_background_games_scan()
                    return {
                        "status": "success",
                        "games": cached,
                        "cached": True,
                        "cached_at": cached_at,
                    }

            task = self._start_background_games_scan() if not force_refresh else None
            if task is not None:
                games = await task
            else:
                games = await self._refresh_games_cache_async()

            with self._cache_lock:
                cached_at = self._cached_at
            return {
                "status": "success",
                "games": list(games),
                "cached": False,
                "cached_at": cached_at,
            }
        except Exception as e:
            decky.logger.error(str(e))
            return {"status": "error", "message": str(e)}

    async def get_path_defaults(self) -> dict:
        try:
            home_path = self._home_path()
        except TypeError:
            home_path = self._home_path()

        steam_common = home_path / ".local" / "share" / "Steam" / "steamapps" / "common"

        return {
            "home": str(home_path),
            "steam_common": str(steam_common),
        }

    async def log_error(self, error: str) -> None:
        decky.logger.error(f"FRONTEND: {error}")

    def _apply_re_engine_rules(self, target_dir: Path) -> None:
        """Apply RE Engine (re_chunk_000.pak) OptiScaler.ini tweaks when detected."""
        if not (target_dir / "re_chunk_000.pak").exists():
            return
        ini_path = target_dir / "OptiScaler.ini"
        if not ini_path.exists():
            return
        try:
            content = ini_path.read_text(encoding="utf-8", errors="ignore")
            updated = re.sub(r"(?im)^Dxgi\s*=.*$", "Dxgi=false", content)
            if updated != content:
                ini_path.write_text(updated, encoding="utf-8")
                decky.logger.info(f"Applied RE Engine rule (Dxgi=false) to {ini_path}")
        except Exception as exc:
            decky.logger.warning(f"Failed to apply RE Engine rules to {ini_path}: {exc}")

    def _apply_game_specific_rules(self, target_dir: Path, ini_path: Path) -> None:
        """Apply automatic per-game OptiScaler.ini rules."""
        if not ini_path.exists():
            return
        try:
            content = ini_path.read_text(encoding="utf-8", errors="ignore")
            updated = content

            # Red Dead Redemption 2: no DLSS-G support; pre-select OptiFG (kept off at boot to avoid black screen, toggle in-game with End)
            is_rdr2 = any(p.name.lower() == "rdr2.exe" for p in target_dir.glob("*.exe"))
            if is_rdr2:
                updated = re.sub(r"(?im)^(FGInput\s*=\s*)nukems\s*$", r"\1upscaler", updated)
                updated = re.sub(r"(?im)^(FGOutput\s*=\s*)nukems\s*$", r"\1fsrfg", updated)
                normalized_dir = str(target_dir).replace("\\", "/")
                if "/pfx/drive_c/" in normalized_dir:
                    pfx_root = Path(normalized_dir.split("/pfx/drive_c/")[0]) / "pfx"
                    rdr2_xml = (
                        pfx_root
                        / "drive_c/users/steamuser/Documents/Rockstar Games/Red Dead Redemption 2/Settings/system.xml"
                    )
                    if rdr2_xml.exists():
                        xml_text = rdr2_xml.read_text(encoding="utf-8", errors="ignore")
                        if "kSettingAPI_Vulkan" in xml_text:
                            updated = re.sub(r"(?im)^(UseFsr2VulkanInputs\s*=\s*).*$", r"\1true", updated)
                        else:
                            updated = re.sub(r"(?im)^(UseFsr2VulkanInputs\s*=\s*).*$", r"\1auto", updated)
                decky.logger.info(f"Applied Red Dead Redemption 2 FG/API rules to {ini_path}")

            if updated != content:
                ini_path.write_text(updated, encoding="utf-8")
        except Exception as exc:
            decky.logger.warning(f"Failed to apply game-specific rules to {ini_path}: {exc}")

        self._apply_re_engine_rules(target_dir)

    async def manual_patch_directory(
        self,
        directory: str,
        dll_name: str = "dxgi.dll",
        fsr4_variant: str = DEFAULT_FSR4_VARIANT,
    ) -> dict:
        if dll_name not in VALID_DLL_NAMES:
            return {"status": "error", "message": f"Invalid proxy DLL name: {dll_name}"}
        try:
            target_dir = self._resolve_target_directory(directory)
        except (FileNotFoundError, NotADirectoryError, PermissionError) as exc:
            decky.logger.error(f"Manual patch validation failed: {exc}")
            return {"status": "error", "message": str(exc)}

        allow_managed_support_cleanup = (target_dir / MARKER_FILENAME).exists()
        return self._manual_patch_directory_impl(
            target_dir,
            dll_name,
            fsr4_variant,
            allow_managed_support_cleanup=allow_managed_support_cleanup,
        )

    async def manual_unpatch_directory(self, directory: str) -> dict:
        try:
            target_dir = self._resolve_target_directory(directory)
        except (FileNotFoundError, NotADirectoryError, PermissionError) as exc:
            decky.logger.error(f"Manual unpatch validation failed: {exc}")
            return {"status": "error", "message": str(exc)}

        return self._manual_unpatch_directory_impl(target_dir)

    # ── AppID-based patch / unpatch / status ───────────────────────────────────────

    async def get_game_status(self, appid: str) -> dict:
        try:
            game_info = self._game_record(str(appid))
            if not game_info:
                return {
                    "status": "success",
                    "appid": str(appid),
                    "install_found": False,
                    "patched": False,
                    "dll_name": None,
                    "target_dir": None,
                    "fsr4_variant": None,
                    "fsr4_variant_label": None,
                    "message": "Game not found in Steam library.",
                }
            install_root = Path(game_info["install_path"])
            if not install_root.exists():
                return {
                    "status": "success",
                    "appid": str(appid),
                    "name": game_info["name"],
                    "install_found": False,
                    "patched": False,
                    "dll_name": None,
                    "target_dir": None,
                    "fsr4_variant": None,
                    "fsr4_variant_label": None,
                    "message": "Game install directory not found.",
                }
            marker = self._find_marker(install_root)
            if not marker:
                proxy_names = (
                    "dxgi.dll",
                    "winmm.dll",
                    "dbghelp.dll",
                    "version.dll",
                    "wininet.dll",
                    "winhttp.dll",
                    "OptiScaler.asi",
                )
                found_dll = next((name for name in proxy_names if (install_root / name).exists()), None)
                if found_dll and (install_root / "OptiScaler.ini").exists():
                    return {
                        "status": "success",
                        "appid": str(appid),
                        "name": game_info["name"],
                        "install_found": True,
                        "patched": True,
                        "dll_name": found_dll,
                        "target_dir": str(install_root),
                        "fsr4_variant": None,
                        "fsr4_variant_label": None,
                        "message": f"Patched ({found_dll}).",
                    }
                return {
                    "status": "success",
                    "appid": str(appid),
                    "name": game_info["name"],
                    "install_found": True,
                    "patched": False,
                    "dll_name": None,
                    "target_dir": None,
                    "fsr4_variant": None,
                    "fsr4_variant_label": None,
                    "message": "Not patched.",
                }
            metadata = self._read_marker(marker)
            dll_name = metadata.get("dll_name", "dxgi.dll")
            target_dir = Path(metadata.get("target_dir", str(marker.parent)))
            dll_present = (target_dir / dll_name).exists()
            upscaler_path = target_dir / FSR4_UPSCALER_FILENAME
            upscaler_sha256 = self._file_sha256(upscaler_path) if upscaler_path.exists() else None
            detected_variant = self._detect_fsr4_variant(target_dir, upscaler_sha256)
            stored_variant = str(metadata.get("fsr4_variant") or "").strip() or None
            effective_variant = detected_variant or (stored_variant if stored_variant in FSR4_VARIANTS else None)
            effective_label = FSR4_VARIANTS[effective_variant]["label"] if effective_variant else None
            return {
                "status": "success",
                "appid": str(appid),
                "name": game_info["name"],
                "install_found": True,
                "patched": dll_present,
                "dll_name": dll_name,
                "target_dir": str(target_dir),
                "patched_at": metadata.get("patched_at"),
                "optiscaler_version": metadata.get("optiscaler_version"),
                "fsr4_variant": effective_variant,
                "fsr4_variant_label": effective_label,
                "fsr4_upscaler_sha256": upscaler_sha256,
                "message": (
                    f"Patched using {dll_name}" + (f" with {effective_label}." if effective_label else ".")
                    if dll_present
                    else f"Marker found but {dll_name} is missing. Reinstall recommended."
                ),
            }
        except Exception as exc:
            decky.logger.error(f"[Framegen] get_game_status failed for {appid}: {exc}")
            return {"status": "error", "message": str(exc)}

    async def patch_game(
        self,
        appid: str,
        dll_name: str = "dxgi.dll",
        current_launch_options: str = "",
        fsr4_variant: str = DEFAULT_FSR4_VARIANT,
    ) -> dict:
        try:
            if dll_name not in VALID_DLL_NAMES:
                return {"status": "error", "message": f"Invalid proxy DLL name: {dll_name}"}
            game_info = self._game_record(str(appid))
            if not game_info:
                return {"status": "error", "message": "Game not found in Steam library."}
            install_root = Path(game_info["install_path"])
            if not install_root.exists():
                return {"status": "error", "message": "Game install directory does not exist."}
            if self._is_game_running(game_info):
                return {"status": "error", "message": "Close the game before patching."}
            fgmod_path = self._home_path() / "fgmod"
            if not fgmod_path.exists():
                return {"status": "error", "message": "OptiScaler bundle not installed. Run Install first."}

            # Preserve true original launch options across re-patches
            source = game_info.get("source")
            original_launch_options = current_launch_options or game_info.get("launch_options") or ""
            existing_marker = self._find_marker(install_root)
            existing_marker_metadata = self._read_marker(existing_marker) if existing_marker else {}
            existing_marker_target_dir = Path(
                existing_marker_metadata.get("target_dir", str(existing_marker.parent))
            ) if existing_marker else None
            if existing_marker:
                stored_opts = str(existing_marker_metadata.get("original_launch_options") or "")
                if stored_opts and not self._is_managed_launch_options(stored_opts):
                    original_launch_options = stored_opts
            if source in ("nonsteamlaunchers", "unifideck"):
                original_launch_options = re.sub(
                    r"~/fgmod/fgmod(?:-uninstaller\.sh)?\s+%COMMAND%\s*", "", original_launch_options, flags=re.IGNORECASE
                )
                original_launch_options = re.sub(r'\s*WINEDLLOVERRIDES="[^"]*"\s*', " ", original_launch_options)
                original_launch_options = re.sub(r"\s*WINEDLLOVERRIDES=\S+\s*", " ", original_launch_options)
                original_launch_options = original_launch_options.strip()
            elif self._is_managed_launch_options(original_launch_options):
                original_launch_options = ""

            # Auto-detect the right directory to patch
            target_dir, target_exe = self._guess_patch_target(game_info)
            decky.logger.info(f"[Framegen] patch_game: appid={appid} dll={dll_name} target={target_dir} exe={target_exe}")

            allow_managed_support_cleanup = bool(
                existing_marker and existing_marker_target_dir == target_dir
            ) or (target_dir / MARKER_FILENAME).exists()
            result = self._manual_patch_directory_impl(
                target_dir,
                dll_name,
                fsr4_variant,
                allow_managed_support_cleanup=allow_managed_support_cleanup,
            )
            if result["status"] != "success":
                return result
            dll_name = str(result.get("dll_name") or dll_name)

            backed_up = [dll for dll in dict.fromkeys(RESTORABLE_BACKUP_FILES) if (target_dir / f"{dll}.b").exists()]
            marker_path = target_dir / MARKER_FILENAME
            self._write_marker(
                marker_path,
                appid=str(appid),
                game_name=game_info["name"],
                dll_name=dll_name,
                target_dir=target_dir,
                original_launch_options=original_launch_options,
                backed_up_files=backed_up,
                optiscaler_version=result.get("optiscaler_version"),
                fsr4_variant=result.get("fsr4_variant"),
                fsr4_upscaler_sha256=result.get("fsr4_upscaler_sha256"),
            )

            if existing_marker and existing_marker != marker_path:
                try:
                    existing_marker.unlink()
                except Exception:
                    pass

            if source == "nonsteamlaunchers":
                override_flag = "" if dll_name == "OptiScaler.asi" else f'WINEDLLOVERRIDES="{dll_name.replace(".dll", "")}=n,b"'
                managed_launch_options = f"{override_flag} {original_launch_options}".strip() if override_flag else original_launch_options
            elif source == "unifideck":
                override_flag = "" if dll_name == "OptiScaler.asi" else f'WINEDLLOVERRIDES="{dll_name.replace(".dll", "")}=n,b"'
                managed_launch_options = f"{original_launch_options} {override_flag}".strip() if override_flag else original_launch_options
            else:
                managed_launch_options = self._build_managed_launch_options(dll_name)
            decky.logger.info(f"[Framegen] patch_game success: appid={appid} launch_options={managed_launch_options}")
            return {
                "status": "success",
                "appid": str(appid),
                "name": game_info["name"],
                "dll_name": dll_name,
                "target_dir": str(target_dir),
                "launch_options": managed_launch_options,
                "original_launch_options": original_launch_options,
                "optiscaler_version": result.get("optiscaler_version"),
                "fsr4_variant": result.get("fsr4_variant"),
                "fsr4_variant_label": result.get("fsr4_variant_label"),
                "fsr4_upscaler_sha256": result.get("fsr4_upscaler_sha256"),
                "message": (
                    f"Patched {game_info['name']} using {dll_name} "
                    f"with {result.get('fsr4_variant_label', FSR4_VARIANTS[self._normalize_fsr4_variant(fsr4_variant)]['label'])}."
                ),
            }
        except Exception as exc:
            decky.logger.error(f"[Framegen] patch_game failed for {appid}: {exc}")
            return {"status": "error", "message": str(exc)}

    async def unpatch_game(self, appid: str) -> dict:
        try:
            game_info = self._game_record(str(appid))
            if not game_info:
                return {"status": "error", "message": "Game not found in Steam library."}
            install_root = Path(game_info["install_path"])
            if not install_root.exists():
                return {
                    "status": "success",
                    "appid": str(appid),
                    "name": game_info["name"],
                    "launch_options": "",
                    "message": "Game install directory does not exist.",
                }
            if self._is_game_running(game_info):
                return {"status": "error", "message": "Close the game before unpatching."}

            source = game_info.get("source")
            fallback_launch_options = str(game_info.get("launch_options") or "")
            if source in ("nonsteamlaunchers", "unifideck"):
                fallback_launch_options = re.sub(
                    r"~/fgmod/fgmod(?:-uninstaller\.sh)?\s+%COMMAND%\s*", "", fallback_launch_options, flags=re.IGNORECASE
                )
                fallback_launch_options = re.sub(r'\s*WINEDLLOVERRIDES="[^"]*"\s*', " ", fallback_launch_options)
                fallback_launch_options = re.sub(r"\s*WINEDLLOVERRIDES=\S+\s*", " ", fallback_launch_options)
                fallback_launch_options = fallback_launch_options.strip()
                if not fallback_launch_options and source == "nonsteamlaunchers":
                    pfx_match = re.search(r"(.*/compatdata/[^/]+)", str(install_root).replace("\\", "/"))
                    if pfx_match:
                        fallback_launch_options = f'STEAM_COMPAT_DATA_PATH="{pfx_match.group(1)}/" %command%'
            else:
                fallback_launch_options = ""

            marker = self._find_marker(install_root)
            if not marker:
                self._manual_unpatch_directory_impl(install_root)
                return {
                    "status": "success",
                    "appid": str(appid),
                    "name": game_info["name"],
                    "launch_options": fallback_launch_options,
                    "message": f"Unpatched {game_info['name']}.",
                }
            metadata = self._read_marker(marker)
            target_dir = Path(metadata.get("target_dir", str(marker.parent)))
            original_launch_options = str(metadata.get("original_launch_options") or "") or fallback_launch_options
            self._manual_unpatch_directory_impl(target_dir)
            try:
                marker.unlink()
            except FileNotFoundError:
                pass
            decky.logger.info(f"[Framegen] unpatch_game success: appid={appid} target={target_dir}")
            return {
                "status": "success",
                "appid": str(appid),
                "name": game_info["name"],
                "launch_options": original_launch_options,
                "message": f"Unpatched {game_info['name']}.",
            }
        except Exception as exc:
            decky.logger.error(f"[Framegen] unpatch_game failed for {appid}: {exc}")
            return {"status": "error", "message": str(exc)}
