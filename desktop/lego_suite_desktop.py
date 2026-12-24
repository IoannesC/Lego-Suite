#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LeGO Suite Desktop (v0.453)
Aplicación de Modo Escritorio con icono en la bandeja del sistema (System Tray)
sincronizada en tiempo real con el plugin LeGO Suite de Decky Loader.
"""

import os
import sys

import colorsys
import glob
import json
import math
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from PyQt6.QtCore import (
    QEvent,
    QEasingCurve,
    QFileSystemWatcher,
    QPoint,
    QPointF,
    QProcess,
    QPropertyAnimation,
    QRect,
    QRectF,
    Qt,
    QThread,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QConicalGradient,
    QIcon,
    QPainter,
    QPainterPath,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from lego_desktop import (
    APP_VERSION,
    ASSETS_DIR,
    AnimatedFanWidget,
    FanCurveChart,
    BackendClient,
    CHARGE_LIMIT_STEPS,
    ControllerShortcutThread,
    DEFAULT_ACCENT_COLOR,
    DEFAULT_BG_COLOR,
    DEFAULT_CONTENT_COLOR,
    DEFAULT_CONTENT_COLOR_2,
    DEFAULT_FAN_VALUES,
    DockArrowButton,
    DockHandle,
    DualStickRgbWidget,
    FAN_TEMPS,
    HWDB_SENSOR_CONTENT,
    HWDB_SENSOR_FILE,
    LOGO_ICON_PATH,
    LOGO_UI_PATH,
    PROJECT_ROOT,
    REMAP_OPTIONS,
    RGB_MODES,
    RPC_HOST,
    RPC_PORT,
    SETTINGS_DIR,
    SETTINGS_FILE,
    SINGLE_INSTANCE_PORT,
    STICK_PATH,
    TDP_FILE,
    TEXTS,
    THEME_PRESETS,
    TelemetryMonitorThread,
    ThemeSettingsDialog,
    build_dynamic_stylesheet,
    find_settings_dir,
    get_real_user_home,
    get_real_user_info,
    is_wayland_platform,
    kwin_configure_window,
    lighten_hex as _lighten_hex,
    set_window_skip_taskbar,
    tr,
)




class LeGOSuiteMainWindow(QMainWindow):
    inputplumber_info_ready = pyqtSignal(dict)
    boot_session_result = pyqtSignal(bool, bool)
    def __init__(self, backend: BackendClient):
        super().__init__()
        self.backend = backend
        self.settings_cache = {}
        self.power_info = {}
        self._updating_ui = False
        self._last_mtime = 0.0
        self._first_close_notified = False
        self.ui_bg_color = DEFAULT_BG_COLOR
        self.ui_content_color = DEFAULT_CONTENT_COLOR
        self.ui_content_color_2 = DEFAULT_CONTENT_COLOR_2
        self.ui_accent_color = DEFAULT_ACCENT_COLOR
        self.ui_language = "es"
        self._auto_rotate_active = False

        self.setWindowTitle(f"LeGO Suite v{APP_VERSION}")
        self.resize(430, 660)
        self.setMinimumSize(0, 0)
        self.setMaximumSize(16777215, 16777215)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.dock_mode_enabled = True
        self.dock_position = "right"
        self.is_collapsed = False
        self._drag_pos = None
        self._anim = None
        self._anim_dock = None
        self._initial_pos_set = False
        if LOGO_ICON_PATH.exists():
            self.setWindowIcon(QIcon(str(LOGO_ICON_PATH)))

        self.setStyleSheet(build_dynamic_stylesheet(self.ui_bg_color, self.ui_content_color, self.ui_accent_color, self.ui_content_color_2))
        self._build_ui()
        self._build_tray()
        self._position_top_right()

        self.refresh_from_backend(force=True)

        self._setup_file_watcher()

        self._telemetry_thread = TelemetryMonitorThread(self.backend, self)
        self._telemetry_thread.telemetry_ready.connect(self._apply_telemetry_payload)
        self._telemetry_thread.ui_visible = self.isVisible() and not self.is_collapsed
        self._telemetry_thread.thermal_safety_enabled = (
            hasattr(self, "chk_thermal_safety") and self.chk_thermal_safety.isChecked()
        )
        self._telemetry_thread.charge_limit_enabled = (
            hasattr(self, "chk_charge_limit") and self.chk_charge_limit.isChecked()
        )
        self._telemetry_thread.start()

        self._controller_thread = ControllerShortcutThread(self)
        self._controller_thread.shortcut_triggered.connect(self.toggle_slide_panel)
        self.inputplumber_info_ready.connect(self._apply_inputplumber_status)
        self.boot_session_result.connect(self._on_boot_session_applied)
        self._controller_thread.start()



    def _is_hwdb_sensor_installed(self) -> bool:
        if not HWDB_SENSOR_FILE.exists():
            return False
        try:
            content = HWDB_SENSOR_FILE.read_text(encoding="utf-8")
            return "ACCEL_MOUNT_MATRIX=1, 0, 0; 0, 1, 0; 0, 0, 1" in content
        except Exception:
            return False

    def _inject_hwdb_sensor(self):
        """Install hwdb sensor file as root via pkexec (native KDE polkit dialog)."""
        script_content = (
            "#!/usr/bin/env bash\n"
            "set -e\n"
            "mkdir -p /etc/udev/hwdb.d\n"
            "printf 'sensor:modalias:platform:HID-SENSOR-200073*\\n ACCEL_MOUNT_MATRIX=1, 0, 0; 0, 1, 0; 0, 0, 1\\n' > /etc/udev/hwdb.d/61-sensor-local.hwdb\n"
            "systemd-hwdb update\n"
            "udevadm trigger\n"
            "systemctl restart iio-sensor-proxy || true\n"
        )
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                prefix="lego_install_sensor_",
                suffix=".sh",
                delete=False,
            ) as tmp:
                tmp.write(script_content)
                script_path = Path(tmp.name)
            script_path.chmod(0o700)
            self._sensor_temp_script = script_path
        except Exception as e:
            QMessageBox.warning(self, "LeGO Suite", f"Error: {e}")
            return

        self._sensor_done_handled = False
        self.btn_inject_hwdb.setEnabled(False)
        self.btn_inject_hwdb.setText("...")
        self._sensor_proc = QProcess(self)
        self._sensor_proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._sensor_proc.finished.connect(self._on_sensor_install_finished)
        self._sensor_proc.errorOccurred.connect(lambda _err: self._on_sensor_install_finished(-1, None))
        self._sensor_proc.start("pkexec", ["/usr/bin/bash", str(script_path)])

    def _on_sensor_install_finished(self, exit_code, _status=None):
        if getattr(self, "_sensor_done_handled", False):
            return
        self._sensor_done_handled = True
        tmp_script = getattr(self, "_sensor_temp_script", None)
        if tmp_script:
            try:
                Path(tmp_script).unlink(missing_ok=True)
            except Exception:
                pass
            self._sensor_temp_script = None
        out = ""
        try:
            out = bytes(self._sensor_proc.readAll()).decode("utf-8", "ignore").strip()
        except Exception:
            pass
        self.btn_inject_hwdb.setEnabled(True)
        self._check_hwdb_status()
        es = self.ui_language == "es"
        if exit_code == 0:
            QMessageBox.information(
                self, "LeGO Suite",
                "Sensor instalado y calibrado correctamente." if es else "Sensor installed and calibrated successfully.")
        elif exit_code in (126, 127):
            QMessageBox.warning(
                self, "LeGO Suite",
                "Autorización cancelada o denegada." if es else "Authorization cancelled or denied.")
        else:
            QMessageBox.critical(
                self, "LeGO Suite",
                (("Error al instalar el sensor (código %s).\n\n" if es else "Sensor install failed (code %s).\n\n") % exit_code) + out[-800:])

    def _check_hwdb_status(self):
        installed = self._is_hwdb_sensor_installed()
        if hasattr(self, "lbl_auto_rotate_hint"):
            self.lbl_auto_rotate_hint.setVisible(installed)
        if installed:
            self.lbl_hwdb_status.setText(tr("sensor_ok", self.ui_language))
            self.lbl_hwdb_status.setStyleSheet("color: #10b981; font-weight: 700; font-size: 11px;")
            self.btn_inject_hwdb.setText(tr("btn_inject_hwdb", self.ui_language))
        else:
            self.lbl_hwdb_status.setText(tr("sensor_missing", self.ui_language))
            self.lbl_hwdb_status.setStyleSheet("color: #ef4444; font-weight: 700; font-size: 11px;")
            self.btn_inject_hwdb.setText(tr("btn_inject_hwdb_clean", self.ui_language))

    def _get_real_username(self) -> str:
        _, uid, _ = get_real_user_info()
        try:
            import pwd
            return pwd.getpwuid(uid).pw_name
        except Exception:
            return os.environ.get("SUDO_USER") or os.environ.get("USER") or "deck"

    def _run_as_real_user(self, args: list[str], capture: bool = False):
        _, uid, _ = get_real_user_info()
        env = os.environ.copy()
        env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{uid}")
        if os.geteuid() == 0 and uid != 0:
            uname = self._get_real_username()
            cmd = ["runuser", "-u", uname, "--", "env", f"XDG_RUNTIME_DIR=/run/user/{uid}", *args]
            return subprocess.run(
                cmd,
                capture_output=capture,
                text=capture,
                stdout=None if capture else subprocess.DEVNULL,
                stderr=None if capture else subprocess.DEVNULL,
                check=False,
            )
        return subprocess.run(
            args,
            env=env,
            capture_output=capture,
            text=capture,
            stdout=None if capture else subprocess.DEVNULL,
            stderr=None if capture else subprocess.DEVNULL,
            check=False,
        )

    def _run_as_root_script(self, script_body: str) -> bool:
        try:
            if os.geteuid() == 0:
                res = subprocess.run(["bash", "-c", script_body], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
                return res.returncode == 0
            res = subprocess.run(["pkexec", "bash", "-c", script_body], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            return res.returncode == 0
        except Exception as e:
            print(f"[LeGO Suite Desktop] _run_as_root_script error: {e}")
            return False

    def _get_active_display_manager(self) -> str:
        try:
            res = subprocess.run(
                ["systemctl", "show", "-p", "Id", "--value", "display-manager"],
                capture_output=True,
                text=True,
                check=False,
            )
            dm = (res.stdout or "").strip().removesuffix(".service")
            if dm:
                return dm
        except Exception:
            pass
        for cand, p in (
            ("plasmalogin", Path("/etc/plasmalogin.conf.d")),
            ("sddm", Path("/etc/sddm.conf.d")),
            ("gdm", Path("/etc/gdm")),
            ("gdm3", Path("/etc/gdm3")),
            ("lightdm", Path("/etc/lightdm")),
        ):
            if p.exists():
                return cand
        return ""

    def _is_gaming_session_name(self, sess_name: str) -> bool:
        s = sess_name.strip().lower().removesuffix(".desktop")
        if not s:
            return False
        gaming_tokens = ("gamescope", "steamos", "opengamepadui", "ogui", "steam-plus", "gameflow")
        return any(tok in s for tok in gaming_tokens) or s == "steam"

    def _detect_desktop_session_name(self) -> str:
        candidates = (
            "plasma.desktop",
            "plasmawayland.desktop",
            "gnome.desktop",
            "gnome-wayland.desktop",
            "plasmax11.desktop",
            "gnome-xorg.desktop",
            "xfce.desktop",
            "cinnamon.desktop",
            "cosmic.desktop",
        )
        session_dirs = (Path("/usr/share/wayland-sessions"), Path("/usr/share/xsessions"))
        for cand in candidates:
            for d in session_dirs:
                if (d / cand).exists():
                    return cand
        for d in session_dirs:
            if not d.exists():
                continue
            for f in sorted(d.glob("*.desktop")):
                low = f.name.lower()
                if not self._is_gaming_session_name(low) and "kodi" not in low:
                    return f.name
        return "plasma.desktop"

    def _detect_gamescope_session_name(self) -> str:
        saved = str(self.settings_cache.get("gamescopeSessionName") or "").strip()
        session_dirs = (Path("/usr/share/wayland-sessions"), Path("/usr/share/xsessions"))
        if saved:
            saved_file = saved if saved.endswith(".desktop") else f"{saved}.desktop"
            if any((d / saved_file).exists() for d in session_dirs):
                return saved_file

        # Inspect existing display manager base configs to discover the distro's native gamescope session name
        for conf_dir in (Path("/etc/plasmalogin.conf.d"), Path("/etc/sddm.conf.d")):
            if conf_dir.exists():
                for cf in sorted(conf_dir.glob("*.conf")):
                    if cf.name in ("zzz-lego-suite-autologin.conf", "zz-lego-suite-autologin.conf"):
                        continue
                    try:
                        for line in cf.read_text(encoding="utf-8", errors="ignore").splitlines():
                            ls = line.strip()
                            if ls.startswith("Session="):
                                val = ls.split("=", 1)[1].strip()
                                if self._is_gaming_session_name(val):
                                    return val if (val.endswith(".desktop") or not any((d / f"{val}.desktop").exists() for d in session_dirs)) else val
                    except Exception:
                        pass

        candidates = (
            "gamescope-session.desktop",
            "gamescope-wayland.desktop",
            "gamescope-session-steam.desktop",
            "gamescope-session-plus.desktop",
            "gamescope-session-ogui-steam.desktop",
            "opengamepadui.desktop",
        )
        for cand in candidates:
            for d in session_dirs:
                if (d / cand).exists():
                    return cand
        for d in session_dirs:
            if not d.exists():
                continue
            for f in sorted(d.glob("*gamescope*.desktop")):
                return f.name
        return "gamescope-session.desktop"

    def _read_effective_sddm_or_plasmalogin_autologin(
        self, dm_name: str, exclude_names: tuple[str, ...] = ()
    ) -> tuple[str, str]:
        """Return (effective_session, effective_user) in lexicographical config order."""
        if dm_name == "plasmalogin":
            base_files = [Path("/etc/plasmalogin.conf")]
            conf_dir = Path("/etc/plasmalogin.conf.d")
        else:
            base_files = [Path("/etc/sddm.conf")]
            conf_dir = Path("/etc/sddm.conf.d")

        files = [f for f in base_files if f.exists()]
        if conf_dir.exists():
            files.extend(sorted(f for f in conf_dir.glob("*.conf") if f.name not in exclude_names))

        eff_session = ""
        eff_user = ""
        for f in files:
            try:
                in_autologin = False
                for raw in f.read_text(encoding="utf-8", errors="ignore").splitlines():
                    line = raw.strip()
                    if not line or line.startswith("#") or line.startswith(";"):
                        continue
                    if line.startswith("[") and line.endswith("]"):
                        in_autologin = (line[1:-1].strip().lower() == "autologin")
                        continue
                    if in_autologin and "=" in line:
                        k, v = line.split("=", 1)
                        k_low = k.strip().lower()
                        val = v.strip()
                        if k_low == "session" and val:
                            eff_session = val
                        elif k_low == "user" and val:
                            eff_user = val
            except Exception:
                pass
        return eff_session, eff_user

    def _find_gamescope_autologin_user_units(self) -> list[str]:
        units = []
        for sys_dir in (Path("/usr/lib/systemd/user"), Path("/etc/systemd/user")):
            if not sys_dir.exists():
                continue
            for p in sys_dir.glob("*gamescope*autologin*.service"):
                if p.name not in units:
                    units.append(p.name)
        return units

    def _steamosctl_supports_login_mode(self) -> tuple[bool, str]:
        if not Path("/usr/bin/steamosctl").exists():
            return False, ""
        try:
            res = subprocess.run(
                ["/usr/bin/steamosctl", "get-default-login-mode"],
                capture_output=True,
                text=True,
                timeout=1.5,
                check=False,
            )
            out = (res.stdout or "").strip().lower()
            if res.returncode == 0 and out in ("desktop", "game", "gamescope"):
                return True, out
        except Exception:
            pass
        return False, ""

    def _is_system_boot_to_desktop(self) -> bool:
        """Detect across SteamOS, CachyOS, Bazzite, ChimeraOS, Nobara & generic distros if boot target is Desktop."""
        # 1. ChimeraOS (`chimera-session`)
        if Path("/usr/bin/chimera-session").exists():
            try:
                res = self._run_as_real_user(["/usr/bin/chimera-session"], capture=True)
                for line in (res.stdout or "").splitlines():
                    ls = line.strip()
                    if ls.startswith("*"):
                        active = ls.lstrip("*").strip().lower()
                        return "desktop" in active
            except Exception:
                pass
            real_home = get_real_user_home()
            cs_cfg = real_home / ".config" / "chimera-session"
            if cs_cfg.exists():
                try:
                    return "desktop" in cs_cfg.read_text(encoding="utf-8").strip().lower()
                except Exception:
                    pass

        # 2. SteamOS / Bazzite `steamos-manager` SessionManagement1 (`steamosctl`)
        supported, mode = self._steamosctl_supports_login_mode()
        if supported:
            return mode == "desktop"

        # 3. Display Manager inspection (PlasmaLogin, SDDM, GDM, LightDM)
        dm = self._get_active_display_manager()
        if dm in ("plasmalogin", "sddm"):
            eff_sess, _ = self._read_effective_sddm_or_plasmalogin_autologin(dm)
            if eff_sess:
                if self._is_gaming_session_name(eff_sess):
                    return False
                return True

        elif dm in ("gdm", "gdm3"):
            uname = self._get_real_username()
            acct_file = Path("/var/lib/AccountsService/users") / uname
            if acct_file.exists():
                try:
                    sess_val = ""
                    for line in acct_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                        ls = line.strip()
                        if ls.startswith("Session=") or ls.startswith("XSession="):
                            v = ls.split("=", 1)[1].strip()
                            if v:
                                sess_val = v
                    if sess_val:
                        return not self._is_gaming_session_name(sess_val)
                except Exception:
                    pass

        elif dm == "lightdm":
            lightdm_files = [Path("/etc/lightdm/lightdm.conf")]
            ldm_dir = Path("/etc/lightdm/lightdm.conf.d")
            if ldm_dir.exists():
                lightdm_files.extend(sorted(ldm_dir.glob("*.conf")))
            eff_ldm_sess = ""
            for lf in lightdm_files:
                if not lf.exists():
                    continue
                try:
                    for line in lf.read_text(encoding="utf-8", errors="ignore").splitlines():
                        ls = line.strip()
                        if ls.startswith("autologin-session="):
                            val = ls.split("=", 1)[1].strip()
                            if val:
                                eff_ldm_sess = val
                except Exception:
                    pass
            if eff_ldm_sess:
                return not self._is_gaming_session_name(eff_ldm_sess)

        # 4. Masked user autologin unit fallback
        real_home = get_real_user_home()
        for unit_name in self._find_gamescope_autologin_user_units():
            mask_link = real_home / ".config" / "systemd" / "user" / unit_name
            if mask_link.is_symlink() and os.readlink(mask_link) == "/dev/null":
                return True
        return False

    def _update_boot_status_badge(self, is_desktop: bool):
        if not hasattr(self, "lbl_boot_status"):
            return
        if is_desktop:
            self.lbl_boot_status.setText("🖥️  " + tr("boot_status_desktop", self.ui_language))
            self.lbl_boot_status.setStyleSheet(
                "color: #34d399; font-weight: 700; font-size: 11px; "
                "background: rgba(16, 185, 129, 0.14); padding: 2px 8px; border-radius: 5px;"
            )
        else:
            self.lbl_boot_status.setText("🎮  " + tr("boot_status_gamescope", self.ui_language))
            self.lbl_boot_status.setStyleSheet(
                "color: #60a5fa; font-weight: 700; font-size: 11px; "
                "background: rgba(59, 130, 246, 0.14); padding: 2px 8px; border-radius: 5px;"
            )

    def _save_boot_to_desktop_setting(self, boot_desktop: bool, gamescope_session: str = ""):
        payload = {"bootToDesktop": bool(boot_desktop)}
        if gamescope_session:
            payload["gamescopeSessionName"] = gamescope_session
        self.settings_cache.update(payload)
        self.backend.call("save_settings", payload)
        if not self.backend.rpc_available:
            try:
                current = {}
                if SETTINGS_FILE.exists():
                    current = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
                    if not isinstance(current, dict):
                        current = {}
                current.update(payload)
                SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
                tmp = SETTINGS_FILE.with_name(f".{SETTINGS_FILE.name}.{os.getpid()}.tmp")
                tmp.write_text(json.dumps(current, indent=2), encoding="utf-8")
                os.replace(tmp, SETTINGS_FILE)
            except Exception:
                pass
        self._mark_saved()

    def _apply_system_boot_session(self, boot_desktop: bool) -> bool:
        """
        Apply persistent Desktop boot or default Gamescope boot universally across handheld distros:
        CachyOS, SteamOS 3, Bazzite (KDE & GNOME), ChimeraOS, Nobara Handheld, HoloISO, and SDDM/GDM/LightDM setups.
        """
        try:
            real_home, uid, gid = get_real_user_info()
            uname = self._get_real_username()
            desktop_session = self._detect_desktop_session_name()
            gamescope_session = self._detect_gamescope_session_name()

            # Preserve the detected native gamescope session file before overriding it
            dm_now = self._get_active_display_manager()
            if dm_now in ("plasmalogin", "sddm"):
                cur_eff_sess, _ = self._read_effective_sddm_or_plasmalogin_autologin(dm_now)
                if cur_eff_sess and self._is_gaming_session_name(cur_eff_sess):
                    gamescope_session = cur_eff_sess

            # Step A: Mask / unmask any systemd user gamescope-autologin services (CachyOS & derivatives)
            autologin_units = self._find_gamescope_autologin_user_units()
            if autologin_units:
                user_systemd_dir = real_home / ".config" / "systemd" / "user"
                for unit_name in autologin_units:
                    mask_path = user_systemd_dir / unit_name
                    if boot_desktop:
                        user_systemd_dir.mkdir(parents=True, exist_ok=True)
                        if mask_path.exists() or mask_path.is_symlink():
                            mask_path.unlink()
                        os.symlink("/dev/null", mask_path)
                        if os.geteuid() == 0:
                            try:
                                os.chown(user_systemd_dir, uid, gid)
                                os.lchown(mask_path, uid, gid)
                            except Exception:
                                pass
                    else:
                        if mask_path.is_symlink() and os.readlink(mask_path) == "/dev/null":
                            mask_path.unlink()
                self._run_as_real_user(["systemctl", "--user", "daemon-reload"])

            # Step B: ChimeraOS native `chimera-session`
            if Path("/usr/bin/chimera-session").exists():
                target_cs = "desktop" if boot_desktop else "steam"
                res = self._run_as_real_user(["/usr/bin/chimera-session", target_cs])
                if res.returncode == 0:
                    self._detected_gamescope_session = gamescope_session
                    return True

            # Step C: SteamOS / Bazzite `steamos-manager` (`steamosctl set-default-login-mode`)
            supported, _ = self._steamosctl_supports_login_mode()
            if supported:
                target_mode = "desktop" if boot_desktop else "game"
                cmd = ["/usr/bin/steamosctl", "set-default-login-mode", target_mode]
                res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
                if res.returncode != 0 and os.geteuid() != 0:
                    res = subprocess.run(["pkexec", *cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
                if res.returncode == 0:
                    if boot_desktop:
                        subprocess.run(
                            ["/usr/bin/steamosctl", "set-default-desktop-session", desktop_session],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            check=False,
                        )
                    self._detected_gamescope_session = gamescope_session
                    return True

            # Step D: CachyOS / SteamOS helper `/usr/lib/steamos/steam-set-session` (has passwordless Polkit rule)
            target_session = desktop_session if boot_desktop else gamescope_session
            helper = Path("/usr/lib/steamos/steam-set-session")
            if helper.exists() and dm_now in ("plasmalogin", "sddm"):
                cmd = [str(helper), target_session] if os.geteuid() == 0 else ["pkexec", str(helper), target_session]
                res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
                if res.returncode == 0:
                    self._detected_gamescope_session = gamescope_session
                    return True

            # Step E: Universal Display Manager configuration (SDDM, PlasmaLogin, GDM/AccountsService, LightDM)
            if dm_now in ("plasmalogin", "sddm"):
                conf_dir = Path("/etc/plasmalogin.conf.d") if dm_now == "plasmalogin" else Path("/etc/sddm.conf.d")
                own_names = ("zzz-lego-suite-autologin.conf", "zz-lego-suite-autologin.conf")
                base_sess, eff_user = self._read_effective_sddm_or_plasmalogin_autologin(dm_now, exclude_names=own_names)
                target_conf = conf_dir / "zzz-lego-suite-autologin.conf"
                legacy_conf = conf_dir / "zz-lego-suite-autologin.conf"
                # If returning to Gamescope and the underlying distro base config already sets a gaming session,
                # simply remove our override file instead of touching any distro-managed config.
                remove_only = (not boot_desktop) and bool(base_sess) and self._is_gaming_session_name(base_sess)
                lines_out = ["[Autologin]"]
                if not eff_user:
                    lines_out.extend([f"User={uname}", "Relogin=true"])
                lines_out.append(f"Session={target_session}")
                conf_content = "\n".join(lines_out) + "\n"
                py_code = (
                    "import pathlib\n"
                    f"conf_dir = pathlib.Path({str(conf_dir)!r})\n"
                    f"target = pathlib.Path({str(target_conf)!r})\n"
                    f"legacy = pathlib.Path({str(legacy_conf)!r})\n"
                    "legacy.unlink(missing_ok=True)\n"
                    f"if {bool(remove_only)!r}:\n"
                    "    target.unlink(missing_ok=True)\n"
                    "else:\n"
                    "    conf_dir.mkdir(parents=True, exist_ok=True)\n"
                    f"    target.write_text({conf_content!r}, encoding='utf-8')\n"
                )
                cmd = [sys.executable, "-c", py_code] if os.geteuid() == 0 else ["pkexec", sys.executable, "-c", py_code]
                res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
                if res.returncode == 0:
                    self._detected_gamescope_session = gamescope_session
                    return True

            elif dm_now in ("gdm", "gdm3"):
                sess_no_ext = target_session.removesuffix(".desktop")
                acct_path = Path("/var/lib/AccountsService/users") / uname
                gdm_conf = Path("/etc/gdm/custom.conf") if Path("/etc/gdm").exists() else Path("/etc/gdm3/custom.conf")
                py_code = (
                    "import pathlib\n"
                    f"sess = {sess_no_ext!r}\n"
                    f"uname = {uname!r}\n"
                    f"acct = pathlib.Path({str(acct_path)!r})\n"
                    "acct.parent.mkdir(parents=True, exist_ok=True)\n"
                    "lines = acct.read_text(encoding='utf-8').splitlines() if acct.exists() else ['[User]']\n"
                    "if not any(l.strip().lower() == '[user]' for l in lines): lines.insert(0, '[User]')\n"
                    "out, has_s, has_xs = [], False, False\n"
                    "for l in lines:\n"
                    "    ls = l.strip()\n"
                    "    if ls.startswith('Session='): out.append(f'Session={sess}'); has_s = True\n"
                    "    elif ls.startswith('XSession='): out.append(f'XSession={sess}'); has_xs = True\n"
                    "    else: out.append(l)\n"
                    "if not has_s: out.append(f'Session={sess}')\n"
                    "if not has_xs: out.append(f'XSession={sess}')\n"
                    "acct.write_text('\\n'.join(out) + '\\n', encoding='utf-8')\n"
                    f"gdm = pathlib.Path({str(gdm_conf)!r})\n"
                    "if gdm.parent.exists():\n"
                    "    glines = gdm.read_text(encoding='utf-8').splitlines() if gdm.exists() else ['[daemon]']\n"
                    "    if not any(l.strip().lower() == '[daemon]' for l in glines): glines.insert(0, '[daemon]')\n"
                    "    has_ale = any(l.strip().startswith('AutomaticLoginEnable=') for l in glines)\n"
                    "    has_alu = any(l.strip().startswith('AutomaticLogin=') for l in glines)\n"
                    "    if not (has_ale and has_alu):\n"
                    "        res_g = []\n"
                    "        for l in glines:\n"
                    "            res_g.append(l)\n"
                    "            if l.strip().lower() == '[daemon]':\n"
                    "                if not has_ale: res_g.append('AutomaticLoginEnable=True')\n"
                    "                if not has_alu: res_g.append(f'AutomaticLogin={uname}')\n"
                    "        gdm.write_text('\\n'.join(res_g) + '\\n', encoding='utf-8')\n"
                )
                cmd = [sys.executable, "-c", py_code] if os.geteuid() == 0 else ["pkexec", sys.executable, "-c", py_code]
                res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
                if res.returncode == 0:
                    self._detected_gamescope_session = gamescope_session
                    return True

            elif dm_now == "lightdm":
                sess_no_ext = target_session.removesuffix(".desktop")
                ldm_conf = Path("/etc/lightdm/lightdm.conf.d/99-lego-suite-autologin.conf")
                ldm_content = (
                    f"[Seat:*]\n"
                    f"autologin-user={uname}\n"
                    f"autologin-user-timeout=0\n"
                    f"autologin-session={sess_no_ext}\n"
                )
                py_code = (
                    "import pathlib\n"
                    f"ldm = pathlib.Path({str(ldm_conf)!r})\n"
                    "ldm.parent.mkdir(parents=True, exist_ok=True)\n"
                    f"ldm.write_text({ldm_content!r}, encoding='utf-8')\n"
                )
                cmd = [sys.executable, "-c", py_code] if os.geteuid() == 0 else ["pkexec", sys.executable, "-c", py_code]
                res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
                if res.returncode == 0:
                    self._detected_gamescope_session = gamescope_session
                    return True

        except Exception as e:
            print(f"[LeGO Suite Desktop] _apply_system_boot_session error: {e}")
        return False

    def _on_boot_desktop_toggled(self, checked: bool):
        if self._updating_ui:
            return
        if hasattr(self, "chk_boot_desktop"):
            self.chk_boot_desktop.setEnabled(False)

        def _worker():
            ok = self._apply_system_boot_session(checked)
            self.boot_session_result.emit(ok, checked)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_boot_session_applied(self, ok: bool, requested_desktop: bool):
        if hasattr(self, "chk_boot_desktop"):
            self.chk_boot_desktop.setEnabled(True)
        if ok:
            gs_name = getattr(self, "_detected_gamescope_session", "")
            self._save_boot_to_desktop_setting(requested_desktop, gs_name)
            self._update_boot_status_badge(requested_desktop)
        else:
            actual = self._is_system_boot_to_desktop()
            if hasattr(self, "chk_boot_desktop"):
                self.chk_boot_desktop.blockSignals(True)
                self.chk_boot_desktop.setChecked(actual)
                self.chk_boot_desktop.blockSignals(False)
            self._update_boot_status_badge(actual)

    def _on_auto_rotate_toggled(self, checked: bool):
        self._auto_rotate_active = checked
        if checked:
            if not hasattr(self, "_rotate_timer"):
                self._rotate_timer = QTimer(self)
                self._rotate_timer.setInterval(800)
                self._rotate_timer.timeout.connect(self._check_screen_orientation_tick)
            self._rotate_timer.start()
        else:
            if hasattr(self, "_rotate_timer"):
                self._rotate_timer.stop()

    def _check_screen_orientation_tick(self):
        if not self._auto_rotate_active:
            return
        accel_x_file = None
        for dev_path in (Path("/sys/bus/iio/devices/iio:device2"), Path("/sys/bus/iio/devices/iio:device0")):
            if (dev_path / "in_accel_x_raw").exists():
                accel_x_file = dev_path / "in_accel_x_raw"
                accel_y_file = dev_path / "in_accel_y_raw"
                break
        if accel_x_file and accel_x_file.exists() and accel_y_file.exists():
            try:
                x = int(accel_x_file.read_text().strip())
                y = int(accel_y_file.read_text().strip())
                new_rot = None
                if abs(x) > abs(y) and abs(x) > 5:
                    new_rot = "none" if x > 0 else "inverted"
                elif abs(y) > abs(x) and abs(y) > 5:
                    new_rot = "right" if y > 0 else "left"
                if new_rot and getattr(self, "_last_applied_rotation", None) != new_rot:
                    self._last_applied_rotation = new_rot
                    out_name = getattr(self, "_kscreen_output_name", None)
                    if not out_name:
                        try:
                            res_o = subprocess.run(["kscreen-doctor", "-o"], capture_output=True, text=True, check=False, timeout=1.5)
                            for line in (res_o.stdout or "").splitlines():
                                if "Output:" in line and ("eDP" in line or "DSI" in line):
                                    parts = line.split()
                                    if len(parts) >= 3:
                                        out_name = parts[2]
                                        break
                        except Exception:
                            pass
                        out_name = out_name or "1"
                        self._kscreen_output_name = out_name
                    subprocess.run(["kscreen-doctor", f"output.{out_name}.rotation.{new_rot}"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            except Exception:
                pass

    def _update_ui_texts(self):
        lang = self.ui_language
        self.btn_tab_tdp.setText(tr("tab_tdp", lang))
        self.btn_tab_controls.setText(tr("tab_controls", lang))
        self.btn_tab_screen.setText(tr("tab_screen", lang))

        if hasattr(self, "card_tdp_mode_title") and self.card_tdp_mode_title:
            self.card_tdp_mode_title.setText(tr("card_tdp_mode", lang))
        if hasattr(self, "tdp_mode_buttons"):
            for m_key, btn in self.tdp_mode_buttons.items():
                btn.setText(tr('mode_' + m_key, lang))
        if hasattr(self, "card_tdp_title") and self.card_tdp_title:
            self.card_tdp_title.setText(tr("card_tdp", lang))
        if hasattr(self, "card_cpu_title") and self.card_cpu_title:
            self.card_cpu_title.setText(tr("card_cpu", lang))
        if hasattr(self, "card_bat_title") and self.card_bat_title:
            self.card_bat_title.setText(tr("card_bat", lang))
        if hasattr(self, "card_monitor_title") and self.card_monitor_title:
            self.card_monitor_title.setText(tr("card_monitor", lang))
        if hasattr(self, "card_fan_title") and self.card_fan_title:
            self.card_fan_title.setText(tr("card_fan", lang))
        if hasattr(self, "card_resources_title") and self.card_resources_title:
            self.card_resources_title.setText(tr("card_resources", lang))
        if hasattr(self, "card_range_title") and self.card_range_title:
            self.card_range_title.setText(tr("card_range", lang))
        if hasattr(self, "card_rgb_title") and self.card_rgb_title:
            self.card_rgb_title.setText(tr("card_rgb", lang))
        if hasattr(self, "card_remap_title") and self.card_remap_title:
            self.card_remap_title.setText(tr("card_remap", lang))
        if hasattr(self, "card_sensor_title") and self.card_sensor_title:
            self.card_sensor_title.setText(tr("card_sensor", lang))
        if hasattr(self, "card_boot_title") and self.card_boot_title:
            self.card_boot_title.setText(tr("card_boot", lang))

        if hasattr(self, "lbl_tdp_title"):
            self.lbl_tdp_title.setText(tr("lbl_tdp", lang))
        if hasattr(self, "lbl_tdp_val") and hasattr(self, "slider_tdp"):
            self.lbl_tdp_val.setText(f"{self.slider_tdp.value()} W")
            self.lbl_tdp_val.show()
        if hasattr(self, "lbl_min_tdp_title"):
            self.lbl_min_tdp_title.setText(tr("lbl_min_tdp", lang))
        if hasattr(self, "lbl_max_tdp_title"):
            self.lbl_max_tdp_title.setText(tr("lbl_max_tdp", lang))
        if hasattr(self, "chk_cpu_boost"):
            self.chk_cpu_boost.setText(tr("chk_cpu_boost", lang))
        if hasattr(self, "chk_smt"):
            self.chk_smt.setText(tr("chk_smt", lang))
        if hasattr(self, "lbl_gov"):
            self.lbl_gov.setText(tr("lbl_governor", lang))
        if hasattr(self, "lbl_epp"):
            self.lbl_epp.setText(tr("lbl_epp", lang))
        if hasattr(self, "chk_charge_limit"):
            self.chk_charge_limit.setText(tr("chk_charge_limit", lang))
        if hasattr(self, "lbl_cs"):
            self.lbl_cs.setText(tr("lbl_charge_val", lang))
        if hasattr(self, "chk_fan_profile"):
            self.chk_fan_profile.setText(tr("chk_fan_profile", lang))

        if hasattr(self, "btn_ip_nav"):
            self.btn_ip_nav.setText(f"🎮  {tr('lbl_ip_title', lang)}   ›")
        if hasattr(self, "btn_ip_back"):
            self.btn_ip_back.setText(f"‹  {tr('btn_ip_back', lang)}")
        if hasattr(self, "card_ip_title") and self.card_ip_title:
            self.card_ip_title.setText(tr("lbl_ip_title", lang))
        if hasattr(self, "lbl_ip_mode_title"):
            self.lbl_ip_mode_title.setText(tr("lbl_ip_mode", lang))
        if hasattr(self, "lbl_ip_prof_title"):
            self.lbl_ip_prof_title.setText(tr("lbl_ip_profiles", lang))
        if hasattr(self, "cmb_ip_mode") and hasattr(self, "_ip_modes_data"):
            is_es = (lang == "es")
            cur_idx = self.cmb_ip_mode.currentIndex()
            self.cmb_ip_mode.blockSignals(True)
            self.cmb_ip_mode.clear()
            for m_code, l_es, l_en in self._ip_modes_data:
                self.cmb_ip_mode.addItem(l_es if is_es else l_en, m_code)
            if cur_idx >= 0 and cur_idx < self.cmb_ip_mode.count():
                self.cmb_ip_mode.setCurrentIndex(cur_idx)
            self.cmb_ip_mode.blockSignals(False)
        if hasattr(self, "chk_ip_swap_menu"):
            self.chk_ip_swap_menu.setText(tr("chk_ip_swap_menu", lang))
        if hasattr(self, "chk_ip_swap_select_start"):
            self.chk_ip_swap_select_start.setText(tr("chk_ip_swap_select_start", lang))
        if hasattr(self, "chk_ip_swap_guide_qa"):
            self.chk_ip_swap_guide_qa.setText(tr("chk_ip_swap_guide_qa", lang))
        if hasattr(self, "chk_ip_swap_vol"):
            self.chk_ip_swap_vol.setText(tr("chk_ip_swap_vol", lang))
        if hasattr(self, "btn_reset_ctrl"):
            self.btn_reset_ctrl.setText("🔄  " + tr("btn_reset_controllers", lang))
        if hasattr(self, "lbl_reset_ctrl_desc"):
            self.lbl_reset_ctrl_desc.setText(tr("lbl_reset_controllers_desc", lang))
        if hasattr(self, "chk_power_led"):
            self.chk_power_led.setText(tr("chk_power_led", lang))
        if hasattr(self, "chk_rgb_control"):
            self.chk_rgb_control.setText(tr("chk_rgb_control", lang))
        if hasattr(self, "chk_controller_led"):
            self.chk_controller_led.setText(tr("chk_controller_led", lang))
        if hasattr(self, "lbl_mode"):
            self.lbl_mode.setText(tr("lbl_rgb_mode", lang))
        if hasattr(self, "lbl_rgb_b_title"):
            self.lbl_rgb_b_title.setText(tr("lbl_rgb_brightness", lang))
        if hasattr(self, "lbl_rgb_s_title"):
            self.lbl_rgb_s_title.setText(tr("lbl_rgb_speed", lang))
        if hasattr(self, "chk_sync_slider_color"):
            self.chk_sync_slider_color.setText(tr("chk_sync_slider_color", lang))

        if hasattr(self, "lbl_s_info"):
            self.lbl_s_info.setText(tr("lbl_hwdb_status_title", lang))
        if hasattr(self, "desc_hwdb_lbl"):
            self.desc_hwdb_lbl.setText(tr("lbl_hwdb_desc", lang))
        if hasattr(self, "lbl_auto_rotate_hint"):
            self.lbl_auto_rotate_hint.setText(tr("lbl_auto_rotate_hint", lang))
        if hasattr(self, "lbl_boot_status_title"):
            self.lbl_boot_status_title.setText(tr("lbl_boot_status_title", lang))
        if hasattr(self, "chk_boot_desktop"):
            self.chk_boot_desktop.setText(tr("chk_boot_desktop", lang))
            self._update_boot_status_badge(self.chk_boot_desktop.isChecked())
        if hasattr(self, "lbl_boot_desc"):
            self.lbl_boot_desc.setText(tr("lbl_boot_desc", lang))

        if hasattr(self, "chk_fan_enabled"):
            self.chk_fan_enabled.setText(tr("chk_fan_enabled", lang))
        if hasattr(self, "chk_full_fan"):
            self.chk_full_fan.setText(tr("chk_full_fan", lang))
        if hasattr(self, "chk_thermal_safety"):
            self.chk_thermal_safety.setText(tr("chk_thermal_safety", lang))
        if hasattr(self, "chk_disable_fan_limits"):
            self.chk_disable_fan_limits.setText(tr("chk_disable_fan_limits", lang))

        if hasattr(self, "chk_remap_enabled"):
            self.chk_remap_enabled.setText(tr("chk_remap_enabled", lang))
        if hasattr(self, "lbl_rumble"):
            self.lbl_rumble.setText(tr("lbl_rumble_intensity", lang))
        if hasattr(self, "cmb_rumble"):
            cur_rumble = self.cmb_rumble.currentData()
            self.cmb_rumble.blockSignals(True)
            self.cmb_rumble.clear()
            for r_key, r_code in [("rumble_off", "OFF"), ("rumble_low", "LOW"), ("rumble_medium", "MEDIUM"), ("rumble_high", "HIGH")]:
                self.cmb_rumble.addItem(tr(r_key, lang), r_code)
            idx_r = self.cmb_rumble.findData(cur_rumble)
            if idx_r >= 0:
                self.cmb_rumble.setCurrentIndex(idx_r)
            self.cmb_rumble.blockSignals(False)
        if hasattr(self, "chk_touchpad"):
            self.chk_touchpad.setText(tr("chk_touchpad", lang))
        if hasattr(self, "chk_guide_shortcut"):
            self.chk_guide_shortcut.setText(tr("chk_guide_shortcut", lang))
        for btn_code, (lbl, key_name) in getattr(self, "remap_labels", {}).items():
            lbl.setText(tr(key_name, lang))
        for btn_code, cmb in getattr(self, "remap_combos", {}).items():
            cur_data = cmb.currentData()
            cmb.blockSignals(True)
            cmb.clear()
            for opt_key, act_code in REMAP_OPTIONS:
                display_txt = tr(opt_key, lang) if opt_key.startswith("remap_") else opt_key
                cmb.addItem(display_txt, act_code)
            idx = cmb.findData(cur_data)
            if idx >= 0:
                cmb.setCurrentIndex(idx)
            cmb.blockSignals(False)

        if hasattr(self, "version_label"):
            mode_txt = tr("status_decky_rpc" if self.backend.rpc_available else "status_local_sync", lang)
            self.version_label.setText(f"Version {APP_VERSION} • {mode_txt}")
        if hasattr(self, "tray") and hasattr(self, "slider_tdp"):
            tdp_val = self.slider_tdp.value()
            c_val = getattr(self, "_last_charge_limit_val", 80)
            c_enabled = self.chk_charge_limit.isChecked() if hasattr(self, "chk_charge_limit") else False

            charge_disp = c_val if c_enabled else 100
            self.tray.setToolTip(
                tr("tray_tooltip", lang).format(tdp=tdp_val, charge=charge_disp)
            )
        if hasattr(self, "btn_gear"):
            self.btn_gear.setToolTip(tr("gear_tooltip", lang))
        if hasattr(self, "btn_dock"):
            self.btn_dock.setToolTip(tr("btn_dock_collapse", lang))
        if hasattr(self, "btn_minimize"):
            self.btn_minimize.setToolTip(tr("btn_minimize", lang))
        if hasattr(self, "btn_close"):
            self.btn_close.setToolTip(tr("btn_close", lang))

        if hasattr(self, "btn_inject_hwdb"):
            self._check_hwdb_status()

    def _build_ui(self):
        root = QWidget(self)
        root.setObjectName("RootWidget")
        self.setCentralWidget(root)

        self.window_frame = QFrame(root)
        self.window_frame.setObjectName("WindowFrame")
        self.window_frame.setGeometry(0, 0, 430, 660)

        self.dock_handle = DockHandle(root, on_click=self.expand_from_dock)
        self.dock_handle.setGeometry(0, 0, 36, 130)
        self.dock_handle.hide()

        main_layout = QVBoxLayout(self.window_frame)
        main_layout.setContentsMargins(14, 10, 14, 12)
        main_layout.setSpacing(8)

        header_top_row = QHBoxLayout()
        header_top_row.setContentsMargins(0, 0, 0, 0)

        left_box = QHBoxLayout()
        left_box.setContentsMargins(0, 0, 0, 0)
        left_box.setSpacing(0)
        left_box.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

        self.btn_dock = DockArrowButton()
        self.btn_dock.setProperty("class", "DockBtn")
        self.btn_dock.setFixedSize(56, 36)
        self.btn_dock.setToolTip(tr("btn_dock_collapse", self.ui_language))
        self.btn_dock.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_dock.clicked.connect(self.collapse_to_dock)
        self._update_dock_button()
        left_box.addWidget(self.btn_dock)
        left_box.addSpacing(40)
        header_top_row.addLayout(left_box, 0)

        logo_box = QVBoxLayout()
        logo_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo_box.setSpacing(2)

        logo_label = QLabel()
        logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo_label.setStyleSheet("background: transparent;")
        ui_logo_file = LOGO_UI_PATH if LOGO_UI_PATH.exists() else LOGO_ICON_PATH
        if ui_logo_file.exists():
            pix = QPixmap(str(ui_logo_file)).scaled(
                185,
                68,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            logo_label.setPixmap(pix)
        else:
            logo_label.setText("LeGO Suite")
            logo_label.setStyleSheet("font-size: 22px; font-weight: 800; background: transparent;")
        logo_box.addWidget(logo_label)

        self.version_label = QLabel(f"Version {APP_VERSION} • Sincronizado")
        self.version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.version_label.setStyleSheet(
            "color: #9ca3af; font-size: 11px; font-weight: 600; letter-spacing: 0.05em; background: transparent;"
        )
        logo_box.addWidget(self.version_label)
        header_top_row.addLayout(logo_box, 1)

        win_ctrls = QHBoxLayout()
        win_ctrls.setSpacing(6)
        win_ctrls.setContentsMargins(0, 0, 0, 0)

        self.btn_gear = QPushButton("⚙")
        self.btn_gear.setProperty("class", "GearBtn")
        self.btn_gear.setFixedSize(28, 28)
        self.btn_gear.setToolTip(tr("gear_tooltip", self.ui_language))
        self.btn_gear.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_gear.clicked.connect(self._open_theme_dialog)
        win_ctrls.addWidget(self.btn_gear)

        self.btn_minimize = QPushButton("🗕")
        self.btn_minimize.setProperty("class", "WindowCtrlBtn")
        self.btn_minimize.setFixedSize(28, 28)
        self.btn_minimize.setToolTip(tr("btn_minimize", self.ui_language))
        self.btn_minimize.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_minimize.clicked.connect(self._slide_out)
        win_ctrls.addWidget(self.btn_minimize)

        self.btn_close = QPushButton("✕")
        self.btn_close.setObjectName("BtnClose")
        self.btn_close.setProperty("class", "WindowCtrlBtn")
        self.btn_close.setFixedSize(28, 28)
        self.btn_close.setToolTip(tr("btn_close", self.ui_language))
        self.btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_close.clicked.connect(self._slide_out)
        win_ctrls.addWidget(self.btn_close)

        header_top_row.addLayout(win_ctrls, 0)

        main_layout.addLayout(header_top_row)

        tab_bar = QHBoxLayout()
        tab_bar.setSpacing(6)

        self.btn_tab_tdp = QPushButton("TDP")
        self.btn_tab_tdp.setProperty("class", "TabBtn")
        self.btn_tab_tdp.setProperty("active", "true")
        self.btn_tab_tdp.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_tab_tdp.clicked.connect(lambda: self._switch_tab(0))

        self.btn_tab_controls = QPushButton("Controls")
        self.btn_tab_controls.setProperty("class", "TabBtn")
        self.btn_tab_controls.setProperty("active", "false")
        self.btn_tab_controls.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_tab_controls.clicked.connect(lambda: self._switch_tab(1))

        self.btn_tab_screen = QPushButton("Screen")
        self.btn_tab_screen.setProperty("class", "TabBtn")
        self.btn_tab_screen.setProperty("active", "false")
        self.btn_tab_screen.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_tab_screen.clicked.connect(lambda: self._switch_tab(2))

        tab_bar.addWidget(self.btn_tab_tdp)
        tab_bar.addWidget(self.btn_tab_controls)
        tab_bar.addWidget(self.btn_tab_screen)
        main_layout.addLayout(tab_bar)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._create_scrollable_page(self._build_tdp_tab()))
        self.stack.addWidget(self._create_scrollable_page(self._build_controls_tab()))
        self.stack.addWidget(self._create_scrollable_page(self._build_screen_tab()))
        self.stack.addWidget(self._create_scrollable_page(self._build_inputplumber_page()))
        main_layout.addWidget(self.stack, 1)

    def _create_scrollable_page(self, content_widget: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content_widget.setObjectName("ScrollContent")
        scroll.setWidget(content_widget)
        return scroll

    def _make_card(self, title: str):
        frame = QFrame()
        frame.setProperty("class", "SectionCard")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(12, 10, 12, 12)
        layout.setSpacing(8)
        lbl = None
        if title:
            lbl = QLabel(title)
            lbl.setProperty("class", "SectionTitle")
            layout.addWidget(lbl)
        return frame, layout, lbl


    def _build_tdp_tab(self) -> QWidget:
        page = QWidget()
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(2, 4, 6, 8)
        vbox.setSpacing(10)

        card_mode, l_mode, self.card_tdp_mode_title = self._make_card(tr("card_tdp_mode", self.ui_language))

        self.tdp_mode_buttons = {}
        self.tdp_mode_colors = {
            "quiet": "#0019ff",
            "balanced": "#f3f4f6",
            "performance": "#ff0004",
            "custom": "#ff00d9"
        }
        modes_grid = QHBoxLayout()
        modes_grid.setSpacing(6)

        mode_defs = [
            ("quiet", "mode_quiet"),
            ("balanced", "mode_balanced"),
            ("performance", "mode_performance"),
            ("custom", "mode_custom")
        ]

        for m_key, m_tr_key in mode_defs:
            btn = QPushButton(tr(m_tr_key, self.ui_language))
            btn.setProperty("class", "ActionBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet("font-size: 11px; font-weight: 700; text-align: center; padding: 7px 4px; border-radius: 6px;")
            btn.clicked.connect(lambda checked=False, k=m_key: self._on_tdp_mode_selected(k))
            self.tdp_mode_buttons[m_key] = btn
            modes_grid.addWidget(btn)

        l_mode.addLayout(modes_grid)
        vbox.addWidget(card_mode)

        self.custom_tdp_container = QWidget()
        custom_vbox = QVBoxLayout(self.custom_tdp_container)
        custom_vbox.setContentsMargins(0, 0, 0, 0)
        custom_vbox.setSpacing(10)

        card_tdp, l_tdp, self.card_tdp_title = self._make_card(tr("card_tdp", self.ui_language))

        tdp_top = QHBoxLayout()
        self.lbl_tdp_title = QLabel(tr("lbl_tdp", self.ui_language))
        self.lbl_tdp_title.setProperty("class", "RowLabel")
        self.lbl_tdp_val = QLabel("15 W")
        self.lbl_tdp_val.setProperty("class", "ValueBadge")
        self.lbl_tdp_val.setStyleSheet("color: #60a5fa; font-weight: 800; font-size: 14px; min-width: 55px; text-align: right;")
        self.lbl_tdp_val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        tdp_top.addWidget(self.lbl_tdp_title)
        tdp_top.addStretch()
        tdp_top.addWidget(self.lbl_tdp_val)
        l_tdp.addLayout(tdp_top)

        self.slider_tdp = QSlider(Qt.Orientation.Horizontal)
        self.slider_tdp.setRange(4, 40)
        self.slider_tdp.setValue(15)
        self.slider_tdp.valueChanged.connect(self._on_tdp_slider_preview)
        self.slider_tdp.sliderReleased.connect(self._on_tdp_slider_commit)
        l_tdp.addWidget(self.slider_tdp)

        preset_row = QHBoxLayout()
        for w_val, w_name in [(8, "8W"), (15, "15W"), (20, "20W"), (25, "25W"), (30, "30W")]:
            btn = QPushButton(w_name)
            btn.setProperty("class", "ActionBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, v=w_val: self._set_quick_tdp(v))
            preset_row.addWidget(btn)
        l_tdp.addLayout(preset_row)

        custom_vbox.addWidget(card_tdp)

        card_cpu, l_cpu, self.card_cpu_title = self._make_card(tr("card_cpu", self.ui_language))

        self.chk_cpu_boost = QCheckBox(tr("chk_cpu_boost", self.ui_language))
        self.chk_cpu_boost.toggled.connect(self._on_cpu_boost_toggled)
        l_cpu.addWidget(self.chk_cpu_boost)

        self.chk_smt = QCheckBox(tr("chk_smt", self.ui_language))
        self.chk_smt.toggled.connect(self._on_smt_toggled)
        l_cpu.addWidget(self.chk_smt)

        gov_row = QHBoxLayout()
        self.lbl_gov = QLabel(tr("lbl_governor", self.ui_language))
        self.lbl_gov.setProperty("class", "RowLabel")
        self.cmb_governor = QComboBox()
        self.cmb_governor.addItems(["powersave", "performance"])
        self.cmb_governor.currentTextChanged.connect(self._on_governor_changed)
        gov_row.addWidget(self.lbl_gov)
        gov_row.addStretch()
        gov_row.addWidget(self.cmb_governor)
        l_cpu.addLayout(gov_row)

        epp_row = QHBoxLayout()
        self.lbl_epp = QLabel(tr("lbl_epp", self.ui_language))
        self.lbl_epp.setProperty("class", "RowLabel")
        self.cmb_epp = QComboBox()
        self.cmb_epp.addItems(["power", "balance_power", "balance_performance", "performance"])
        self.cmb_epp.currentTextChanged.connect(self._on_epp_changed)
        epp_row.addWidget(self.lbl_epp)
        epp_row.addStretch()
        epp_row.addWidget(self.cmb_epp)
        l_cpu.addLayout(epp_row)

        custom_vbox.addWidget(card_cpu)

        vbox.addWidget(self.custom_tdp_container)

        card_bat, l_bat, self.card_bat_title = self._make_card(tr("card_bat", self.ui_language))

        self.chk_charge_limit = QCheckBox(tr("chk_charge_limit", self.ui_language))
        self.chk_charge_limit.toggled.connect(self._on_charge_limit_toggled)
        l_bat.addWidget(self.chk_charge_limit)
        vbox.addWidget(card_bat)

        card_resources, l_resources, self.card_resources_title = self._make_card(tr("card_resources", self.ui_language))

        res_row = QHBoxLayout()
        res_row.setContentsMargins(4, 2, 4, 2)
        res_row.setSpacing(8)

        res_cpu_box = QHBoxLayout()
        res_cpu_box.setSpacing(5)
        lbl_res_cpu_icon = QLabel()
        cpu_pm = QPixmap(16, 16)
        cpu_pm.fill(Qt.GlobalColor.transparent)
        p_cpu = QPainter(cpu_pm)
        p_cpu.setRenderHint(QPainter.RenderHint.Antialiasing)
        p_cpu.setPen(QColor("#9ca3af"))
        p_cpu.setBrush(QColor("#38bdf8"))
        p_cpu.drawRoundedRect(4, 4, 8, 8, 1.5, 1.5)
        for i in (5, 8, 11):
            p_cpu.drawLine(i, 1, i, 3)
            p_cpu.drawLine(i, 13, i, 15)
            p_cpu.drawLine(1, i, 3, i)
            p_cpu.drawLine(13, i, 15, i)
        p_cpu.end()
        lbl_res_cpu_icon.setPixmap(cpu_pm)
        lbl_res_cpu_title = QLabel("CPU:")
        lbl_res_cpu_title.setStyleSheet("font-weight: 700; font-size: 11px; color: #9ca3af;")
        self.lbl_cpu_usage_val = QLabel("-- %")
        self.lbl_cpu_usage_val.setStyleSheet("color: #38bdf8; font-weight: 800; font-size: 12px; background: rgba(56, 189, 248, 0.12); padding: 2px 6px; border-radius: 5px;")
        res_cpu_box.addWidget(lbl_res_cpu_icon)
        res_cpu_box.addWidget(lbl_res_cpu_title)
        res_cpu_box.addWidget(self.lbl_cpu_usage_val)
        res_row.addLayout(res_cpu_box)

        res_row.addStretch()

        res_gpu_box = QHBoxLayout()
        res_gpu_box.setSpacing(5)
        lbl_res_gpu_icon = QLabel()
        gpu_pm = QPixmap(16, 16)
        gpu_pm.fill(Qt.GlobalColor.transparent)
        p_gpu = QPainter(gpu_pm)
        p_gpu.setRenderHint(QPainter.RenderHint.Antialiasing)
        p_gpu.setPen(QColor("#9ca3af"))
        p_gpu.setBrush(QColor("#38bdf8"))
        p_gpu.drawRoundedRect(4, 4, 8, 8, 1.5, 1.5)
        for i in (5, 8, 11):
            p_gpu.drawLine(i, 1, i, 3)
            p_gpu.drawLine(i, 13, i, 15)
            p_gpu.drawLine(1, i, 3, i)
            p_gpu.drawLine(13, i, 15, i)
        p_gpu.end()
        lbl_res_gpu_icon.setPixmap(gpu_pm)
        lbl_res_gpu_title = QLabel("GPU:")
        lbl_res_gpu_title.setStyleSheet("font-weight: 700; font-size: 11px; color: #9ca3af;")
        self.lbl_gpu_usage_val = QLabel("-- %")
        self.lbl_gpu_usage_val.setStyleSheet("color: #38bdf8; font-weight: 800; font-size: 12px; background: rgba(56, 189, 248, 0.12); padding: 2px 6px; border-radius: 5px;")
        res_gpu_box.addWidget(lbl_res_gpu_icon)
        res_gpu_box.addWidget(lbl_res_gpu_title)
        res_gpu_box.addWidget(self.lbl_gpu_usage_val)
        res_row.addLayout(res_gpu_box)

        res_row.addStretch()

        res_ram_box = QHBoxLayout()
        res_ram_box.setSpacing(5)
        lbl_res_ram_icon = QLabel()
        ram_pm = QPixmap(16, 16)
        ram_pm.fill(Qt.GlobalColor.transparent)
        p_ram = QPainter(ram_pm)
        p_ram.setRenderHint(QPainter.RenderHint.Antialiasing)
        p_ram.setPen(QColor("#9ca3af"))
        p_ram.setBrush(QColor("#1e293b"))
        p_ram.drawRoundedRect(1, 4, 14, 7, 1, 1)
        p_ram.setBrush(QColor("#38bdf8"))
        p_ram.setPen(Qt.PenStyle.NoPen)
        for x in (3, 7, 11):
            p_ram.drawRect(x, 6, 2, 3)
        p_ram.setPen(QColor("#facc15"))
        for x in (2, 4, 6, 9, 11, 13):
            p_ram.drawLine(x, 12, x, 13)
        p_ram.end()
        lbl_res_ram_icon.setPixmap(ram_pm)
        lbl_res_ram_title = QLabel("RAM:")
        lbl_res_ram_title.setStyleSheet("font-weight: 700; font-size: 11px; color: #9ca3af;")
        self.lbl_ram_usage_val = QLabel("-- %")
        self.lbl_ram_usage_val.setStyleSheet("color: #38bdf8; font-weight: 800; font-size: 12px; background: rgba(56, 189, 248, 0.12); padding: 2px 6px; border-radius: 5px;")
        res_ram_box.addWidget(lbl_res_ram_icon)
        res_ram_box.addWidget(lbl_res_ram_title)
        res_ram_box.addWidget(self.lbl_ram_usage_val)
        res_row.addLayout(res_ram_box)

        l_resources.addLayout(res_row)
        custom_vbox.addWidget(card_resources)

        card_monitor, l_monitor, self.card_monitor_title = self._make_card(tr("card_monitor", self.ui_language))

        temp_row = QHBoxLayout()
        temp_row.setContentsMargins(4, 2, 4, 2)
        temp_row.setSpacing(8)

        cpu_box = QHBoxLayout()
        cpu_box.setSpacing(5)
        self.lbl_cpu_temp_title = QLabel("Temp CPU:")
        self.lbl_cpu_temp_title.setStyleSheet("font-weight: 700; font-size: 11px; color: #9ca3af;")
        self.lbl_cpu_temp_val = QLabel("-- °C")
        self.lbl_cpu_temp_val.setStyleSheet("color: #38bdf8; font-weight: 800; font-size: 12px; background: rgba(56, 189, 248, 0.12); padding: 2px 6px; border-radius: 5px;")
        cpu_box.addWidget(self.lbl_cpu_temp_title)
        cpu_box.addWidget(self.lbl_cpu_temp_val)
        temp_row.addLayout(cpu_box)

        temp_row.addStretch()

        fan_center_box = QHBoxLayout()
        fan_center_box.setSpacing(5)
        self.fan_anim_widget = AnimatedFanWidget()
        self.lbl_fan_rpm_val = QLabel("-- RPM")
        self.lbl_fan_rpm_val.setStyleSheet("color: #38bdf8; font-weight: 800; font-size: 12px; background: rgba(56, 189, 248, 0.12); padding: 2px 6px; border-radius: 5px;")
        fan_center_box.addWidget(self.fan_anim_widget)
        fan_center_box.addWidget(self.lbl_fan_rpm_val)
        temp_row.addLayout(fan_center_box)

        temp_row.addStretch()

        gpu_box = QHBoxLayout()
        gpu_box.setSpacing(5)
        self.lbl_gpu_temp_title = QLabel("Temp GPU:")
        self.lbl_gpu_temp_title.setStyleSheet("font-weight: 700; font-size: 11px; color: #9ca3af;")
        self.lbl_gpu_temp_val = QLabel("-- °C")
        self.lbl_gpu_temp_val.setStyleSheet("color: #38bdf8; font-weight: 800; font-size: 12px; background: rgba(56, 189, 248, 0.12); padding: 2px 6px; border-radius: 5px;")
        gpu_box.addWidget(self.lbl_gpu_temp_title)
        gpu_box.addWidget(self.lbl_gpu_temp_val)
        temp_row.addLayout(gpu_box)

        l_monitor.addLayout(temp_row)
        custom_vbox.addWidget(card_monitor)

        card_fan, l_fan, self.card_fan_title = self._make_card(tr("card_fan", self.ui_language))

        self.chk_fan_enabled = QCheckBox(tr("chk_fan_enabled", self.ui_language))
        self.chk_fan_enabled.toggled.connect(self._on_fan_enabled_toggled)
        l_fan.addWidget(self.chk_fan_enabled)

        self.fan_controls_container = QWidget()
        fc_layout = QVBoxLayout(self.fan_controls_container)
        fc_layout.setContentsMargins(0, 4, 0, 0)
        fc_layout.setSpacing(6)

        self.chk_full_fan = QCheckBox(tr("chk_full_fan", self.ui_language))
        self.chk_full_fan.toggled.connect(self._on_full_fan_toggled)
        fc_layout.addWidget(self.chk_full_fan)

        self.chk_thermal_safety = QCheckBox(tr("chk_thermal_safety", self.ui_language))
        self.chk_thermal_safety.toggled.connect(self._on_thermal_safety_toggled)
        fc_layout.addWidget(self.chk_thermal_safety)

        self.chk_disable_fan_limits = QCheckBox(tr("chk_disable_fan_limits", self.ui_language))
        self.chk_disable_fan_limits.toggled.connect(self._on_disable_fan_limits_toggled)
        fc_layout.addWidget(self.chk_disable_fan_limits)

        self.fan_sliders = {}
        self.fan_labels = {}
        grid_fan = QGridLayout()
        grid_fan.setSpacing(6)
        for idx, temp in enumerate(FAN_TEMPS):
            lbl_t = QLabel(f"{temp} °C")
            lbl_t.setStyleSheet("color: #9ca3af; font-size: 12px; font-weight: 600;")
            sl = QSlider(Qt.Orientation.Horizontal)
            sl.setRange(5, 115)
            sl.setSingleStep(5)
            sl.setPageStep(5)
            default_spd = DEFAULT_FAN_VALUES[temp]
            sl.setValue(default_spd)
            lbl_v = QLabel(f"{default_spd}%")
            lbl_v.setFixedWidth(38)
            lbl_v.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            lbl_v.setStyleSheet("color: #e5e7eb; font-size: 12px; font-weight: 600;")

            sl.valueChanged.connect(lambda val, t=temp: self._on_fan_point_preview(t, val))
            sl.sliderReleased.connect(self._on_fan_curve_commit)

            self.fan_sliders[temp] = sl
            self.fan_labels[temp] = lbl_v

            grid_fan.addWidget(lbl_t, idx, 0)
            grid_fan.addWidget(sl, idx, 1)
            grid_fan.addWidget(lbl_v, idx, 2)

        self.fan_chart = FanCurveChart(self.fan_sliders, on_commit=self._on_fan_curve_commit, accent=self.ui_accent_color)
        fc_layout.addWidget(self.fan_chart)
        fc_layout.addLayout(grid_fan)
        l_fan.addWidget(self.fan_controls_container)
        custom_vbox.addWidget(card_fan)

        card_range, l_range, self.card_range_title = self._make_card(tr("card_range", self.ui_language))
        min_row = QHBoxLayout()
        self.lbl_min_tdp_title = QLabel(tr("lbl_min_tdp", self.ui_language))
        self.lbl_min_tdp_title.setStyleSheet("color: #ffffff;")
        min_row.addWidget(self.lbl_min_tdp_title)
        self.lbl_min_tdp = QLabel("4 W")
        self.lbl_min_tdp.setProperty("class", "ValueBadge")
        min_row.addStretch()
        min_row.addWidget(self.lbl_min_tdp)
        l_range.addLayout(min_row)

        self.slider_min_tdp = QSlider(Qt.Orientation.Horizontal)
        self.slider_min_tdp.setRange(3, 12)
        self.slider_min_tdp.valueChanged.connect(lambda v: self.lbl_min_tdp.setText(f"{v} W"))
        self.slider_min_tdp.sliderReleased.connect(self._on_tdp_range_commit)
        l_range.addWidget(self.slider_min_tdp)

        max_row = QHBoxLayout()
        self.lbl_max_tdp_title = QLabel(tr("lbl_max_tdp", self.ui_language))
        self.lbl_max_tdp_title.setStyleSheet("color: #ffffff;")
        max_row.addWidget(self.lbl_max_tdp_title)
        self.lbl_max_tdp = QLabel("40 W")
        self.lbl_max_tdp.setProperty("class", "ValueBadge")
        max_row.addStretch()
        max_row.addWidget(self.lbl_max_tdp)
        l_range.addLayout(max_row)

        self.slider_max_tdp = QSlider(Qt.Orientation.Horizontal)
        self.slider_max_tdp.setRange(15, 45)
        self.slider_max_tdp.valueChanged.connect(lambda v: self.lbl_max_tdp.setText(f"{v} W"))
        self.slider_max_tdp.sliderReleased.connect(self._on_tdp_range_commit)
        l_range.addWidget(self.slider_max_tdp)

        custom_vbox.addWidget(card_range)
        vbox.addStretch()
        return page


    def _build_controls_tab(self) -> QWidget:
        page = QWidget()
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(2, 4, 6, 8)
        vbox.setSpacing(10)

        self.btn_ip_nav = QPushButton(f"🎮  {tr('lbl_ip_title', self.ui_language)}   ›")
        self.btn_ip_nav.setProperty("class", "ActionBtn")
        self.btn_ip_nav.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 rgba(37, 99, 235, 0.25), stop:1 rgba(14, 165, 233, 0.18));
                border: 1px solid rgba(56, 189, 248, 0.4);
                border-radius: 8px;
                padding: 10px 14px;
                font-weight: 700;
                font-size: 13px;
                color: #38bdf8;
                text-align: left;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 rgba(37, 99, 235, 0.4), stop:1 rgba(14, 165, 233, 0.3));
                border-color: #38bdf8;
            }
        """)
        self.btn_ip_nav.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_ip_nav.clicked.connect(self._open_inputplumber_submenu)
        vbox.addWidget(self.btn_ip_nav)

        card_rgb, l_rgb, self.card_rgb_title = self._make_card(tr("card_rgb", self.ui_language))

        self.chk_power_led = QCheckBox(tr("chk_power_led", self.ui_language))
        self.chk_power_led.toggled.connect(self._on_power_led_toggled)
        l_rgb.addWidget(self.chk_power_led)

        self.chk_rgb_control = QCheckBox(tr("chk_rgb_control", self.ui_language))
        self.chk_rgb_control.toggled.connect(self._on_rgb_control_toggled)
        l_rgb.addWidget(self.chk_rgb_control)

        self.rgb_details_container = QWidget()
        rgb_vbox = QVBoxLayout(self.rgb_details_container)
        rgb_vbox.setContentsMargins(0, 4, 0, 0)
        rgb_vbox.setSpacing(8)

        self.chk_controller_led = QCheckBox(tr("chk_controller_led", self.ui_language))
        self.chk_controller_led.toggled.connect(self._on_controller_led_toggled)
        rgb_vbox.addWidget(self.chk_controller_led)

        self.stick_preview = DualStickRgbWidget(self)
        rgb_vbox.addWidget(self.stick_preview)

        mode_row = QHBoxLayout()
        self.lbl_mode = QLabel(tr("lbl_rgb_mode", self.ui_language))
        self.lbl_mode.setProperty("class", "RowLabel")
        self.cmb_rgb_mode = QComboBox()
        for m in RGB_MODES:
            self.cmb_rgb_mode.addItem(m.capitalize(), m)
        self.cmb_rgb_mode.currentIndexChanged.connect(self._on_rgb_param_changed)
        mode_row.addWidget(self.lbl_mode)
        mode_row.addStretch()
        mode_row.addWidget(self.cmb_rgb_mode)
        rgb_vbox.addLayout(mode_row)

        b_top = QHBoxLayout()
        self.lbl_rgb_b_title = QLabel(tr("lbl_rgb_brightness", self.ui_language))
        self.lbl_rgb_b_title.setProperty("class", "RowLabel")
        b_top.addWidget(self.lbl_rgb_b_title)
        self.lbl_rgb_brightness = QLabel("50%")
        self.lbl_rgb_brightness.setProperty("class", "ValueBadge")
        b_top.addStretch()
        b_top.addWidget(self.lbl_rgb_brightness)
        rgb_vbox.addLayout(b_top)

        self.slider_rgb_brightness = QSlider(Qt.Orientation.Horizontal)
        self.slider_rgb_brightness.setRange(1, 100)
        self.slider_rgb_brightness.setValue(50)
        self.slider_rgb_brightness.valueChanged.connect(self._on_rgb_slider_preview)
        self.slider_rgb_brightness.sliderReleased.connect(self._on_rgb_param_changed)
        rgb_vbox.addWidget(self.slider_rgb_brightness)

        self.speed_widget = QWidget()
        sp_vbox = QVBoxLayout(self.speed_widget)
        sp_vbox.setContentsMargins(0, 0, 0, 0)
        sp_vbox.setSpacing(4)
        sp_top = QHBoxLayout()
        self.lbl_rgb_s_title = QLabel(tr("lbl_rgb_speed", self.ui_language))
        self.lbl_rgb_s_title.setProperty("class", "RowLabel")
        sp_top.addWidget(self.lbl_rgb_s_title)
        self.lbl_rgb_speed = QLabel("50%")
        self.lbl_rgb_speed.setProperty("class", "ValueBadge")
        sp_top.addStretch()
        sp_top.addWidget(self.lbl_rgb_speed)
        sp_vbox.addLayout(sp_top)

        self.slider_rgb_speed = QSlider(Qt.Orientation.Horizontal)
        self.slider_rgb_speed.setRange(1, 100)
        self.slider_rgb_speed.setValue(50)
        self.slider_rgb_speed.valueChanged.connect(self._on_rgb_slider_preview)
        self.slider_rgb_speed.sliderReleased.connect(self._on_rgb_param_changed)
        sp_vbox.addWidget(self.slider_rgb_speed)
        rgb_vbox.addWidget(self.speed_widget)

        self.hue_widget = QWidget()
        hue_vbox = QVBoxLayout(self.hue_widget)
        hue_vbox.setContentsMargins(0, 0, 0, 0)
        hue_vbox.setSpacing(4)
        h_top = QHBoxLayout()
        lbl_rgb_h_title = QLabel("Hue (Color)")
        lbl_rgb_h_title.setProperty("class", "RowLabel")
        h_top.addWidget(lbl_rgb_h_title)
        self.lbl_rgb_hue = QLabel("0°")
        self.lbl_rgb_hue.setProperty("class", "ValueBadge")
        h_top.addStretch()
        h_top.addWidget(self.lbl_rgb_hue)
        hue_vbox.addLayout(h_top)

        self.slider_rgb_hue = QSlider(Qt.Orientation.Horizontal)
        self.slider_rgb_hue.setObjectName("HueSlider")
        self.slider_rgb_hue.setRange(0, 359)
        self.slider_rgb_hue.setValue(0)
        self.slider_rgb_hue.valueChanged.connect(self._on_rgb_slider_preview)
        self.slider_rgb_hue.sliderReleased.connect(self._on_rgb_param_changed)
        hue_vbox.addWidget(self.slider_rgb_hue)

        self.chk_sync_slider_color = QCheckBox(tr("chk_sync_slider_color", self.ui_language))
        self.chk_sync_slider_color.setStyleSheet("color: #e5e7eb; font-size: 11px; font-weight: 600; margin-top: 4px;")
        self.chk_sync_slider_color.toggled.connect(self._on_sync_slider_color_toggled)
        hue_vbox.addWidget(self.chk_sync_slider_color)

        rgb_vbox.addWidget(self.hue_widget)

        l_rgb.addWidget(self.rgb_details_container)
        vbox.addWidget(card_rgb)

        card_remap, l_remap, self.card_remap_title = self._make_card(tr("card_remap", self.ui_language))

        row_rumble = QHBoxLayout()
        self.lbl_rumble = QLabel(tr("lbl_rumble_intensity", self.ui_language))
        self.lbl_rumble.setProperty("class", "RowLabel")
        self.cmb_rumble = QComboBox()
        for r_key, r_code in [("rumble_off", "OFF"), ("rumble_low", "LOW"), ("rumble_medium", "MEDIUM"), ("rumble_high", "HIGH")]:
            self.cmb_rumble.addItem(tr(r_key, self.ui_language), r_code)
        self.cmb_rumble.currentIndexChanged.connect(self._on_rumble_changed)
        row_rumble.addWidget(self.lbl_rumble)
        row_rumble.addStretch()
        row_rumble.addWidget(self.cmb_rumble)
        l_remap.addLayout(row_rumble)

        self.chk_touchpad = QCheckBox(tr("chk_touchpad", self.ui_language))
        self.chk_touchpad.toggled.connect(self._on_touchpad_toggled)
        l_remap.addWidget(self.chk_touchpad)

        self.chk_guide_shortcut = QCheckBox(tr("chk_guide_shortcut", self.ui_language))
        self.chk_guide_shortcut.setChecked(True)
        self.chk_guide_shortcut.toggled.connect(self._on_guide_shortcut_toggled)
        l_remap.addWidget(self.chk_guide_shortcut)

        self.chk_remap_enabled = QCheckBox(tr("chk_remap_enabled", self.ui_language))
        self.chk_remap_enabled.toggled.connect(self._on_remap_changed)
        l_remap.addWidget(self.chk_remap_enabled)

        self.remap_combos = {}
        self.remap_labels = {}
        button_keys = [
            ("Y1", "btn_y1"),
            ("Y2", "btn_y2"),
            ("Y3", "btn_y3"),
            ("M2", "btn_m2"),
            ("M3", "btn_m3"),
        ]
        for btn_code, key_name in button_keys:
            row = QHBoxLayout()
            lbl = QLabel(tr(key_name, self.ui_language))
            lbl.setProperty("class", "RowLabel")
            self.remap_labels[btn_code] = (lbl, key_name)
            cmb = QComboBox()
            for opt_key, act_code in REMAP_OPTIONS:
                display_txt = tr(opt_key, self.ui_language) if opt_key.startswith("remap_") else opt_key
                cmb.addItem(display_txt, act_code)
            cmb.currentIndexChanged.connect(
                lambda idx, b=btn_code: self._on_single_button_remap(b)
            )
            self.remap_combos[btn_code] = cmb
            row.addWidget(lbl)
            row.addStretch()
            row.addWidget(cmb)
            l_remap.addLayout(row)

        vbox.addWidget(card_remap)
        vbox.addStretch()
        return page


    def _build_inputplumber_page(self) -> QWidget:
        page = QWidget()
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(2, 4, 6, 8)
        vbox.setSpacing(8)

        self.btn_ip_back = QPushButton(f"‹  {tr('btn_ip_back', self.ui_language)}")
        self.btn_ip_back.setProperty("class", "ActionBtn")
        self.btn_ip_back.setStyleSheet("""
            QPushButton {
                background: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 6px;
                padding: 6px 10px;
                font-weight: 700;
                font-size: 11px;
                color: #60a5fa;
                text-align: left;
            }
            QPushButton:hover {
                background: rgba(255, 255, 255, 0.15);
            }
        """)
        self.btn_ip_back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_ip_back.clicked.connect(lambda: self._switch_tab(1))
        vbox.addWidget(self.btn_ip_back)

        card_ip, l_ip, self.card_ip_title = self._make_card(tr("lbl_ip_title", self.ui_language))

        st_row = QHBoxLayout()
        self.lbl_ip_st_title = QLabel("Status:")
        self.lbl_ip_st_title.setProperty("class", "RowLabel")
        self.lbl_ip_st_title.setStyleSheet("font-size: 11px;")
        self.lbl_ip_status = QLabel(tr("lbl_ip_status_standby", self.ui_language))
        self.lbl_ip_status.setStyleSheet("color: #f59e0b; font-weight: 700; font-size: 11px;")
        st_row.addWidget(self.lbl_ip_st_title)
        st_row.addStretch()
        st_row.addWidget(self.lbl_ip_status)
        l_ip.addLayout(st_row)

        m_row = QVBoxLayout()
        m_row.setSpacing(4)
        self.lbl_ip_mode_title = QLabel(tr("lbl_ip_mode", self.ui_language))
        self.lbl_ip_mode_title.setProperty("class", "RowLabel")
        self.lbl_ip_mode_title.setStyleSheet("font-size: 11px; font-weight: 600;")
        self.cmb_ip_mode = QComboBox()
        self.cmb_ip_mode.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cmb_ip_mode.setStyleSheet("font-size: 11px; padding: 4px 6px;")

        self._ip_modes_data = [
            ("default", "Por Defecto (Nativo Legion Go)", "Default (Native Legion Go)"),
            ("xbox-elite", "Xbox Elite", "Xbox Elite"),
            ("xbox-series", "Xbox Series X|S", "Xbox Series X|S"),
            ("ds5", "PlayStation DualSense (PS5)", "PlayStation DualSense (PS5)"),
            ("ds5-edge", "PlayStation DualSense Edge", "PlayStation DualSense Edge"),
            ("deck-uhid", "Steam Deck (Virtual)", "Steam Deck (Virtual)"),
            ("hori-steam", "Hori Steam Controller", "Hori Steam Controller"),
            ("8bitdo-u2", "8BitDo Ultimate 2", "8BitDo Ultimate 2"),
        ]
        is_es = (self.ui_language == "es")
        for m_code, l_es, l_en in self._ip_modes_data:
            self.cmb_ip_mode.addItem(l_es if is_es else l_en, m_code)

        self.cmb_ip_mode.currentIndexChanged.connect(self._on_ip_mode_changed)
        m_row.addWidget(self.lbl_ip_mode_title)
        m_row.addWidget(self.cmb_ip_mode)
        l_ip.addLayout(m_row)

        self.lbl_ip_prof_title = QLabel(tr("lbl_ip_profiles", self.ui_language))
        self.lbl_ip_prof_title.setProperty("class", "SectionTitle")
        self.lbl_ip_prof_title.setStyleSheet("font-size: 10px; margin-top: 4px;")
        l_ip.addWidget(self.lbl_ip_prof_title)

        self.chk_ip_swap_menu = QCheckBox(tr("chk_ip_swap_menu", self.ui_language))
        self.chk_ip_swap_menu.setStyleSheet("font-size: 11px; font-weight: 500; line-height: 1.2;")
        self.chk_ip_swap_vol = QCheckBox(tr("chk_ip_swap_vol", self.ui_language))
        self.chk_ip_swap_vol.setStyleSheet("font-size: 11px; font-weight: 500; line-height: 1.2;")
        self.chk_ip_swap_select_start = QCheckBox(tr("chk_ip_swap_select_start", self.ui_language))
        self.chk_ip_swap_select_start.setStyleSheet("font-size: 11px; font-weight: 500; line-height: 1.2;")
        self.chk_ip_swap_guide_qa = QCheckBox(tr("chk_ip_swap_guide_qa", self.ui_language))
        self.chk_ip_swap_guide_qa.setStyleSheet("font-size: 11px; font-weight: 500; line-height: 1.2;")
        self.chk_ip_swap_menu.toggled.connect(self._on_ip_profiles_changed)
        self.chk_ip_swap_vol.toggled.connect(self._on_ip_profiles_changed)
        self.chk_ip_swap_select_start.toggled.connect(self._on_ip_profiles_changed)
        self.chk_ip_swap_guide_qa.toggled.connect(self._on_ip_profiles_changed)
        l_ip.addWidget(self.chk_ip_swap_menu)
        l_ip.addWidget(self.chk_ip_swap_vol)
        l_ip.addWidget(self.chk_ip_swap_select_start)
        l_ip.addWidget(self.chk_ip_swap_guide_qa)

        l_ip.addSpacing(6)
        self.btn_reset_ctrl = QPushButton("🔄  " + tr("btn_reset_controllers", self.ui_language))
        self.btn_reset_ctrl.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reset_ctrl.setStyleSheet("""
            QPushButton {
                background: rgba(239, 68, 68, 0.15);
                border: 1px solid rgba(239, 68, 68, 0.35);
                border-radius: 6px;
                padding: 6px 10px;
                font-weight: 700;
                font-size: 11px;
                color: #f87171;
            }
            QPushButton:hover {
                background: rgba(239, 68, 68, 0.28);
                border-color: #f87171;
                color: #ffffff;
            }
        """)
        self.btn_reset_ctrl.clicked.connect(self._on_reset_controllers_clicked)
        l_ip.addWidget(self.btn_reset_ctrl)

        self.lbl_reset_ctrl_desc = QLabel(tr("lbl_reset_controllers_desc", self.ui_language))
        self.lbl_reset_ctrl_desc.setWordWrap(True)
        self.lbl_reset_ctrl_desc.setStyleSheet("color: #64748b; font-size: 10px; margin-top: 1px;")
        l_ip.addWidget(self.lbl_reset_ctrl_desc)

        vbox.addWidget(card_ip)
        vbox.addStretch()
        return page

    def _on_reset_controllers_clicked(self):
        self.btn_reset_ctrl.setEnabled(False)
        self.btn_reset_ctrl.setText("⏳  " + tr("lbl_ip_status_active", self.ui_language))
        QApplication.processEvents()
        try:
            res = self.backend.call("reset_controllers")
        except Exception:
            res = None
        if res is None:
            try:
                import controllers
                controllers.reset_controllers()
            except Exception:
                pass

        self._refresh_inputplumber_status()
        if hasattr(self, "stick_preview"):
            self.stick_preview.set_rgb_state(True, "SOLID", 202, 50, 50)
        if hasattr(self, "slider_rgb_brightness"):
            self.slider_rgb_brightness.setValue(50)
        if hasattr(self, "slider_rgb_hue"):
            self.slider_rgb_hue.setValue(202)
        if hasattr(self, "chk_ip_swap_menu"):
            self.chk_ip_swap_menu.setChecked(False)
        if hasattr(self, "chk_ip_swap_select_start"):
            self.chk_ip_swap_select_start.setChecked(False)
        if hasattr(self, "chk_ip_swap_guide_qa"):
            self.chk_ip_swap_guide_qa.setChecked(False)
        if hasattr(self, "chk_ip_swap_vol"):
            self.chk_ip_swap_vol.setChecked(False)

        self.btn_reset_ctrl.setText("✓  " + tr("msg_reset_controllers_success", self.ui_language))
        self.btn_reset_ctrl.setStyleSheet("""
            QPushButton {
                background: rgba(16, 185, 129, 0.2);
                border: 1px solid rgba(16, 185, 129, 0.4);
                border-radius: 8px;
                padding: 10px 14px;
                font-weight: 700;
                font-size: 12px;
                color: #34d399;
            }
        """)
        QTimer.singleShot(3000, self._restore_reset_button_state)

    def _restore_reset_button_state(self):
        if hasattr(self, "btn_reset_ctrl"):
            self.btn_reset_ctrl.setEnabled(True)
            self.btn_reset_ctrl.setText("🔄  " + tr("btn_reset_controllers", self.ui_language))
            self.btn_reset_ctrl.setStyleSheet("""
                QPushButton {
                    background: rgba(239, 68, 68, 0.15);
                    border: 1px solid rgba(239, 68, 68, 0.35);
                    border-radius: 8px;
                    padding: 10px 14px;
                    font-weight: 700;
                    font-size: 12px;
                    color: #f87171;
                }
                QPushButton:hover {
                    background: rgba(239, 68, 68, 0.28);
                    border-color: #f87171;
                    color: #ffffff;
                }
            """)

    def _open_inputplumber_submenu(self):
        self.stack.setCurrentIndex(3)
        self._refresh_inputplumber_status()

    def _refresh_inputplumber_status(self):
        def _fetch():
            try:
                info = self.backend.call("get_inputplumber_info")
                if not isinstance(info, dict):
                    import inputplumber_utils
                    info = inputplumber_utils.get_inputplumber_info()
                self.inputplumber_info_ready.emit(info)
            except Exception as e:
                print(f"[LeGO Suite Desktop] _refresh_inputplumber_status error: {e}")

        threading.Thread(target=_fetch, daemon=True).start()

    def _apply_inputplumber_status(self, info: dict):
        try:
            active = info.get("serviceActive") or info.get("dbusReady")
            if active:
                self.lbl_ip_status.setText(tr("lbl_ip_status_active", self.ui_language))
                self.lbl_ip_status.setStyleSheet("color: #10b981; font-weight: 700; font-size: 12px;")
            else:
                self.lbl_ip_status.setText(tr("lbl_ip_status_standby", self.ui_language))
                self.lbl_ip_status.setStyleSheet("color: #f59e0b; font-weight: 700; font-size: 12px;")
            
            cur_mode = info.get("currentMode", "default")
            idx = self.cmb_ip_mode.findData(cur_mode)
            if idx >= 0:
                self.cmb_ip_mode.blockSignals(True)
                self.cmb_ip_mode.setCurrentIndex(idx)
                self.cmb_ip_mode.blockSignals(False)

            active_p = info.get("activeProfiles", [])
            self.chk_ip_swap_menu.blockSignals(True)
            self.chk_ip_swap_vol.blockSignals(True)
            self.chk_ip_swap_select_start.blockSignals(True)
            self.chk_ip_swap_guide_qa.blockSignals(True)
            self.chk_ip_swap_menu.setChecked("swap_menu_buttons" in active_p)
            self.chk_ip_swap_vol.setChecked("swap_volume" in active_p)
            self.chk_ip_swap_select_start.setChecked("swap_select_start" in active_p)
            self.chk_ip_swap_guide_qa.setChecked("swap_guide_quickaccess" in active_p)
            self.chk_ip_swap_menu.blockSignals(False)
            self.chk_ip_swap_vol.blockSignals(False)
            self.chk_ip_swap_select_start.blockSignals(False)
            self.chk_ip_swap_guide_qa.blockSignals(False)
        except Exception as e:
            print(f"[LeGO Suite Desktop] _refresh_inputplumber_status error: {e}")

    def _on_ip_profiles_changed(self):
        sender = self.sender()
        if sender == self.chk_ip_swap_menu and self.chk_ip_swap_menu.isChecked():
            self.chk_ip_swap_select_start.blockSignals(True)
            self.chk_ip_swap_guide_qa.blockSignals(True)
            self.chk_ip_swap_select_start.setChecked(False)
            self.chk_ip_swap_guide_qa.setChecked(False)
            self.chk_ip_swap_select_start.blockSignals(False)
            self.chk_ip_swap_guide_qa.blockSignals(False)
        elif sender in (self.chk_ip_swap_select_start, self.chk_ip_swap_guide_qa) and sender.isChecked():
            self.chk_ip_swap_menu.blockSignals(True)
            self.chk_ip_swap_menu.setChecked(False)
            self.chk_ip_swap_menu.blockSignals(False)

        active = []
        if self.chk_ip_swap_menu.isChecked():
            active.append("swap_menu_buttons")
        if self.chk_ip_swap_vol.isChecked():
            active.append("swap_volume")
        if self.chk_ip_swap_select_start.isChecked():
            active.append("swap_select_start")
        if self.chk_ip_swap_guide_qa.isChecked():
            active.append("swap_guide_quickaccess")
        self.settings_cache["inputPlumberActiveProfiles"] = active
        self._mark_saved()

        def _apply():
            res = None
            try:
                res = self.backend.call("set_inputplumber_profiles", active)
            except Exception:
                res = None
            if res is None:
                try:
                    import inputplumber_utils
                    inputplumber_utils.set_active_profiles(active)
                except Exception:
                    pass

        threading.Thread(target=_apply, daemon=True).start()

    def _on_ip_mode_changed(self, idx: int):
        mode = self.cmb_ip_mode.currentData()
        if not mode:
            return
        self.settings_cache["inputPlumberMode"] = mode
        self._mark_saved()

        def _apply():
            res = None
            try:
                res = self.backend.call("set_inputplumber_mode", mode)
            except Exception:
                res = None
            if res is None:
                try:
                    import inputplumber_utils
                    inputplumber_utils.set_controller_mode(mode)
                except Exception:
                    pass

        threading.Thread(target=_apply, daemon=True).start()


    def _build_screen_tab(self) -> QWidget:
        page = QWidget()
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(2, 4, 6, 8)
        vbox.setSpacing(10)

        es = (self.ui_language == "es")

        card_boot, l_boot, self.card_boot_title = self._make_card(tr("card_boot", self.ui_language))

        boot_status_row = QHBoxLayout()
        self.lbl_boot_status_title = QLabel(tr("lbl_boot_status_title", self.ui_language))
        self.lbl_boot_status_title.setProperty("class", "RowLabel")
        self.lbl_boot_status = QLabel("")
        boot_status_row.addWidget(self.lbl_boot_status_title)
        boot_status_row.addStretch()
        boot_status_row.addWidget(self.lbl_boot_status)
        l_boot.addLayout(boot_status_row)

        is_boot_desktop = self._is_system_boot_to_desktop()
        self._update_boot_status_badge(is_boot_desktop)

        self.chk_boot_desktop = QCheckBox(tr("chk_boot_desktop", self.ui_language))
        self.chk_boot_desktop.setChecked(is_boot_desktop)
        self.chk_boot_desktop.toggled.connect(self._on_boot_desktop_toggled)
        l_boot.addWidget(self.chk_boot_desktop)

        self.lbl_boot_desc = QLabel(tr("lbl_boot_desc", self.ui_language))
        self.lbl_boot_desc.setStyleSheet("color: #9ca3af; font-size: 11px;")
        self.lbl_boot_desc.setWordWrap(True)
        l_boot.addWidget(self.lbl_boot_desc)

        vbox.addWidget(card_boot)

        card_rot, l_rot, self.card_sensor_title = self._make_card(tr("card_sensor", self.ui_language))

        status_row = QHBoxLayout()
        self.lbl_s_info = QLabel(tr("lbl_hwdb_status_title", self.ui_language))
        self.lbl_s_info.setProperty("class", "RowLabel")
        self.lbl_hwdb_status = QLabel("Comprobando..." if es else "Checking...")
        status_row.addWidget(self.lbl_s_info)
        status_row.addStretch()
        status_row.addWidget(self.lbl_hwdb_status)
        l_rot.addLayout(status_row)

        self.desc_hwdb_lbl = QLabel(tr("lbl_hwdb_desc", self.ui_language))
        self.desc_hwdb_lbl.setStyleSheet("color: #9ca3af; font-size: 11px;")
        self.desc_hwdb_lbl.setWordWrap(True)
        l_rot.addWidget(self.desc_hwdb_lbl)

        btn_row = QHBoxLayout()
        self.btn_inject_hwdb = QPushButton("Inyectar Sensor (Sudo en Konsole)" if es else "Inject Sensor (Sudo in Konsole)")
        self.btn_inject_hwdb.setProperty("class", "ActionBtn")
        self.btn_inject_hwdb.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_inject_hwdb.clicked.connect(self._inject_hwdb_sensor)
        btn_row.addWidget(self.btn_inject_hwdb)
        l_rot.addLayout(btn_row)

        self.lbl_auto_rotate_hint = QLabel(tr("lbl_auto_rotate_hint", self.ui_language))
        self.lbl_auto_rotate_hint.setStyleSheet("color: #60a5fa; font-weight: 600; font-size: 11px; padding: 4px 0px;")
        self.lbl_auto_rotate_hint.setWordWrap(True)
        l_rot.addWidget(self.lbl_auto_rotate_hint)

        vbox.addWidget(card_rot)
        vbox.addStretch()

        self._check_hwdb_status()
        return page

    def _open_theme_dialog(self):
        dlg = ThemeSettingsDialog(
            self,
            self.ui_bg_color,
            self.ui_content_color,
            self.ui_accent_color,
            self.ui_language,
            self._apply_and_save_theme,
            getattr(self, "dock_mode_enabled", True),
            getattr(self, "ui_content_color_2", DEFAULT_CONTENT_COLOR_2),
            getattr(self, "dock_position", "right"),
        )
        dlg.setStyleSheet(build_dynamic_stylesheet(self.ui_bg_color, self.ui_content_color, self.ui_accent_color, getattr(self, "ui_content_color_2", DEFAULT_CONTENT_COLOR_2)))
        dlg.exec()

    def _apply_and_save_theme(
        self,
        bg_color: str,
        content_color: str,
        accent_color: str = DEFAULT_ACCENT_COLOR,
        lang: str = "es",
        dock_mode: bool = True,
        content_color_2: str = "",
        dock_position: str = None,
    ):
        self.ui_bg_color = bg_color
        self.ui_content_color = content_color
        self.ui_content_color_2 = content_color_2 or _lighten_hex(content_color, 1.15)
        self.ui_accent_color = accent_color
        if hasattr(self, "fan_chart"):
            self.fan_chart.set_accent(accent_color)
        self.ui_language = lang
        self.dock_mode_enabled = bool(dock_mode)
        if dock_position in ("right", "left", "top", "bottom"):
            self.dock_position = dock_position
        self._update_dock_button()
        if hasattr(self, "btn_dock"):
            self.btn_dock.setVisible(self.dock_mode_enabled)
        self.setStyleSheet(build_dynamic_stylesheet(bg_color, content_color, accent_color, self.ui_content_color_2))
        self._theme_saved_at = time.monotonic()
        theme_payload = {
            "bgColor": bg_color,
            "contentColor": content_color,
            "contentColor2": self.ui_content_color_2,
            "accentColor": accent_color,
            "language": lang,
            "dockModeEnabled": self.dock_mode_enabled,
            "dockPosition": getattr(self, "dock_position", "right"),
            "topRightTouchGesture": self.dock_mode_enabled,
        }
        self.backend.call(
            "save_settings",
            {
                "language": lang,
                "desktopTheme": theme_payload,
            },
        )
        if not self.backend.rpc_available:
            try:
                current = {}
                if SETTINGS_FILE.exists():
                    current = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
                    if not isinstance(current, dict):
                        current = {}
                current["language"] = lang
                current["desktopTheme"] = theme_payload
                SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
                tmp = SETTINGS_FILE.with_name(f".{SETTINGS_FILE.name}.{os.getpid()}.tmp")
                tmp.write_text(json.dumps(current, indent=2), encoding="utf-8")
                os.replace(tmp, SETTINGS_FILE)
            except Exception:
                pass
        self._apply_dock_position_now()
        self._update_ui_texts()
        self._mark_saved()


    def _set_skip_taskbar(self, skip: bool):
        """
        Dynamically hides or shows the window icon in KDE Plasma's Task Manager:
        uses KWin D-Bus Scripting natively on Wayland, and X11 EWMH xprop on X11/XWayland.
        """
        try:
            win_id = str(int(self.winId())) if not is_wayland_platform() else ""
            threading.Thread(
                target=set_window_skip_taskbar,
                args=(win_id, bool(skip)),
                daemon=True,
            ).start()
        except Exception:
            pass

    @staticmethod
    def _dock_handle_size(side):
        return (150, 34) if side in ("top", "bottom") else (34, 150)

    def _screen_geo(self):
        screen = QApplication.primaryScreen() or self.screen()
        return screen.availableGeometry() if screen else QRect(0, 0, 1138, 711)

    def _dock_rect(self, side):
        geo = self._screen_geo()
        w, h = self._dock_handle_size(side)
        if side == "left":
            return geo.x(), geo.y() + max(10, (geo.height() - h) // 2), w, h
        if side == "top":
            return geo.x() + max(10, (geo.width() - w) // 2), geo.y(), w, h
        if side == "bottom":
            return geo.x() + max(10, (geo.width() - w) // 2), geo.y() + geo.height() - h, w, h
        return geo.x() + geo.width() - w, geo.y() + max(10, (geo.height() - h) // 2), w, h

    def _expanded_rect(self, side):
        geo = self._screen_geo()
        panel_w = 490
        panel_h = min(720, max(520, geo.height() - 20))
        if side == "left":
            return geo.x() + 4, geo.y() + 10, panel_w, panel_h
        if side == "top":
            x = geo.x() + max(4, (geo.width() - panel_w) // 2)
            return x, geo.y() + 44, panel_w, panel_h
        if side == "bottom":
            x = geo.x() + max(4, (geo.width() - panel_w) // 2)
            return x, geo.y() + geo.height() - panel_h - 44, panel_w, panel_h
        return geo.x() + geo.width() - panel_w - 4, geo.y() + 10, panel_w, panel_h

    def _update_dock_button(self):
        if not hasattr(self, "btn_dock"):
            return
        angles = {"right": 180, "left": 0, "top": 90, "bottom": -90}
        self.btn_dock.set_angle(angles.get(getattr(self, "dock_position", "right"), 180))

    def _apply_dock_position_now(self):
        side = getattr(self, "dock_position", "right")
        self._update_dock_button()
        if hasattr(self, "dock_handle"):
            self.dock_handle.set_side(side)
        if not getattr(self, "is_collapsed", False):
            return
        dock_x, dock_y, w, h = self._dock_rect(side)
        self.setGeometry(dock_x, dock_y, w, h)
        if hasattr(self, "dock_handle"):
            self.dock_handle.setGeometry(0, 0, w, h)
        if is_wayland_platform():
            threading.Thread(
                target=kwin_configure_window,
                kwargs={"x": dock_x, "y": dock_y, "w": w, "h": h, "skip_taskbar": True, "keep_above": True},
                daemon=True,
            ).start()
        else:
            self._set_skip_taskbar(True)

    def collapse_to_dock(self):
        if getattr(self, "is_collapsed", False):
            return
        self.is_collapsed = True

        side = getattr(self, "dock_position", "right")
        handle_w, handle_h = self._dock_handle_size(side)
        dock_x, dock_y, _, _ = self._dock_rect(side)
        cur_geom = self.geometry()

        if hasattr(self, "_anim_dock") and self._anim_dock:
            self._anim_dock.stop()

        self.setMinimumSize(0, 0)
        self.setMaximumSize(16777215, 16777215)

        self._anim_dock = QPropertyAnimation(self, b"geometry")
        self._anim_dock.setDuration(240)
        self._anim_dock.setStartValue(cur_geom)
        self._anim_dock.setEndValue(QRect(dock_x, dock_y, handle_w, handle_h))
        self._anim_dock.setEasingCurve(QEasingCurve.Type.InOutCubic)

        def _on_collapse_done():
            try:
                self._anim_dock.finished.disconnect(_on_collapse_done)
            except Exception:
                pass
            if hasattr(self, "window_frame"):
                self.window_frame.hide()
            if hasattr(self, "dock_handle"):
                self.dock_handle.set_side(side)
                self.dock_handle.setGeometry(0, 0, handle_w, handle_h)
                self.dock_handle.show()
            self.setGeometry(dock_x, dock_y, handle_w, handle_h)
            if is_wayland_platform():
                threading.Thread(
                    target=kwin_configure_window,
                    kwargs={"x": dock_x, "y": dock_y, "w": handle_w, "h": handle_h, "skip_taskbar": True, "keep_above": True},
                    daemon=True,
                ).start()
            else:
                self._set_skip_taskbar(True)
            if hasattr(self, "_telemetry_thread"):
                self._telemetry_thread.ui_visible = False

        self._anim_dock.finished.connect(_on_collapse_done)
        self._anim_dock.start()

    def expand_from_dock(self):
        if not getattr(self, "is_collapsed", False):
            return
        self.is_collapsed = False

        side = getattr(self, "dock_position", "right")
        expanded_x, target_y, panel_w, panel_h = self._expanded_rect(side)

        handle_w, handle_h = self._dock_handle_size(side)
        cur_geom = self.geometry()

        if hasattr(self, "_anim_dock") and self._anim_dock:
            self._anim_dock.stop()

        self._set_skip_taskbar(False)

        if hasattr(self, "dock_handle"):
            self.dock_handle.hide()
        if hasattr(self, "window_frame"):
            self.window_frame.setGeometry(0, 0, panel_w, panel_h)
            self.window_frame.show()

        self.setMinimumSize(0, 0)
        self.setMaximumSize(16777215, 16777215)

        self._anim_dock = QPropertyAnimation(self, b"geometry")
        self._anim_dock.setDuration(240)
        self._anim_dock.setStartValue(cur_geom)
        self._anim_dock.setEndValue(QRect(expanded_x, target_y, panel_w, panel_h))
        self._anim_dock.setEasingCurve(QEasingCurve.Type.OutCubic)

        def _on_expand_done():
            try:
                self._anim_dock.finished.disconnect(_on_expand_done)
            except Exception:
                pass
            self.setGeometry(expanded_x, target_y, panel_w, panel_h)
            if hasattr(self, "window_frame"):
                self.window_frame.setGeometry(0, 0, panel_w, panel_h)
            if is_wayland_platform():
                threading.Thread(
                    target=kwin_configure_window,
                    kwargs={"x": expanded_x, "y": target_y, "w": panel_w, "h": panel_h, "skip_taskbar": False, "keep_above": True},
                    daemon=True,
                ).start()
            self.raise_()
            self.activateWindow()
            if hasattr(self, "_telemetry_thread"):
                self._telemetry_thread.ui_visible = True

        self._anim_dock.finished.connect(_on_expand_done)
        self._anim_dock.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        w = self.width()
        h = self.height()
        if getattr(self, "is_collapsed", False):
            if hasattr(self, "dock_handle"):
                self.dock_handle.setGeometry(0, 0, w, h)
        else:
            if hasattr(self, "window_frame"):
                is_animating = (
                    hasattr(self, "_anim_dock")
                    and self._anim_dock
                    and self._anim_dock.state() == QPropertyAnimation.State.Running
                )
                if not is_animating:
                    self.window_frame.setGeometry(0, 0, w, h)

    def showEvent(self, event):
        super().showEvent(event)
        if not getattr(self, "_initial_pos_set", False):
            self._initial_pos_set = True
            self._position_top_right()
        if hasattr(self, "_telemetry_thread"):
            self._telemetry_thread.ui_visible = not getattr(self, "is_collapsed", False)

    def hideEvent(self, event):
        super().hideEvent(event)
        if hasattr(self, "_telemetry_thread"):
            self._telemetry_thread.ui_visible = False


    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if event.position().y() <= 85:
                if is_wayland_platform():
                    wh = self.windowHandle()
                    if wh is not None and wh.startSystemMove():
                        event.accept()
                        return
                self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton and hasattr(self, "_drag_pos") and self._drag_pos is not None:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def _position_top_right(self):
        screen = QApplication.primaryScreen() or self.screen()
        if not screen:
            return
        geo = screen.availableGeometry()
        panel_w = 490
        panel_h = min(720, max(520, geo.height() - 20))
        target_x = max(0, geo.x() + geo.width() - panel_w - 4)
        target_y = geo.y() + 10
        self.setGeometry(target_x, target_y, panel_w, panel_h)
        if hasattr(self, "window_frame"):
            self.window_frame.setGeometry(0, 0, panel_w, panel_h)
        if is_wayland_platform():
            threading.Thread(
                target=kwin_configure_window,
                kwargs={
                    "x": target_x,
                    "y": target_y,
                    "w": panel_w,
                    "h": panel_h,
                    "keep_above": True,
                },
                daemon=True,
            ).start()

    def toggle_slide_panel(self):
        """
        Reveals the window in the top-right corner with smooth animation,
        or slides it away to hide if already open and visible.
        """
        if self.isVisible() and not self.isMinimized() and self.windowOpacity() > 0.7:
            if getattr(self, "is_collapsed", False):
                self.expand_from_dock()
            else:
                self._slide_out()
        else:
            if getattr(self, "is_collapsed", False):
                self.expand_from_dock()
            else:
                self._slide_in()

    def _slide_in(self):
        if hasattr(self, "_anim_fade") and self._anim_fade:
            self._anim_fade.stop()

        self.is_collapsed = False
        if hasattr(self, "dock_handle"):
            self.dock_handle.hide()
        if hasattr(self, "window_frame"):
            self.window_frame.show()

        self._position_top_right()
        self.refresh_from_backend(force=False)
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.activateWindow()

        self._anim_fade = QPropertyAnimation(self, b"windowOpacity")
        self._anim_fade.setDuration(220)
        self._anim_fade.setStartValue(0.0)
        self._anim_fade.setEndValue(1.0)
        self._anim_fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim_fade.start()

    def _slide_out(self):
        if hasattr(self, "_anim_fade") and self._anim_fade:
            self._anim_fade.stop()

        self._anim_fade = QPropertyAnimation(self, b"windowOpacity")
        self._anim_fade.setDuration(180)
        self._anim_fade.setStartValue(self.windowOpacity())
        self._anim_fade.setEndValue(0.0)
        self._anim_fade.setEasingCurve(QEasingCurve.Type.InCubic)
        self._anim_fade.finished.connect(self._on_slide_out_finished)
        self._anim_fade.start()

    def _on_slide_out_finished(self):
        try:
            self._anim_fade.finished.disconnect(self._on_slide_out_finished)
        except Exception:
            pass
        self.hide()
        self.setWindowOpacity(1.0)


    def _build_tray(self):
        self.tray = QSystemTrayIcon(self)
        if LOGO_ICON_PATH.exists():
            self.tray.setIcon(QIcon(str(LOGO_ICON_PATH)))
        else:
            pix = QPixmap(64, 64)
            pix.fill(QColor("#000000"))
            self.tray.setIcon(QIcon(pix))

        self.tray.setToolTip(f"LeGO Suite v{APP_VERSION}")

        menu = QMenu()
        menu.setStyleSheet(
            """
            QMenu {
                background-color: #181b24;
                color: #f3f4f6;
                border: 1px solid #2e3446;
                padding: 6px;
            }
            QMenu::item {
                padding: 6px 18px;
                border-radius: 4px;
            }
            QMenu::item:selected {
                background-color: #3b82f6;
                color: #ffffff;
            }
            """
        )

        act_toggle = QAction("Abrir / Ocultar LeGO Suite", self)
        act_toggle.triggered.connect(self.toggle_window)
        menu.addAction(act_toggle)
        menu.addSeparator()

        tdp_menu = menu.addMenu("TDP Rápido")
        for w_val in (8, 12, 15, 20, 25, 30):
            act = QAction(f"{w_val} W", self)
            act.triggered.connect(lambda checked=False, v=w_val: self._set_quick_tdp(v))
            tdp_menu.addAction(act)

        bat_menu = menu.addMenu("Límite de Carga de Batería")
        act_bat_off = QAction("Desactivado (100%)", self)
        act_bat_off.triggered.connect(lambda: self._set_quick_charge_limit(False, 80))
        bat_menu.addAction(act_bat_off)
        act_bat_80 = QAction("Limitar al 80%", self)
        act_bat_80.triggered.connect(lambda: self._set_quick_charge_limit(True, 80))
        bat_menu.addAction(act_bat_80)

        menu.addSeparator()

        self.act_autostart = QAction("Iniciar con el Escritorio", self)
        self.act_autostart.setCheckable(True)
        self.act_autostart.setChecked(self._is_autostart_enabled())
        self.act_autostart.triggered.connect(self._toggle_autostart)
        menu.addAction(self.act_autostart)

        menu.addSeparator()
        act_quit = QAction("Salir de LeGO Suite", self)
        act_quit.triggered.connect(self._quit_app)
        menu.addAction(act_quit)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason):
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.toggle_slide_panel()

    def toggle_window(self):
        self.toggle_slide_panel()

    def closeEvent(self, event):
        event.ignore()
        self._slide_out()
        if not self._first_close_notified and self.tray.isVisible():
            self._first_close_notified = True
            self.tray.showMessage(
                "LeGO Suite sigue activo",
                "La aplicación permanece en reposo en el panel de miniaplicaciones de la barra.",
                QSystemTrayIcon.MessageIcon.Information,
                3000,
            )

    def _quit_app(self):
        for t_attr in ("_telemetry_thread", "_controller_thread"):
            t = getattr(self, t_attr, None)
            if t and t.isRunning():
                t.stop()
                t.wait(1200)
        self.tray.hide()
        QApplication.quit()

    def _autostart_path(self) -> Path:
        return get_real_user_home() / ".config" / "autostart" / "lego-suite-desktop.desktop"

    def _is_autostart_enabled(self) -> bool:
        return self._autostart_path().exists()

    def _toggle_autostart(self, enabled: bool):
        p = self._autostart_path()
        if enabled:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(
                f"[Desktop Entry]\n"
                f"Type=Application\n"
                f"Name=LeGO Suite Desktop\n"
                f"Comment=LeGO Suite Tray Companion\n"
                f"Exec=/usr/bin/python3 \"{ Path(__file__).resolve() }\" --tray\n"
                f"Icon={LOGO_ICON_PATH}\n"
                f"Terminal=false\n"
                f"Categories=Utility;HardwareSettings;\n",
                encoding="utf-8",
            )
            if os.geteuid() == 0:
                try:
                    _, uid, gid = get_real_user_info()
                    os.chown(p, uid, gid)
                except Exception:
                    pass
        else:
            if p.exists():
                p.unlink()


    def _switch_tab(self, index: int):
        self.stack.setCurrentIndex(index)
        for idx, btn in enumerate((self.btn_tab_tdp, self.btn_tab_controls, self.btn_tab_screen)):
            btn.setProperty("active", "true" if idx == index else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _setup_file_watcher(self):
        self._fs_watcher = QFileSystemWatcher(self)
        self._fs_sync_debounce = QTimer(self)
        self._fs_sync_debounce.setSingleShot(True)
        self._fs_sync_debounce.setInterval(250)
        self._fs_sync_debounce.timeout.connect(self._check_external_sync)
        self._fs_watcher.directoryChanged.connect(lambda _p: self._fs_sync_debounce.start())
        self._fs_watcher.fileChanged.connect(self._on_watched_file_changed)
        self._refresh_watched_paths()

    def _refresh_watched_paths(self):
        if not hasattr(self, "_fs_watcher"):
            return
        targets = []
        if SETTINGS_DIR.exists():
            targets.append(str(SETTINGS_DIR))
        for f in (SETTINGS_FILE, TDP_FILE):
            if f.exists():
                targets.append(str(f))
        existing = set(self._fs_watcher.files()) | set(self._fs_watcher.directories())
        for t in targets:
            if t not in existing:
                try:
                    self._fs_watcher.addPath(t)
                except Exception:
                    pass

    def _on_watched_file_changed(self, path: str):
        self._refresh_watched_paths()
        self._fs_sync_debounce.start()

    def _check_external_sync(self):
        try:
            mtime = 0.0
            if SETTINGS_FILE.exists():
                mtime = max(mtime, SETTINGS_FILE.stat().st_mtime)
            if TDP_FILE.exists():
                mtime = max(mtime, TDP_FILE.stat().st_mtime)
            if mtime > self._last_mtime:
                self.refresh_from_backend(force=False)
        except Exception:
            pass

    def refresh_from_backend(self, force: bool = False):
        if not force and (
            self.slider_tdp.isSliderDown()
            or self.slider_rgb_brightness.isSliderDown()
            or self.slider_rgb_speed.isSliderDown()
            or self.slider_rgb_hue.isSliderDown()
        ):
            return

        settings = self.backend.call("get_settings")
        if not isinstance(settings, dict):
            try:
                if SETTINGS_FILE.exists():
                    settings = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
                else:
                    settings = {}
            except Exception:
                settings = {}

        if not settings.get("tdpProfiles") and TDP_FILE.exists():
            try:
                settings["tdpProfiles"] = json.loads(TDP_FILE.read_text(encoding="utf-8"))
            except Exception:
                pass

        if not self.power_info:
            pinfo = self.backend.call("get_power_control_info")
            if isinstance(pinfo, dict):
                self.power_info = pinfo

        try:
            mtime = 0.0
            if SETTINGS_FILE.exists():
                mtime = max(mtime, SETTINGS_FILE.stat().st_mtime)
            if TDP_FILE.exists():
                mtime = max(mtime, TDP_FILE.stat().st_mtime)
            if mtime > 0.0:
                self._last_mtime = mtime
        except Exception:
            pass

        self.settings_cache = settings
        self._apply_settings_to_ui(settings)

    def _apply_settings_to_ui(self, s: dict):
        self._updating_ui = True
        try:
            if time.monotonic() - getattr(self, "_theme_saved_at", 0.0) >= 8.0:
                theme = s.get("desktopTheme") or {}
                new_bg = theme.get("bgColor") or DEFAULT_BG_COLOR
                new_ct = theme.get("contentColor") or DEFAULT_CONTENT_COLOR
                new_ct2 = theme.get("contentColor2") or _lighten_hex(new_ct, 1.15)
                new_ac = theme.get("accentColor") or DEFAULT_ACCENT_COLOR
                new_lang = s.get("language") or theme.get("language") or "es"
                new_dock = theme.get("dockModeEnabled", theme.get("topRightTouchGesture", True))
                new_dock_pos = theme.get("dockPosition", getattr(self, "dock_position", "right"))
                self.dock_mode_enabled = bool(new_dock)
                if new_dock_pos in ("right", "left", "top", "bottom") and new_dock_pos != getattr(self, "dock_position", "right"):
                    self.dock_position = new_dock_pos
                    self._apply_dock_position_now()
                if hasattr(self, "btn_dock"):
                    self.btn_dock.setVisible(self.dock_mode_enabled)

                if (new_bg != self.ui_bg_color or new_ct != self.ui_content_color 
                    or new_ct2 != getattr(self, "ui_content_color_2", "")
                    or new_ac != self.ui_accent_color or new_lang != self.ui_language):
                    self.ui_bg_color = new_bg
                    self.ui_content_color = new_ct
                    self.ui_content_color_2 = new_ct2
                    self.ui_accent_color = new_ac
                    self.ui_language = new_lang
                    self.setStyleSheet(build_dynamic_stylesheet(new_bg, new_ct, new_ac, new_ct2))
                    self._update_ui_texts()

            mode_txt = tr("status_decky_rpc" if self.backend.rpc_available else "status_local_sync", self.ui_language)
            self.version_label.setText(f"Version {APP_VERSION} • {mode_txt}")

            current_mode = str(s.get("tdpMode", "custom")).lower()
            if hasattr(self, "tdp_mode_buttons"):
                for m_key, btn in self.tdp_mode_buttons.items():
                    is_active = (m_key == current_mode)
                    col = getattr(self, "tdp_mode_colors", {}).get(m_key, "#3b82f6")
                    if is_active:
                        btn.setStyleSheet(f"background-color: {col}; color: #000000; font-size: 11px; font-weight: 800; padding: 7px 4px; border-radius: 6px; border: none;")
                    else:
                        btn.setStyleSheet("background-color: rgba(255, 255, 255, 0.08); color: #9ca3af; font-size: 11px; font-weight: 600; padding: 7px 4px; border-radius: 6px; border: 1px solid rgba(255,255,255,0.08);")

            if hasattr(self, "custom_tdp_container"):
                is_custom = (current_mode == "custom")
                self.custom_tdp_container.setEnabled(is_custom)
                if is_custom:
                    self.custom_tdp_container.setStyleSheet("")
                else:
                    self.custom_tdp_container.setStyleSheet("QWidget { color: #6b7280; } QSlider::groove:horizontal { background: #1f2937; } QSlider::handle:horizontal { background: #4b5563; } QPushButton { background-color: rgba(255,255,255,0.03); color: #6b7280; border-color: rgba(255,255,255,0.03); }")

            min_tdp = int(s.get("minTdp", 4))
            max_tdp = int(s.get("maxTdp", 40))
            self.slider_min_tdp.setValue(min_tdp)
            self.slider_max_tdp.setValue(max_tdp)
            self.lbl_min_tdp.setText(f"{min_tdp} W")
            self.lbl_max_tdp.setText(f"{max_tdp} W")

            self.slider_tdp.setRange(min_tdp, max_tdp)
            tdp_prof = (s.get("tdpProfiles") or {}).get("default")
            if not tdp_prof and TDP_FILE.exists():
                try:
                    tdp_prof = (json.loads(TDP_FILE.read_text(encoding="utf-8")) or {}).get("default")
                except Exception:
                    pass
            tdp_prof = tdp_prof or {}
            
            if "tdp" in tdp_prof:
                tdp_val = int(tdp_prof["tdp"])
            else:
                tdp_val = self.slider_tdp.value()
            self.slider_tdp.setValue(tdp_val)
            self.lbl_tdp_val.setText(f"{tdp_val} W")

            self.chk_cpu_boost.setChecked(bool(tdp_prof.get("cpuBoost", False)))
            self.chk_smt.setChecked(bool(tdp_prof.get("smt", True)))

            scaling_driver = self.power_info.get("scalingDriver") or "amd-pstate-epp"
            p_controls = (tdp_prof.get("powerControls") or {}).get(scaling_driver) or {}
            gov = p_controls.get("powerGovernor", "powersave")
            epp = p_controls.get("epp", "balance_power")
            if self.cmb_governor.findText(gov) >= 0:
                self.cmb_governor.setCurrentText(gov)
            if self.cmb_epp.findText(epp) >= 0:
                self.cmb_epp.setCurrentText(epp)

            c_enabled = bool(s.get("chargeLimitEnabled", False))
            c_val = 80
            self.chk_charge_limit.setChecked(c_enabled)
            self.chk_charge_limit.setText(tr("chk_charge_limit", self.ui_language))
            if hasattr(self, "_telemetry_thread"):
                self._telemetry_thread.charge_limit_enabled = c_enabled

            fan_enabled = bool(s.get("customFanCurvesEnabled", False))
            self.chk_fan_enabled.setChecked(fan_enabled)
            self.fan_controls_container.setVisible(fan_enabled)
            fan_prof = (s.get("fan") or {}).get("default") or {}
            self.chk_full_fan.setChecked(bool(fan_prof.get("fullFanSpeedEnabled", False)))
            thermal_safety_on = bool(fan_prof.get("thermalSafetyEnabled", False))
            self.chk_thermal_safety.setChecked(thermal_safety_on)
            if hasattr(self, "_telemetry_thread"):
                self._telemetry_thread.thermal_safety_enabled = thermal_safety_on
            for temp in FAN_TEMPS:
                spd = int(fan_prof.get(temp, DEFAULT_FAN_VALUES[temp]))
                spd = max(5, min(115, round(spd / 5) * 5))
                if not self.chk_disable_fan_limits.isChecked() and int(temp) >= 70 and spd < 70:
                    spd = 70
                self.fan_sliders[temp].setValue(spd)
                self.fan_labels[temp].setText(f"{spd}%")
                self.fan_sliders[temp].setEnabled(not self.chk_full_fan.isChecked())

            self.chk_power_led.setChecked(bool(s.get("powerLedEnabled", True)))
            rgb_ctrl = bool(s.get("enableRgbControl", False))
            self.chk_rgb_control.setChecked(rgb_ctrl)
            self.rgb_details_container.setVisible(rgb_ctrl)

            rgb_right = ((s.get("rgb") or {}).get("default") or {}).get("RIGHT") or {}
            led_on = bool(rgb_right.get("enabled", False))
            mode = str(rgb_right.get("mode", "SOLID")).upper()
            brightness = int(rgb_right.get("brightness", 50))
            speed = int(rgb_right.get("speed", 50))
            hue = int(rgb_right.get("hue", 0))

            self.chk_controller_led.setChecked(led_on)
            m_idx = self.cmb_rgb_mode.findData(mode)
            if m_idx >= 0:
                self.cmb_rgb_mode.setCurrentIndex(m_idx)
            self.slider_rgb_brightness.setValue(brightness)
            self.lbl_rgb_brightness.setText(f"{brightness}%")
            self.slider_rgb_speed.setValue(speed)
            self.lbl_rgb_speed.setText(f"{speed}%")
            self.slider_rgb_hue.setValue(hue)
            self.lbl_rgb_hue.setText(f"{hue}°")

            if hasattr(self, "chk_sync_slider_color"):
                self.chk_sync_slider_color.blockSignals(True)
                self.chk_sync_slider_color.setChecked(False)
                self.chk_sync_slider_color.blockSignals(False)

            self.speed_widget.setVisible(led_on and mode != "SOLID")
            self.hue_widget.setVisible(led_on and mode not in ("DYNAMIC", "SPIRAL"))
            self.stick_preview.setVisible(led_on)
            self.stick_preview.set_rgb_state(led_on, mode, hue, brightness, speed)

            if rgb_ctrl and led_on and not getattr(self, "_rgb_restore_done", False):
                self._rgb_restore_done = True
                threading.Thread(
                    target=self.backend.call,
                    args=("sync_rgb_settings", "default"),
                    daemon=True,
                ).start()

            remap_on = bool(s.get("controllerRemappingEnabled", False))
            self.chk_remap_enabled.setChecked(remap_on)
            ctrl_prof = (s.get("controller") or {}).get("default") or {}
            self.chk_touchpad.setChecked(bool(ctrl_prof.get("TOUCHPAD", True)))
            guide_shortcut_on = bool(ctrl_prof.get("GUIDE_SHORTCUT", True))
            self.chk_guide_shortcut.setChecked(guide_shortcut_on)
            if hasattr(self, "_controller_thread"):
                self._controller_thread.enabled = guide_shortcut_on
            rumble_val = str(ctrl_prof.get("RUMBLE", "MEDIUM")).upper()
            idx_rumble = self.cmb_rumble.findData(rumble_val)
            if idx_rumble >= 0:
                self.cmb_rumble.setCurrentIndex(idx_rumble)
            for btn_code, cmb in self.remap_combos.items():
                act_val = ctrl_prof.get(btn_code, "DISABLED")
                idx = cmb.findData(act_val)
                if idx >= 0:
                    cmb.setCurrentIndex(idx)
                cmb.setEnabled(remap_on)

            ip_mode = s.get("inputPlumberMode")
            if not ip_mode:
                try:
                    import inputplumber_utils
                    ip_mode = inputplumber_utils.get_current_mode()
                except Exception:
                    ip_mode = "default"
            if ip_mode and hasattr(self, "cmb_ip_mode"):
                idx_m = self.cmb_ip_mode.findData(ip_mode)
                if idx_m >= 0:
                    self.cmb_ip_mode.blockSignals(True)
                    self.cmb_ip_mode.setCurrentIndex(idx_m)
                    self.cmb_ip_mode.blockSignals(False)

            active_p = s.get("inputPlumberActiveProfiles")
            if active_p is None:
                try:
                    import inputplumber_utils
                    active_p = inputplumber_utils.get_active_profiles()
                except Exception:
                    active_p = []
            if hasattr(self, "chk_ip_swap_menu"):
                self.chk_ip_swap_menu.blockSignals(True)
                self.chk_ip_swap_menu.setChecked("swap_menu_buttons" in active_p)
                self.chk_ip_swap_menu.blockSignals(False)
            if hasattr(self, "chk_ip_swap_select_start"):
                self.chk_ip_swap_select_start.blockSignals(True)
                self.chk_ip_swap_select_start.setChecked("swap_select_start" in active_p)
                self.chk_ip_swap_select_start.blockSignals(False)
            if hasattr(self, "chk_ip_swap_guide_qa"):
                self.chk_ip_swap_guide_qa.blockSignals(True)
                self.chk_ip_swap_guide_qa.setChecked("swap_guide_quickaccess" in active_p)
                self.chk_ip_swap_guide_qa.blockSignals(False)
            if hasattr(self, "chk_ip_swap_vol"):
                self.chk_ip_swap_vol.blockSignals(True)
                self.chk_ip_swap_vol.setChecked("swap_volume" in active_p)
                self.chk_ip_swap_vol.blockSignals(False)

            if (ip_mode and ip_mode != "default") or active_p:
                def _restore_ip_standalone():
                    try:
                        if self.backend.probe_rpc(timeout=0.4):
                            return
                    except Exception:
                        pass
                    try:
                        import inputplumber_utils
                        if inputplumber_utils.is_service_active():
                            inputplumber_utils.ensure_saved_state_applied()
                    except Exception:
                        pass
                threading.Thread(target=_restore_ip_standalone, daemon=True).start()

            if hasattr(self, "chk_boot_desktop"):
                actual_boot_desktop = self._is_system_boot_to_desktop()
                self.chk_boot_desktop.blockSignals(True)
                self.chk_boot_desktop.setChecked(actual_boot_desktop)
                self.chk_boot_desktop.blockSignals(False)
                self._update_boot_status_badge(actual_boot_desktop)

            charge_disp = c_val if c_enabled else 100
            self.tray.setToolTip(
                tr("tray_tooltip", self.ui_language).format(tdp=tdp_val, charge=charge_disp)
            )
        finally:
            self._updating_ui = False

    def _apply_telemetry_payload(self, payload: dict):
        try:
            temps = payload.get("temps")
            if not isinstance(temps, dict):
                return
            is_full_fan = hasattr(self, "chk_full_fan") and self.chk_full_fan.isChecked()
            cpu_t = temps.get("cpu")
            gpu_t = temps.get("gpu")
            rpm_v = temps.get("rpm")

            if is_full_fan and (rpm_v is None or int(rpm_v) < 6000):
                rpm_v = 6500

            is_thermal_safety = hasattr(self, "chk_thermal_safety") and self.chk_thermal_safety.isChecked()
            temp_candidates = [float(t) for t in (cpu_t, gpu_t) if t is not None]
            if is_thermal_safety and not is_full_fan and temp_candidates:
                t_max = max(temp_candidates)
                if t_max > 80.0 and not getattr(self, "_thermal_safety_active", False):
                    self._thermal_safety_active = True
                    threading.Thread(target=self._set_thermal_safety_full_fan, args=(True,), daemon=True).start()
                elif t_max <= 75.0 and getattr(self, "_thermal_safety_active", False):
                    self._thermal_safety_active = False
                    threading.Thread(target=self._set_thermal_safety_full_fan, args=(False,), daemon=True).start()

            if cpu_t is not None and hasattr(self, "lbl_cpu_temp_val"):
                t_val = float(cpu_t)
                color = "#38bdf8" if t_val < 60 else ("#facc15" if t_val < 75 else "#ef4444")
                bg_color = "rgba(56, 189, 248, 0.12)" if t_val < 60 else ("rgba(250, 204, 21, 0.12)" if t_val < 75 else "rgba(239, 68, 68, 0.15)")
                self.lbl_cpu_temp_val.setStyleSheet(f"color: {color}; font-weight: 800; font-size: 12px; background: {bg_color}; padding: 2px 6px; border-radius: 5px;")
                self.lbl_cpu_temp_val.setText(f"{t_val:.1f} °C")

            if gpu_t is not None and hasattr(self, "lbl_gpu_temp_val"):
                t_val = float(gpu_t)
                color = "#38bdf8" if t_val < 60 else ("#facc15" if t_val < 75 else "#ef4444")
                bg_color = "rgba(56, 189, 248, 0.12)" if t_val < 60 else ("rgba(250, 204, 21, 0.12)" if t_val < 75 else "rgba(239, 68, 68, 0.15)")
                self.lbl_gpu_temp_val.setStyleSheet(f"color: {color}; font-weight: 800; font-size: 12px; background: {bg_color}; padding: 2px 6px; border-radius: 5px;")
                self.lbl_gpu_temp_val.setText(f"{t_val:.1f} °C")

            if rpm_v is not None:
                val_rpm = int(rpm_v)
                if hasattr(self, "fan_anim_widget"):
                    self.fan_anim_widget.set_rpm(val_rpm)
                if hasattr(self, "lbl_fan_rpm_val"):
                    color = "#38bdf8" if val_rpm < 4000 else ("#facc15" if val_rpm < 5500 else "#ef4444")
                    bg_color = "rgba(56, 189, 248, 0.12)" if val_rpm < 4000 else ("rgba(250, 204, 21, 0.12)" if val_rpm < 5500 else "rgba(239, 68, 68, 0.15)")
                    self.lbl_fan_rpm_val.setStyleSheet(f"color: {color}; font-weight: 800; font-size: 12px; background: {bg_color}; padding: 2px 6px; border-radius: 5px;")
                    self.lbl_fan_rpm_val.setText(f"{val_rpm} RPM")

            cpu_pct = payload.get("cpu_pct")
            gpu_pct = payload.get("gpu_pct")
            ram_pct = payload.get("ram_pct")
            for attr, val in (("lbl_cpu_usage_val", cpu_pct), ("lbl_gpu_usage_val", gpu_pct), ("lbl_ram_usage_val", ram_pct)):
                if val is not None and hasattr(self, attr):
                    lbl = getattr(self, attr)
                    color = "#38bdf8" if val < 60 else ("#facc15" if val < 85 else "#ef4444")
                    bg_color = "rgba(56, 189, 248, 0.12)" if val < 60 else ("rgba(250, 204, 21, 0.12)" if val < 85 else "rgba(239, 68, 68, 0.15)")
                    lbl.setStyleSheet(f"color: {color}; font-weight: 800; font-size: 12px; background: {bg_color}; padding: 2px 6px; border-radius: 5px;")
                    lbl.setText(f"{val:.0f}%")
        except Exception:
            pass


    def _on_tdp_mode_selected(self, mode: str):
        if self._updating_ui:
            return
        res = self.backend.call("set_tdp_mode", mode)
        if not res and os.geteuid() != 0:
            try:
                import subprocess
                py_mod = str(PROJECT_ROOT / "py_modules")
                proj_root = str(PROJECT_ROOT)
                cmd = (
                    f"import sys, types; sys.path.insert(0, {py_mod!r}); sys.path.insert(0, {proj_root!r}); "
                    f"dp = types.ModuleType('decky_plugin'); dp.logger = type('L', (), {{'info': lambda *a, **k: None, 'error': lambda *a, **k: None, 'warning': lambda *a, **k: None}})(); sys.modules['decky_plugin'] = dp; "
                    f"import legion_space; from devices import lenovo; "
                    f"legion_space.set_tdp_mode({mode!r}); "
                    f"pp_map = {{'quiet': 'low-power', 'balanced': 'balanced', 'performance': 'performance', 'custom': 'custom'}}; "
                    f"lenovo.set_platform_profile(pp_map.get({mode!r}, 'custom'))"
                )
                subprocess.run(["pkexec", sys.executable, "-c", cmd], check=False)
            except Exception as e:
                print(f"[LeGO Suite Desktop] pkexec set_tdp_mode error: {e}")
        if hasattr(self, "tdp_mode_buttons"):
            for m_key, btn in self.tdp_mode_buttons.items():
                is_active = (m_key == mode)
                col = getattr(self, "tdp_mode_colors", {}).get(m_key, "#3b82f6")
                if is_active:
                    btn.setStyleSheet(f"background-color: {col}; color: #000000; font-size: 11px; font-weight: 800; padding: 7px 4px; border-radius: 6px; border: none;")
                else:
                    btn.setStyleSheet("background-color: rgba(255, 255, 255, 0.08); color: #9ca3af; font-size: 11px; font-weight: 600; padding: 7px 4px; border-radius: 6px; border: 1px solid rgba(255,255,255,0.08);")
        if hasattr(self, "custom_tdp_container"):
            is_custom = (mode == "custom")
            self.custom_tdp_container.setEnabled(is_custom)
            if is_custom:
                self.custom_tdp_container.setStyleSheet("")
            else:
                self.custom_tdp_container.setStyleSheet("QWidget { color: #6b7280; } QSlider::groove:horizontal { background: #1f2937; } QSlider::handle:horizontal { background: #4b5563; } QPushButton { background-color: rgba(255,255,255,0.03); color: #6b7280; border-color: rgba(255,255,255,0.03); }")
        self._mark_saved()

    def _write_tdp_file_direct(self, watts: int):
        """Escribe directamente en tdp.json bajo 'default' solo si no hay RPC activo."""
        if self.backend.rpc_available:
            return
        try:
            tdp_data = {}
            if TDP_FILE.exists():
                try:
                    tdp_data = json.loads(TDP_FILE.read_text(encoding="utf-8")) or {}
                except Exception:
                    tdp_data = {}
            if not isinstance(tdp_data, dict):
                tdp_data = {}
            default_prof = tdp_data.setdefault("default", {})
            default_prof["tdp"] = watts
            TDP_FILE.parent.mkdir(parents=True, exist_ok=True)
            tmp = TDP_FILE.with_name(f".{TDP_FILE.name}.{os.getpid()}.tmp")
            tmp.write_text(json.dumps(tdp_data, indent=4), encoding="utf-8")
            os.replace(tmp, TDP_FILE)
        except Exception as e:
            print(f"[LeGO Suite Desktop] Error writing tdp.json directly: {e}")

    def _on_tdp_slider_preview(self, val: int):
        self.lbl_tdp_val.setText(f"{val} W")

    def _on_tdp_slider_commit(self):
        if self._updating_ui:
            return
        val = self.slider_tdp.value()
        self.lbl_tdp_val.setText(f"{val} W")
        self._write_tdp_file_direct(val)
        self.backend.call("persist_tdp", val, "default")
        self._mark_saved()

    def _set_quick_tdp(self, watts: int):
        self.slider_tdp.setValue(watts)
        self.lbl_tdp_val.setText(f"{watts} W")
        self._write_tdp_file_direct(watts)
        self.backend.call("persist_tdp", watts, "default")
        self._mark_saved()

    def _on_cpu_boost_toggled(self, checked: bool):
        if self._updating_ui:
            return
        self.backend.call("persist_cpu_boost", checked, "default")
        self._mark_saved()

    def _on_smt_toggled(self, checked: bool):
        if self._updating_ui:
            return
        self.backend.call("persist_smt", checked, "default")
        self._mark_saved()

    def _on_governor_changed(self, gov: str):
        if self._updating_ui or not gov:
            return
        driver = self.power_info.get("scalingDriver") or "amd-pstate-epp"
        self.backend.call(
            "set_power_governor",
            {"scalingDriver": driver, "powerGovernor": gov},
            "default",
        )
        self._mark_saved()

    def _on_epp_changed(self, epp: str):
        if self._updating_ui or not epp:
            return
        driver = self.power_info.get("scalingDriver") or "amd-pstate-epp"
        self.backend.call(
            "set_epp",
            {"scalingDriver": driver, "epp": epp},
            "default",
        )
        self._mark_saved()

    def _on_tdp_range_commit(self):
        if self._updating_ui:
            return
        min_v = self.slider_min_tdp.value()
        max_v = self.slider_max_tdp.value()
        self.backend.call("set_setting", "minTdp", min_v)
        self.backend.call("set_setting", "maxTdp", max_v)
        self.slider_tdp.setRange(min_v, max_v)
        self._mark_saved()


    def _on_charge_limit_toggled(self, checked: bool):
        if self._updating_ui:
            return
        if hasattr(self, "_telemetry_thread"):
            self._telemetry_thread.charge_limit_enabled = bool(checked)
        self.chk_charge_limit.setText(tr("chk_charge_limit", self.ui_language))
        self.backend.call("set_charge_limit", checked, 80)
        self._mark_saved()

    def _set_quick_charge_limit(self, enabled: bool, pct: int):
        self.backend.call("set_charge_limit", enabled, pct)
        self.refresh_from_backend(force=True)


    def _on_fan_enabled_toggled(self, checked: bool):
        if self._updating_ui:
            return
        self.fan_controls_container.setVisible(checked)
        if not checked:
            self.backend.call("disable_fan_profiles", True)
        else:
            self._on_fan_curve_commit()
        self._mark_saved()

    def _on_full_fan_toggled(self, checked: bool):
        for sl in self.fan_sliders.values():
            sl.setEnabled(not checked)
        if self._updating_ui:
            return
        self._on_fan_curve_commit()

    def _on_thermal_safety_toggled(self, checked: bool):
        if self._updating_ui:
            return
        if hasattr(self, "_telemetry_thread"):
            self._telemetry_thread.thermal_safety_enabled = bool(checked)
        if not checked and getattr(self, "_thermal_safety_active", False):
            self._thermal_safety_active = False
            threading.Thread(target=self._set_thermal_safety_full_fan, args=(False,), daemon=True).start()
        self._on_fan_curve_commit()

    def _set_thermal_safety_full_fan(self, enable: bool):
        try:
            import legion_space
            legion_space.set_full_fan_speed(enable)
            if not enable and hasattr(self, "chk_fan_enabled") and self.chk_fan_enabled.isChecked():
                default_fan = dict((self.settings_cache.get("fan") or {}).get("default") or {})
                for temp, sl in self.fan_sliders.items():
                    default_fan[temp] = sl.value()
                legion_space.set_active_fan_curve(default_fan)
        except Exception as e:
            print(f"[LeGO Suite Desktop] thermal safety error: {e}")

    def _on_disable_fan_limits_toggled(self, checked: bool):
        if self._updating_ui:
            return
        if not checked:
            changed = False
            for temp in ("70", "80", "90", "100"):
                sl = self.fan_sliders.get(temp)
                if sl and sl.value() < 70:
                    sl.blockSignals(True)
                    sl.setValue(70)
                    sl.blockSignals(False)
                    self.fan_labels[temp].setText("70%")
                    changed = True
            if changed:
                self._on_fan_curve_commit()

    def _on_fan_point_preview(self, temp: str, val: int):
        snapped = max(5, min(115, round(val / 5) * 5))
        if hasattr(self, "chk_disable_fan_limits") and not self.chk_disable_fan_limits.isChecked():
            if int(temp) >= 70 and snapped < 70:
                snapped = 70
        if snapped != val:
            sl = self.fan_sliders[temp]
            sl.blockSignals(True)
            sl.setValue(snapped)
            sl.blockSignals(False)
        self.fan_labels[temp].setText(f"{snapped}%")

    def _on_fan_curve_commit(self):
        if self._updating_ui:
            return
        default_fan = dict((self.settings_cache.get("fan") or {}).get("default") or {})
        for temp, sl in self.fan_sliders.items():
            default_fan[temp] = sl.value()
        default_fan["fullFanSpeedEnabled"] = self.chk_full_fan.isChecked()
        default_fan["thermalSafetyEnabled"] = self.chk_thermal_safety.isChecked()

        fan_info = {
            "fanProfiles": {"default": default_fan},
            "fanPerGameProfilesEnabled": False,
            "customFanCurvesEnabled": self.chk_fan_enabled.isChecked(),
        }
        res = self.backend.call("save_fan_settings", fan_info, "default")
        if not res and os.geteuid() != 0:
            try:
                import subprocess
                py_mod = str(PROJECT_ROOT / "py_modules")
                proj_root = str(PROJECT_ROOT)
                full_fan = bool(default_fan.get("fullFanSpeedEnabled", False))
                custom_fan = bool(fan_info.get("customFanCurvesEnabled", False))
                cmd = (
                    f"import sys, types; sys.path.insert(0, {py_mod!r}); sys.path.insert(0, {proj_root!r}); "
                    f"dp = types.ModuleType('decky_plugin'); dp.logger = type('L', (), {{'info': lambda *a, **k: None, 'error': lambda *a, **k: None, 'warning': lambda *a, **k: None}})(); sys.modules['decky_plugin'] = dp; "
                    f"import legion_space; "
                    f"legion_space.set_full_fan_speed({full_fan!r}); "
                    + (f"legion_space.set_active_fan_curve({default_fan!r}); " if custom_fan and not full_fan else "")
                )
                subprocess.run(["pkexec", sys.executable, "-c", cmd], check=False)
            except Exception as e:
                print(f"[LeGO Suite Desktop] pkexec save_fan_settings error: {e}")
        self._mark_saved()


    def _on_power_led_toggled(self, checked: bool):
        if self._updating_ui:
            return
        self.backend.call("set_power_led", checked)
        self._mark_saved()

    def _on_rgb_control_toggled(self, checked: bool):
        if self._updating_ui:
            return
        self.rgb_details_container.setVisible(checked)
        self._on_rgb_param_changed()

    def _on_controller_led_toggled(self, checked: bool):
        if self._updating_ui:
            return
        self._on_rgb_param_changed()

    def _on_sync_slider_color_toggled(self, checked: bool):
        if self._updating_ui:
            return
        if checked:
            hue = self.slider_rgb_hue.value()
            r_f, g_f, b_f = colorsys.hls_to_rgb(hue / 360.0, 0.5, 1.0)
            hex_accent = f"#{int(round(r_f * 255)):02x}{int(round(g_f * 255)):02x}{int(round(b_f * 255)):02x}"
            self._apply_and_save_theme(
                self.ui_bg_color,
                self.ui_content_color,
                hex_accent,
                self.ui_language,
                self.dock_mode_enabled,
                getattr(self, "ui_content_color_2", DEFAULT_CONTENT_COLOR_2),
            )
        self._mark_saved()

    def _on_rgb_slider_preview(self):
        led_on = self.chk_controller_led.isChecked()
        mode = self.cmb_rgb_mode.currentData() or "SOLID"
        b = self.slider_rgb_brightness.value()
        sp = self.slider_rgb_speed.value()
        hue = self.slider_rgb_hue.value()

        self.lbl_rgb_brightness.setText(f"{b}%")
        self.lbl_rgb_speed.setText(f"{sp}%")
        self.lbl_rgb_hue.setText(f"{hue}°")
        self.stick_preview.set_rgb_state(led_on, mode, hue, b, sp)

        if hasattr(self, "chk_sync_slider_color") and self.chk_sync_slider_color.isChecked():
            r_f, g_f, b_f = colorsys.hls_to_rgb(hue / 360.0, 0.5, 1.0)
            hex_accent = f"#{int(round(r_f * 255)):02x}{int(round(g_f * 255)):02x}{int(round(b_f * 255)):02x}"
            self.ui_accent_color = hex_accent
            self.setStyleSheet(build_dynamic_stylesheet(self.ui_bg_color, self.ui_content_color, hex_accent, getattr(self, "ui_content_color_2", DEFAULT_CONTENT_COLOR_2)))

    def _on_rgb_param_changed(self):
        if self._updating_ui:
            return
        led_on = self.chk_controller_led.isChecked()
        mode = self.cmb_rgb_mode.currentData() or "SOLID"
        b = self.slider_rgb_brightness.value()
        sp = self.slider_rgb_speed.value()
        hue = self.slider_rgb_hue.value()

        self.speed_widget.setVisible(led_on and mode != "SOLID")
        self.hue_widget.setVisible(led_on and mode not in ("DYNAMIC", "SPIRAL"))
        self.stick_preview.setVisible(led_on)
        self.stick_preview.set_rgb_state(led_on, mode, hue, b, sp)

        r_f, g_f, b_f = colorsys.hls_to_rgb(hue / 360.0, 0.5, 1.0)
        r_i, g_i, b_i = int(round(r_f * 255)), int(round(g_f * 255)), int(round(b_f * 255))
        hex_accent = f"#{r_i:02x}{g_i:02x}{b_i:02x}"

        if hasattr(self, "chk_sync_slider_color") and self.chk_sync_slider_color.isChecked():
            self._apply_and_save_theme(
                self.ui_bg_color,
                self.ui_content_color,
                hex_accent,
                self.ui_language,
                self.dock_mode_enabled,
                getattr(self, "ui_content_color_2", DEFAULT_CONTENT_COLOR_2),
            )

        light_cfg = {
            "enabled": led_on,
            "mode": mode,
            "brightness": b,
            "speed": sp,
            "hue": hue,
            "red": r_i,
            "green": g_i,
            "blue": b_i,
        }
        rgb_profiles = {
            "default": {
                "LEFT": dict(light_cfg),
                "RIGHT": dict(light_cfg),
            }
        }
        payload = {
            "currentGameId": "default",
            "rgbProfiles": rgb_profiles,
            "enableRgbControl": self.chk_rgb_control.isChecked(),
        }
        self.backend.call("save_rgb_settings", payload)
        self._mark_saved()


    def _on_rumble_changed(self, index: int):
        if self._updating_ui:
            return
        intensity = self.cmb_rumble.currentData() or "MEDIUM"
        self.backend.call("set_rumble_intensity", intensity)
        self._on_remap_changed()

    def _on_touchpad_toggled(self, checked: bool):
        if self._updating_ui:
            return
        self.backend.call("set_touchpad", checked)
        self._on_remap_changed()

    def _on_guide_shortcut_toggled(self, checked: bool):
        if hasattr(self, "_controller_thread"):
            self._controller_thread.enabled = checked
        if not self._updating_ui:
            self._on_remap_changed()

    def _on_single_button_remap(self, btn_code: str):
        if self._updating_ui:
            return
        act_code = self.remap_combos[btn_code].currentData() or "DISABLED"
        self.backend.call("remap_button", btn_code, act_code)
        self._on_remap_changed()

    def _on_remap_changed(self):
        if self._updating_ui:
            return
        remap_on = self.chk_remap_enabled.isChecked()
        for cmb in self.remap_combos.values():
            cmb.setEnabled(remap_on)

        existing_ctrl = (self.settings_cache.get("controller") or {}).get("default") or {}
        prof = {
            "TOUCHPAD": self.chk_touchpad.isChecked(),
            "GUIDE_SHORTCUT": self.chk_guide_shortcut.isChecked() if hasattr(self, "chk_guide_shortcut") else True,
            "RUMBLE": self.cmb_rumble.currentData() or "MEDIUM",
            "LEFT_GYRO": existing_ctrl.get("LEFT_GYRO", "DISABLED"),
            "RIGHT_GYRO": existing_ctrl.get("RIGHT_GYRO", "DISABLED"),
        }
        for btn_code, cmb in self.remap_combos.items():
            prof[btn_code] = cmb.currentData() or "DISABLED"

        controller_payload = {
            "controllerProfiles": {"default": prof},
            "perGameProfilesEnabled": False,
            "controllerRemappingEnabled": remap_on,
        }
        self.backend.call("save_controller_settings", controller_payload, "default")
        self._mark_saved()

    def _mark_saved(self):
        try:
            mtime = 0.0
            if SETTINGS_FILE.exists():
                mtime = max(mtime, SETTINGS_FILE.stat().st_mtime)
            if TDP_FILE.exists():
                mtime = max(mtime, TDP_FILE.stat().st_mtime)
            if mtime > 0.0:
                self._last_mtime = mtime
        except Exception:
            pass



def ensure_single_instance(show_callback):
    try:
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", SINGLE_INSTANCE_PORT))
        server.listen(2)
        server.setblocking(False)
    except OSError:
        try:
            with socket.create_connection(("127.0.0.1", SINGLE_INSTANCE_PORT), timeout=1.0) as c:
                c.sendall(b"SHOW\n")
        except Exception:
            pass
        os._exit(0)

    timer = QTimer()
    timer.setInterval(300)

    def _poll():
        try:
            conn, _ = server.accept()
            conn.close()
            show_callback()
        except BlockingIOError:
            pass
        except Exception:
            pass

    timer.timeout.connect(_poll)
    timer.start()
    return server, timer


def main():
    backend = BackendClient()
    if os.geteuid() != 0 and "--no-elevate" not in sys.argv:
        # Si el servidor RPC de Decky ya responde con privilegios, no necesitamos elevar toda la GUI como root.
        if not backend.probe_rpc(timeout=0.5):
            try:
                env_args = []
                for var in (
                    "DISPLAY",
                    "XAUTHORITY",
                    "WAYLAND_DISPLAY",
                    "XDG_RUNTIME_DIR",
                    "DBUS_SESSION_BUS_ADDRESS",
                    "QT_QPA_PLATFORM",
                ):
                    val = os.environ.get(var)
                    if val:
                        env_args.append(f"{var}={val}")
                cmd = ["pkexec", "env", *env_args, sys.executable, os.path.abspath(__file__), *sys.argv[1:], "--no-elevate"]
                os.execvp("pkexec", cmd)
            except Exception as e:
                print(f"[LeGO Suite Desktop] pkexec elevation warning: {e}")

    app = QApplication(sys.argv)
    app.setApplicationName("LeGO Suite")
    app.setApplicationVersion(APP_VERSION)
    app.setDesktopFileName("lego-suite-desktop")
    app.setQuitOnLastWindowClosed(False)

    win = LeGOSuiteMainWindow(backend)

    _srv, _tmr = ensure_single_instance(win._slide_in)

    if "--tray" not in sys.argv:
        win._slide_in()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()

# Si no existe Dios ¿Cómo explicas lo maravilloso que eres?
