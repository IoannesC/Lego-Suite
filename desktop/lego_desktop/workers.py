# -*- coding: utf-8 -*-
"""Background workers for controller shortcuts and non-blocking hardware telemetry."""

import glob
import time

from PyQt6.QtCore import QThread, pyqtSignal

from .backend_client import BackendClient


class ControllerShortcutThread(QThread):
    shortcut_triggered = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._running = True
        self.enabled = True

    def stop(self):
        self._running = False

    def run(self):
        try:
            import evdev
            import select
        except ImportError:
            return

        last_trigger_time = 0.0

        while self._running:
            devices = {}
            try:
                for path in evdev.list_devices():
                    try:
                        d = evdev.InputDevice(path)
                        caps = d.capabilities()
                        key_caps = caps.get(evdev.ecodes.EV_KEY, [])
                        if evdev.ecodes.BTN_MODE in key_caps:
                            devices[d.fd] = d
                    except Exception:
                        pass
            except Exception:
                pass

            if not devices:
                self.msleep(1500)
                continue

            while self._running:
                try:
                    r, _, _ = select.select(list(devices.keys()), [], [], 1.0)
                    if not r:
                        break

                    for fd in r:
                        dev = devices.get(fd)
                        if not dev:
                            continue
                        try:
                            for ev in dev.read():
                                if ev.type == evdev.ecodes.EV_KEY and ev.value == 1:
                                    if ev.code == evdev.ecodes.BTN_MODE:
                                        now = time.time()
                                        if self.enabled and (now - last_trigger_time > 0.4):
                                            last_trigger_time = now
                                            self.shortcut_triggered.emit()
                        except (OSError, IOError):
                            try:
                                dev.close()
                            except Exception:
                                pass
                            devices.pop(fd, None)
                            break
                except Exception:
                    break

            for dev in devices.values():
                try:
                    dev.close()
                except Exception:
                    pass


class TelemetryMonitorThread(QThread):
    """
    Polls temperatures, fan RPM, and CPU/GPU/RAM usage off the UI thread,
    adjusting poll frequency when the main window is collapsed/hidden, and
    periodically re-enforcing the battery charge limit when enabled.
    """

    telemetry_ready = pyqtSignal(dict)

    def __init__(self, backend: BackendClient, parent=None):
        super().__init__(parent)
        self.backend = backend
        self._running = True
        self.ui_visible = True
        self.thermal_safety_enabled = False
        self.charge_limit_enabled = False
        self._prev_cpu_times = None
        self._last_charge_enforce = 0.0
        self._last_ip_enforce = 0.0

    def stop(self):
        self._running = False

    def _read_system_resources(self):
        cpu_pct = None
        gpu_pct = None
        ram_pct = None
        try:
            with open("/proc/stat", "r", encoding="utf-8") as f:
                parts = f.readline().split()
                if len(parts) >= 5 and parts[0] == "cpu":
                    vals = [int(x) for x in parts[1:8]]
                    idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
                    total = sum(vals)
                    prev = self._prev_cpu_times
                    self._prev_cpu_times = (idle, total)
                    if prev is not None:
                        d_total = total - prev[1]
                        d_idle = idle - prev[0]
                        if d_total > 0:
                            cpu_pct = max(0.0, min(100.0, 100.0 * (d_total - d_idle) / d_total))
        except Exception:
            pass

        try:
            for p in glob.glob("/sys/class/drm/card*/device/gpu_busy_percent"):
                with open(p, "r", encoding="utf-8") as f:
                    gpu_pct = float(f.read().strip())
                    break
        except Exception:
            pass

        try:
            mem_total = None
            mem_avail = None
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        mem_total = int(line.split()[1])
                    elif line.startswith("MemAvailable:"):
                        mem_avail = int(line.split()[1])
                    if mem_total is not None and mem_avail is not None:
                        break
            if mem_total and mem_avail is not None:
                ram_pct = max(0.0, min(100.0, 100.0 * (mem_total - mem_avail) / mem_total))
        except Exception:
            pass

        return cpu_pct, gpu_pct, ram_pct

    def run(self):
        while self._running:
            now = time.monotonic()

            if self.charge_limit_enabled and (now - self._last_charge_enforce >= 10.0):
                self._last_charge_enforce = now
                try:
                    self.backend.call("set_charge_limit", True, 80)
                except Exception:
                    pass

            if not self.backend.rpc_available and (now - self._last_ip_enforce >= 4.0):
                self._last_ip_enforce = now
                try:
                    import inputplumber_utils
                    if inputplumber_utils.is_service_active():
                        inputplumber_utils.ensure_saved_state_applied()
                except Exception:
                    pass

            if self.ui_visible or self.thermal_safety_enabled:
                try:
                    temps = self.backend.call("get_temperatures")
                    if isinstance(temps, dict):
                        cpu_pct, gpu_pct, ram_pct = (
                            self._read_system_resources() if self.ui_visible else (None, None, None)
                        )
                        payload = {
                            "temps": temps,
                            "cpu_pct": cpu_pct,
                            "gpu_pct": gpu_pct,
                            "ram_pct": ram_pct,
                        }
                        self.telemetry_ready.emit(payload)
                except Exception:
                    pass

            sleep_ms = 2000 if self.ui_visible else 4000
            step = 200
            waited = 0
            while self._running and waited < sleep_ms:
                self.msleep(step)
                waited += step
                if self.ui_visible and sleep_ms > 2000:
                    break
