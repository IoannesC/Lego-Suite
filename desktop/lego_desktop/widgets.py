# -*- coding: utf-8 -*-
"""Custom animated and dock widgets for LeGO Suite Desktop, with automatic pause when hidden."""

import math
import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QLinearGradient,
    QPen,
    QPainter,
    QPainterPath,
    QFont,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QStackedLayout, QVBoxLayout, QWidget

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
    with a soft drop shadow, an inner animated RGB halo and a glossy concave cap
    running at 30% speed to match the real Legion Go controller LEDs.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(74)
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
        stick_size = 50.0
        margin = 20.0
        y_center = h / 2.0
        left_center = QPointF(margin + stick_size / 2.0, y_center)
        right_center = QPointF(w - margin - stick_size / 2.0, y_center)

        for center in (left_center, right_center):
            self._draw_single_stick(painter, center, stick_size)

    def _draw_single_stick(self, painter: QPainter, center: QPointF, stick_size: float):
        radius = stick_size / 2.0
        target_rect = QRectF(
            center.x() - radius,
            center.y() - radius,
            stick_size,
            stick_size,
        )

        shadow_r = radius * 0.78
        shadow_center = QPointF(center.x(), center.y() + radius * 0.52)
        shadow_grad = QRadialGradient(shadow_center, shadow_r)
        shadow_grad.setColorAt(0.0, QColor(0, 0, 0, 110))
        shadow_grad.setColorAt(0.55, QColor(0, 0, 0, 55))
        shadow_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(shadow_grad))
        painter.drawEllipse(shadow_center, shadow_r, shadow_r)
        painter.restore()

        if not self.stick_pixmap.isNull():
            path = QPainterPath()
            path.addEllipse(target_rect)
            painter.save()
            painter.setClipPath(path)
            painter.drawPixmap(target_rect.toRect(), self.stick_pixmap)
            painter.restore()
        else:
            base_grad = QRadialGradient(
                QPointF(center.x() - radius * 0.3, center.y() - radius * 0.3),
                radius * 1.2,
            )
            base_grad.setColorAt(0.0, QColor(95, 95, 100))
            base_grad.setColorAt(1.0, QColor(35, 35, 40))
            painter.setPen(QPen(QColor(20, 20, 22), 1.0))
            painter.setBrush(QBrush(base_grad))
            painter.drawEllipse(target_rect)

        if self.enabled:
            self._draw_led_ring(painter, center, radius)

        self._draw_stick_cap(painter, center, radius * 0.60)

    def _ring_path(self, center: QPointF, inner_r: float, outer_r: float) -> QPainterPath:
        path = QPainterPath()
        outer = QRectF(
            center.x() - outer_r,
            center.y() - outer_r,
            outer_r * 2.0,
            outer_r * 2.0,
        )
        inner = QRectF(
            center.x() - inner_r,
            center.y() - inner_r,
            inner_r * 2.0,
            inner_r * 2.0,
        )
        path.addEllipse(outer)
        path.addEllipse(inner)
        path.setFillRule(Qt.FillRule.OddEvenFill)
        return path

    def _draw_led_ring(self, painter: QPainter, center: QPointF, radius: float):
        elapsed = time.monotonic() - self._start_time
        dur = self._duration_sec()
        phase = (elapsed % dur) / dur
        norm_b = max(0.18, min(1.0, self.brightness / 100.0))

        scale = 1.0
        alpha = norm_b

        if self.mode == "PULSE":
            wave = 0.5 * (1.0 - math.cos(2.0 * math.pi * phase))
            min_a = max(0.10, norm_b * 0.16)
            alpha = min_a + (norm_b - min_a) * wave
            scale = 0.95 + (1.05 - 0.95) * wave

        if self.mode == "SPIRAL":
            curr_hue = None
        elif self.mode == "DYNAMIC":
            curr_hue = (phase * 360.0) % 360.0
        else:
            curr_hue = float(self.hue)

        glow_inner = radius * 0.74
        ring_inner = radius * 0.78
        ring_outer = max(radius * 0.93 * scale, ring_inner + 1.0)
        glow_outer = radius * 1.00 * scale

        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)

        glow_path = self._ring_path(center, glow_inner, glow_outer)
        if self.mode == "SPIRAL":
            glow_grad = QRadialGradient(center, glow_outer)
            glow_grad.setColorAt(glow_inner / glow_outer, QColor(255, 255, 255, int(alpha * 70)))
            glow_grad.setColorAt(min(0.98, ring_outer / glow_outer), QColor(255, 255, 255, int(alpha * 25)))
            glow_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
        else:
            glow_grad = QRadialGradient(center, glow_outer)
            glow_grad.setColorAt(glow_inner / glow_outer, QColor.fromHslF(curr_hue / 360.0, 1.0, 0.55, alpha * 0.50))
            glow_grad.setColorAt(min(0.98, ring_outer / glow_outer), QColor.fromHslF(curr_hue / 360.0, 1.0, 0.55, alpha * 0.22))
            glow_grad.setColorAt(1.0, QColor.fromHslF(curr_hue / 360.0, 1.0, 0.55, 0.0))
        painter.setBrush(QBrush(glow_grad))
        painter.drawPath(glow_path)

        ring_path = self._ring_path(center, ring_inner, ring_outer)
        if self.mode == "SPIRAL":
            angle_deg = -phase * 360.0
            grad = QConicalGradient(center, angle_deg)
            for i in range(7):
                h_deg = i * 60.0
                grad.setColorAt(
                    i / 6.0,
                    QColor.fromHslF((h_deg % 360) / 360.0, 1.0, 0.55, alpha),
                )
            painter.setBrush(QBrush(grad))
        else:
            ring_grad = QRadialGradient(center, ring_outer)
            inner_stop = min(0.9, ring_inner / ring_outer)
            ring_grad.setColorAt(0.0, QColor.fromHslF(curr_hue / 360.0, 1.0, 0.62, alpha))
            ring_grad.setColorAt(inner_stop, QColor.fromHslF(curr_hue / 360.0, 1.0, 0.62, alpha))
            ring_grad.setColorAt(1.0, QColor.fromHslF(curr_hue / 360.0, 1.0, 0.55, alpha))
            painter.setBrush(QBrush(ring_grad))
        painter.drawPath(ring_path)

        painter.restore()

    def _draw_stick_cap(self, painter: QPainter, center: QPointF, radius: float):
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)

        cap_grad = QRadialGradient(center, radius)
        cap_grad.setColorAt(0.0, QColor(10, 10, 14, 255))
        cap_grad.setColorAt(0.45, QColor(24, 24, 30, 255))
        cap_grad.setColorAt(0.8, QColor(44, 44, 52, 255))
        cap_grad.setColorAt(1.0, QColor(64, 64, 74, 255))
        painter.setBrush(QBrush(cap_grad))
        painter.drawEllipse(center, radius, radius)

        inner_r = radius * 0.58
        inner_grad = QRadialGradient(center, inner_r)
        inner_grad.setColorAt(0.0, QColor(0, 0, 0, 150))
        inner_grad.setColorAt(0.65, QColor(0, 0, 0, 70))
        inner_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(QBrush(inner_grad))
        painter.drawEllipse(center, inner_r, inner_r)

        hl_r = radius * 0.85
        hl_center = QPointF(center.x() - radius * 0.38, center.y() - radius * 0.42)
        hl_grad = QRadialGradient(hl_center, hl_r)
        hl_grad.setColorAt(0.0, QColor(255, 255, 255, 34))
        hl_grad.setColorAt(0.5, QColor(255, 255, 255, 12))
        hl_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(QBrush(hl_grad))
        painter.drawEllipse(hl_center, hl_r, hl_r)

        rim_pen = QPen(QColor(255, 255, 255, 26), 1.0)
        rim_pen.setCosmetic(True)
        painter.setPen(rim_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(center, radius - 0.6, radius - 0.6)
        painter.restore()


class RotatedLabel(QLabel):
    """QLabel que dibuja su texto rotado un ángulo arbitrario (grados, sentido horario)."""

    def __init__(self, text, angle=-90, parent=None):
        super().__init__(text, parent)
        self._angle = angle
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        font = self.font()
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.5)
        self.setFont(font)

    def sizeHint(self):
        from PyQt6.QtCore import QSize
        fm = self.fontMetrics()
        tw = fm.horizontalAdvance(self.text() or " ")
        th = fm.height()
        if self._angle % 180 == 0:
            return QSize(tw + 10, th + 8)
        return QSize(th + 8, tw + 10)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.translate(self.width() / 2, self.height() / 2)
        painter.rotate(self._angle)
        fm = self.fontMetrics()
        tw = fm.horizontalAdvance(self.text())
        th = fm.height()
        painter.drawText(QRectF(-tw / 2, -th / 2, tw, th), Qt.AlignmentFlag.AlignCenter, self.text())
        painter.end()


class VerticalLabel(RotatedLabel):
    def __init__(self, text, parent=None):
        super().__init__(text, -90, parent)


class DockHandle(QFrame):
    SIDES = ("right", "left", "top", "bottom")
    ARROWS = {"right": "‹", "left": "›", "top": "v", "bottom": "^"}

    def __init__(self, parent, on_click, side="right"):
        super().__init__(parent)
        self.setObjectName("DockHandle")
        self._press_pos = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.on_click = on_click
        self._side = "right"

        self.stack = QStackedLayout(self)
        self.stack.setContentsMargins(0, 0, 0, 0)

        # Página vertical (pestañas izquierda/derecha)
        self.page_v = QWidget()
        vbox = QVBoxLayout(self.page_v)
        vbox.setContentsMargins(4, 8, 4, 8)
        vbox.setSpacing(4)
        vbox.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.arrow_v = QLabel("‹")
        self.arrow_v.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.arrow_v.setStyleSheet("color: #ffffff; font-size: 26px; font-weight: 800; background: transparent;")
        vbox.addWidget(self.arrow_v)
        self.hint_v = VerticalLabel("LeGO Suite")
        self.hint_v.setStyleSheet(
            "color: #9ca3af; font-size: 10px; font-weight: 800; background: transparent;"
        )
        vbox.addWidget(self.hint_v)
        self.stack.addWidget(self.page_v)

        # Página horizontal (pestañas arriba/abajo)
        self.page_h = QWidget()
        hbox = QHBoxLayout(self.page_h)
        hbox.setContentsMargins(8, 4, 8, 4)
        hbox.setSpacing(6)
        hbox.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.arrow_h = RotatedLabel("‹", -90)
        self.arrow_h.setStyleSheet("color: #ffffff; font-size: 26px; font-weight: 800; background: transparent;")
        hbox.addWidget(self.arrow_h)
        self.hint_h = QLabel("LeGO Suite")
        self.hint_h.setAlignment(Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter)
        self.hint_h.setStyleSheet(
            "color: #9ca3af; font-size: 10px; font-weight: 800; letter-spacing: 1.5px; background: transparent;"
        )
        hbox.addWidget(self.hint_h)
        self.stack.addWidget(self.page_h)

        self.set_side(side)

    def set_side(self, side):
        if side not in self.SIDES:
            side = "right"
        self._side = side
        self.setProperty("dockSide", side)
        style = self.style()
        style.unpolish(self)
        style.polish(self)
        if side in ("top", "bottom"):
            self.stack.setCurrentWidget(self.page_h)
            self.arrow_h._angle = -90 if side == "top" else 90
            self.arrow_h.update()
        else:
            self.stack.setCurrentWidget(self.page_v)
            self.arrow_v.setText(self.ARROWS[side])
            self.hint_v._angle = -90 if side == "right" else 90
            self.hint_v.update()

    @property
    def side(self):
        return self._side

    SWIPE_PX = 28

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
            event.accept()
            return
        super().mousePressEvent(event)

    def _swipe_triggered(self, pos):
        if self._press_pos is None:
            return False
        dx = self._press_pos.x() - pos.x()
        dy = self._press_pos.y() - pos.y()
        if self._side == "right":
            return dx >= self.SWIPE_PX
        if self._side == "left":
            return dx <= -self.SWIPE_PX
        if self._side == "top":
            return dy <= -self.SWIPE_PX
        if self._side == "bottom":
            return dy >= self.SWIPE_PX
        return False

    def mouseMoveEvent(self, event):
        if self._press_pos is not None and self._swipe_triggered(event.position().toPoint()):
            self._press_pos = None
            if callable(self.on_click):
                self.on_click()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._press_pos = None
        super().mouseReleaseEvent(event)


class FanCurveChart(QWidget):
    """Gráfico de la curva de ventiladores, equivalente al FanCurveChart.tsx del plugin."""

    W = 300
    H = 150
    PAD_L = 34
    PAD_R = 10
    PAD_T = 10
    PAD_B = 22
    LIGHT_STROKE = "#7cc0ff"

    def __init__(self, sliders, on_commit=None, accent="#3b9cff", parent=None):
        super().__init__(parent)
        self._sliders = sliders
        self._on_commit = on_commit
        self._accent = QColor(accent)
        self.setMinimumHeight(self.H)
        for sl in sliders.values():
            sl.valueChanged.connect(self.update)

    def set_accent(self, color):
        self._accent = QColor(color)
        self.update()

    def _geom(self, width):
        scale = width / self.W
        pw = (self.W - self.PAD_L - self.PAD_R) * scale
        ph = (self.H - self.PAD_T - self.PAD_B) * scale
        temps = sorted(int(t) for t in self._sliders.keys())
        t0, t1 = temps[0], temps[-1]

        def x(t):
            return (self.PAD_L + (t - t0) / (t1 - t0) * (self.W - self.PAD_L - self.PAD_R)) * scale

        def y(v):
            return (self.PAD_T + (self.H - self.PAD_T - self.PAD_B) - (v - 5) / 110 * (self.H - self.PAD_T - self.PAD_B)) * scale

        return temps, x, y, pw, ph, scale

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        h = self.height()
        scale = min(w / self.W, h / self.H)
        ox = (w - self.W * scale) / 2
        oy = (h - self.H * scale) / 2
        painter.translate(ox, oy)
        painter.scale(scale, scale)

        temps, x, y, pw, ph, _ = self._geom(self.W)
        pad_l, pad_t = self.PAD_L, self.PAD_T
        base_y = self.PAD_T + (self.H - self.PAD_T - self.PAD_B)

        # Fondo del área del gráfico
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 12))
        painter.drawRoundedRect(
            QRectF(pad_l, pad_t, pw, ph), 6, 6
        )

        # Rejilla y etiquetas de porcentaje
        grid_pen = QPen(QColor(255, 255, 255, 30))
        grid_pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(grid_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        label_font = painter.font()
        label_font.setPointSizeF(8)
        painter.setFont(label_font)
        for v in (0, 25, 50, 75, 100):
            gy = y(max(v, 5))
            painter.drawLine(int(pad_l), int(gy), int(self.W - self.PAD_R), int(gy))
            painter.setPen(QColor("#9ca3af"))
            painter.drawText(int(pad_l - 5), int(gy + 3), f"{v}%")
            painter.setPen(grid_pen)

        pts = []
        for t in temps:
            sl = self._sliders.get(str(t))
            if sl is None:
                continue
            px, py = x(t), y(sl.value())
            pts.append((px, py, t))
        if len(pts) < 2:
            painter.end()
            return

        # Etiquetas de temperatura
        painter.setPen(QColor("#9ca3af"))
        for px, _, t in pts:
            painter.drawText(
                int(px - 8), self.H - 7, f"{t}°"
            )

        # Curva suavizada (midpoint bezier como en el SVG)
        curve = QPainterPath()
        curve.moveTo(pts[0][0], pts[0][1])
        for i in range(1, len(pts)):
            ax, ay = pts[i - 1][0], pts[i - 1][1]
            bx, by = pts[i][0], pts[i][1]
            mx = (ax + bx) / 2
            curve.cubicTo(mx, ay, mx, by, bx, by)

        # Área con degradado
        area = QPainterPath(curve)
        area.lineTo(pts[-1][0], base_y)
        area.lineTo(pts[0][0], base_y)
        area.closeSubpath()
        grad = QLinearGradient(0, pad_t, 0, base_y)
        fill_top = QColor(self._accent)
        fill_top.setAlpha(115)
        fill_bot = QColor(self._accent)
        fill_bot.setAlpha(5)
        grad.setColorAt(0.0, fill_top)
        grad.setColorAt(1.0, fill_bot)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(grad))
        painter.drawPath(area)

        # Trazo grueso translúcido + trazo fino claro
        thick_pen = QPen(self._accent)
        thick_pen.setWidthF(6)
        thick_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        thick_pen.setColor(QColor(self._accent.red(), self._accent.green(), self._accent.blue(), 77))
        painter.setPen(thick_pen)
        painter.drawPath(curve)
        light = QColor(self.LIGHT_STROKE)
        thin_pen = QPen(light)
        thin_pen.setWidthF(2.2)
        thin_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(thin_pen)
        painter.drawPath(curve)

        # Puntos
        for px, py, _ in pts:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#0f172a"))
            painter.drawEllipse(QPointF(px, py), 4.5, 4.5)
            painter.setBrush(self._accent)
            painter.drawEllipse(QPointF(px, py), 3, 3)

        painter.end()


class DockArrowButton(QPushButton):
    """QPushButton que dibuja un chevron «‹» rotado según el lado del dock."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._angle = 0
        self.setText("")

    def set_angle(self, angle):
        self._angle = angle
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.translate(self.width() / 2, self.height() / 2)
        painter.rotate(self._angle)
        font = self.font()
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#ffffff"))
        painter.drawText(QRectF(-30, -30, 60, 60), Qt.AlignmentFlag.AlignCenter, "‹")
        painter.end()
