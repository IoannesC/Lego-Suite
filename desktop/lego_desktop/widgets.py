# -*- coding: utf-8 -*-
"""Custom animated and dock widgets for LeGO Suite Desktop, with automatic pause when hidden."""

import math
import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QPainter,
    QPainterPath,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from .constants import STICK_PATH


class AnimatedFanWidget(QWidget):
    """Widget animado que dibuja un ventilador giratorio con aspas estilizadas y velocidad según RPM."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(22, 22)
        self._angle = 0.0
        self._rpm = 0
        self._step = 6.0
        self._timer = QTimer(self)
        self._timer.setInterval(35)
        self._timer.timeout.connect(self._rotate_step)

    def _sync_timer_state(self):
        should_run = self.isVisible() and self._step > 0
        if should_run and not self._timer.isActive():
            self._timer.start()
        elif not should_run and self._timer.isActive():
            self._timer.stop()

    def showEvent(self, event):
        super().showEvent(event)
        self._sync_timer_state()

    def hideEvent(self, event):
        super().hideEvent(event)
        if self._timer.isActive():
            self._timer.stop()

    def set_rpm(self, rpm: int):
        self._rpm = max(0, int(rpm))
        if self._rpm == 0:
            self._step = 0.0
        else:
            self._step = max(3.0, min(24.0, 3.0 + (self._rpm / 7000.0) * 21.0))
        self._sync_timer_state()
        if self.isVisible():
            self.update()

    def _rotate_step(self):
        if not self.isVisible():
            self._timer.stop()
            return
        if self._step > 0:
            self._angle = (self._angle + self._step) % 360.0
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        cx = w / 2.0
        cy = h / 2.0

        painter.save()
        painter.translate(cx, cy)
        painter.rotate(self._angle)

        blade_color = (
            QColor("#38bdf8")
            if self._rpm < 4000
            else (QColor("#facc15") if self._rpm < 5500 else QColor("#ef4444"))
        )
        painter.setBrush(QBrush(blade_color))
        painter.setPen(Qt.PenStyle.NoPen)

        r = min(w, h) / 2.0 - 2.0
        for _ in range(4):
            path = QPainterPath()
            path.moveTo(0, 0)
            path.quadTo(r * 0.7, -r * 0.35, r, 0)
            path.quadTo(r * 0.5, r * 0.45, 0, 0)
            painter.drawPath(path)
            painter.rotate(90.0)

        hub_color = QColor("#1e293b")
        painter.setBrush(QBrush(hub_color))
        painter.drawEllipse(QPointF(0, 0), 3.0, 3.0)
        painter.restore()


class DualStickRgbWidget(QWidget):
    """
    Renders the two Legion Go sticks at each end of the panel ('space-between'),
    49x49px each, with the inner animated RGB halo (36px) and concave cap (29px)
    running at 30% speed to match the real Legion Go controller LEDs.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(66)
        self.stick_pixmap = QPixmap(str(STICK_PATH)) if STICK_PATH.exists() else QPixmap()

        self.enabled = False
        self.mode = "SOLID"
        self.hue = 0
        self.brightness = 50
        self.speed = 50

        self._start_time = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._on_tick)

    def _needs_animation(self) -> bool:
        return self.isVisible() and self.enabled and self.mode != "SOLID"

    def _sync_timer_state(self):
        if self._needs_animation():
            if not self._timer.isActive():
                self._timer.start()
        else:
            if self._timer.isActive():
                self._timer.stop()

    def _on_tick(self):
        if not self._needs_animation():
            self._timer.stop()
            return
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self._sync_timer_state()

    def hideEvent(self, event):
        super().hideEvent(event)
        if self._timer.isActive():
            self._timer.stop()

    def set_rgb_state(self, enabled: bool, mode: str, hue: int, brightness: int, speed: int):
        self.enabled = bool(enabled)
        self.mode = str(mode or "SOLID").upper()
        self.hue = int(hue or 0) % 360
        self.brightness = max(1, min(100, int(brightness or 50)))
        self.speed = max(1, min(100, int(speed or 50)))
        self._sync_timer_state()
        if self.isVisible():
            self.update()

    def _duration_sec(self) -> float:
        return max(0.6, 4.4 - (self.speed / 100.0) * 3.6) * 3.5

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        w = self.width()
        h = self.height()
        stick_size = 49.0
        y_center = h / 2.0
        left_center = QPointF(18.0 + stick_size / 2.0, y_center)
        right_center = QPointF(w - 18.0 - stick_size / 2.0, y_center)

        for center in (left_center, right_center):
            self._draw_single_stick(painter, center, stick_size)

    def _draw_single_stick(self, painter: QPainter, center: QPointF, stick_size: float):
        target_rect = QRectF(
            center.x() - stick_size / 2.0,
            center.y() - stick_size / 2.0,
            stick_size,
            stick_size,
        )
        if not self.stick_pixmap.isNull():
            path = QPainterPath()
            path.addEllipse(target_rect)
            painter.save()
            painter.setClipPath(path)
            painter.drawPixmap(target_rect.toRect(), self.stick_pixmap)
            painter.restore()
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(55, 55, 55))
            painter.drawEllipse(target_rect)

        if not self.enabled:
            return

        elapsed = time.monotonic() - self._start_time
        dur = self._duration_sec()
        phase = (elapsed % dur) / dur
        norm_b = max(0.18, min(1.0, self.brightness / 100.0))

        halo_radius = 18.0
        scale = 1.0
        alpha = norm_b

        if self.mode == "PULSE":
            wave = 0.5 * (1.0 - math.cos(2.0 * math.pi * phase))
            min_a = max(0.12, norm_b * 0.18)
            alpha = min_a + (norm_b - min_a) * wave
            scale = 0.92 + (1.04 - 0.92) * wave

        curr_radius = halo_radius * scale

        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)

        if self.mode == "SPIRAL":
            angle_deg = -phase * 360.0
            grad = QConicalGradient(center, angle_deg)
            for stop, h_deg in [
                (0.0, 0),
                (1 / 6, 60),
                (2 / 6, 120),
                (3 / 6, 180),
                (4 / 6, 240),
                (5 / 6, 300),
                (1.0, 360),
            ]:
                c = QColor.fromHslF((h_deg % 360) / 360.0, 1.0, 0.55, alpha)
                grad.setColorAt(stop, c)

            glow_grad = QRadialGradient(center, curr_radius + 4.0)
            glow_grad.setColorAt(0.7, QColor(255, 255, 255, int(alpha * 110)))
            glow_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setBrush(QBrush(glow_grad))
            painter.drawEllipse(center, curr_radius + 4.0, curr_radius + 4.0)

            painter.setBrush(QBrush(grad))
            painter.drawEllipse(center, curr_radius, curr_radius)
        else:
            if self.mode == "DYNAMIC":
                curr_hue = (phase * 360.0) % 360.0
            else:
                curr_hue = float(self.hue)

            main_color = QColor.fromHslF(curr_hue / 360.0, 1.0, 0.55, alpha)
            glow_color = QColor.fromHslF(curr_hue / 360.0, 1.0, 0.55, alpha * 0.55)
            transparent_color = QColor.fromHslF(curr_hue / 360.0, 1.0, 0.55, 0.0)

            glow_r = curr_radius + 3.0 + norm_b * 4.0
            glow_grad = QRadialGradient(center, glow_r)
            glow_grad.setColorAt(0.0, main_color)
            glow_grad.setColorAt(curr_radius / glow_r, main_color)
            glow_grad.setColorAt(min(0.95, (curr_radius + 2.0) / glow_r), glow_color)
            glow_grad.setColorAt(1.0, transparent_color)

            painter.setBrush(QBrush(glow_grad))
            painter.drawEllipse(center, glow_r, glow_r)

        painter.restore()

        cap_radius = 14.5
        cap_grad = QRadialGradient(center, cap_radius)
        cap_grad.setColorAt(0.0, QColor(22, 22, 22, 242))
        cap_grad.setColorAt(0.76, QColor(28, 28, 28, 230))
        cap_grad.setColorAt(1.0, QColor(30, 30, 30, 0))
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(cap_grad))
        painter.drawEllipse(center, cap_radius, cap_radius)
        painter.restore()


class DockHandle(QFrame):
    def __init__(self, parent, on_click):
        super().__init__(parent)
        self.setObjectName("DockHandle")
        self.setFixedSize(54, 150)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.on_click = on_click

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 8, 4, 8)
        layout.setSpacing(4)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.arrow_lbl = QLabel("‹")
        self.arrow_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.arrow_lbl.setStyleSheet("color: #ffffff; font-size: 26px; font-weight: 800; background: transparent;")
        layout.addWidget(self.arrow_lbl)

        self.hint_lbl = QLabel("LeGO")
        self.hint_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint_lbl.setStyleSheet(
            "color: #9ca3af; font-size: 10px; font-weight: 800; letter-spacing: 1.5px; background: transparent;"
        )
        layout.addWidget(self.hint_lbl)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if callable(self.on_click):
                self.on_click()
            event.accept()
            return
        super().mousePressEvent(event)
