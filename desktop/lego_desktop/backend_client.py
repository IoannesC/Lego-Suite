# -*- coding: utf-8 -*-
"""Thread-safe RPC client with local Decky plugin shim fallback."""

import asyncio
import json
import os
import socket
import sys
import threading
import types
from pathlib import Path

from .constants import (
    PROJECT_ROOT,
    RPC_HOST,
    RPC_PORT,
    SETTINGS_DIR,
    find_rpc_token_candidates,
    get_real_user_home,
)


class _DummyLogger:
    def info(self, *a, **kw):
        pass

    def error(self, *a, **kw):
        pass

    def warning(self, *a, **kw):
        pass

    def debug(self, *a, **kw):
        pass


class _DeckyPluginShim:
    DECKY_PLUGIN_DIR = str(PROJECT_ROOT)
    DECKY_PLUGIN_SETTINGS_DIR = str(SETTINGS_DIR)
    DECKY_USER_HOME = str(get_real_user_home())
    logger = _DummyLogger()


class _SettingsManagerShim:
    def __init__(self, name="settings", settings_directory=None):
        self.dir = Path(settings_directory or SETTINGS_DIR)
        self.path = self.dir / f"{name}.json"
        self.settings = {}
        self.read()

    def read(self):
        try:
            if self.path.exists():
                with open(self.path, "r", encoding="utf-8") as f:
                    self.settings = json.load(f)
        except Exception:
            if not isinstance(self.settings, dict):
                self.settings = {}

    def commit(self):
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, indent=2)
        except Exception:
            pass

    def getSetting(self, key, default=None):
        self.read()
        return self.settings.get(key, default)

    def setSetting(self, key, value):
        self.read()
        self.settings[key] = value
        self.commit()
        return value


class BackendClient:
    def __init__(self):
        self.rpc_available = False
        self._local_plugin = None
        self._loop = asyncio.new_event_loop()
        self._lock = threading.RLock()
        self._token_candidates = find_rpc_token_candidates(SETTINGS_DIR)

    def _read_rpc_token(self) -> str:
        for candidate in self._token_candidates:
            try:
                if candidate.exists():
                    tok = candidate.read_text(encoding="utf-8").strip()
                    if tok:
                        return tok
            except Exception:
                continue
        return ""

    def probe_rpc(self, timeout: float = 0.5) -> bool:
        """Quickly check whether the privileged Decky RPC server is reachable and accepts our token."""
        token = self._read_rpc_token()
        if not token:
            return False
        try:
            with socket.create_connection((RPC_HOST, RPC_PORT), timeout=timeout) as sock:
                payload = json.dumps({"token": token, "method": "get_settings", "args": [], "kwargs": {}}) + "\n"
                sock.sendall(payload.encode("utf-8"))
                buf = b""
                while not buf.endswith(b"\n"):
                    chunk = sock.recv(65536)
                    if not chunk:
                        break
                    buf += chunk
                if buf:
                    resp = json.loads(buf.decode("utf-8"))
                    if resp.get("ok"):
                        self.rpc_available = True
                        return True
        except Exception:
            pass
        return False

    def _init_local_fallback(self):
        if self._local_plugin is not None:
            return
        os.environ.setdefault("DECKY_PLUGIN_DIR", str(PROJECT_ROOT))
        os.environ.setdefault("DECKY_PLUGIN_SETTINGS_DIR", str(SETTINGS_DIR))
        os.environ.setdefault("DECKY_USER_HOME", str(get_real_user_home()))
        if "decky_plugin" not in sys.modules:
            sys.modules["decky_plugin"] = _DeckyPluginShim()
        if "settings" not in sys.modules:
            mod = types.ModuleType("settings")
            mod.SettingsManager = _SettingsManagerShim
            sys.modules["settings"] = mod
        py_mod_dir = str(PROJECT_ROOT / "py_modules")
        if py_mod_dir not in sys.path:
            sys.path.insert(0, py_mod_dir)
        if str(PROJECT_ROOT) not in sys.path:
            sys.path.insert(0, str(PROJECT_ROOT))
        try:
            import main as plugin_main
            self._local_plugin = plugin_main.Plugin()
        except Exception as e:
            print(f"[LeGO Suite Desktop] Local fallback init warning: {e}")

    def call(self, method: str, *args, **kwargs):
        try:
            token = self._read_rpc_token()
            if token:
                with socket.create_connection((RPC_HOST, RPC_PORT), timeout=1.2) as sock:
                    payload = (
                        json.dumps(
                            {
                                "token": token,
                                "method": method,
                                "args": list(args),
                                "kwargs": kwargs,
                            }
                        )
                        + "\n"
                    )
                    sock.sendall(payload.encode("utf-8"))
                    buf = b""
                    while not buf.endswith(b"\n"):
                        chunk = sock.recv(65536)
                        if not chunk:
                            break
                        buf += chunk
                    if buf:
                        resp = json.loads(buf.decode("utf-8"))
                        if resp.get("ok"):
                            self.rpc_available = True
                            return resp.get("result")
                        if resp.get("error") == "Unauthorized":
                            self.rpc_available = False
            else:
                self.rpc_available = False
        except Exception:
            self.rpc_available = False

        with self._lock:
            self._init_local_fallback()
            if self._local_plugin and hasattr(self._local_plugin, method):
                try:
                    fn = getattr(self._local_plugin, method)
                    return self._loop.run_until_complete(fn(*args, **kwargs))
                except Exception as e:
                    print(f"[LeGO Suite Desktop] Direct call {method} error: {e}")
        return None
