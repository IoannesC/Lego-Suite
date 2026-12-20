# -*- coding: utf-8 -*-
"""Dynamic Qt stylesheet builder and ThemeSettingsDialog for LeGO Suite Desktop."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from .constants import (
    DEFAULT_ACCENT_COLOR,
    DEFAULT_BG_COLOR,
    DEFAULT_CONTENT_COLOR,
    DEFAULT_CONTENT_COLOR_2,
    THEME_PRESETS,
    lighten_hex,
)
from .i18n_desktop import get_supported_languages, tr


def build_dynamic_stylesheet(
    bg_color: str,
    content_color: str,
    accent_color: str = DEFAULT_ACCENT_COLOR,
    content_color_2: str = "",
) -> str:
    bg = bg_color if QColor(bg_color).isValid() else DEFAULT_BG_COLOR
    card = content_color if QColor(content_color).isValid() else DEFAULT_CONTENT_COLOR
    card1 = card
    card2 = content_color_2 if (content_color_2 and QColor(content_color_2).isValid()) else lighten_hex(card1, 1.15)
    accent = accent_color if QColor(accent_color).isValid() else DEFAULT_ACCENT_COLOR
    border = lighten_hex(card1, 1.35)
    ctrl_bg = lighten_hex(card1, 1.22)
    ctrl_hover = lighten_hex(card1, 1.45)
    accent_border = lighten_hex(accent, 1.2)

    return f"""
QMainWindow {{
    background-color: transparent;
}}
QWidget#RootWidget {{
    background-color: transparent;
}}
QFrame#WindowFrame {{
    background-color: {bg};
    border: 1.5px solid {border};
    border-radius: 18px;
}}
QDialog {{
    background-color: {bg};
    color: #f3f4f6;
    font-family: "Noto Sans", "Inter", "Segoe UI", sans-serif;
    font-size: 13px;
    border: 1.5px solid {border};
    border-radius: 14px;
}}
QScrollArea {{
    background-color: transparent;
    border: none;
}}
QScrollBar:vertical {{
    background: rgba(255, 255, 255, 0.04);
    width: 22px;
    margin: 4px 2px 4px 2px;
    border-radius: 8px;
}}
QScrollBar::handle:vertical {{
    background: {accent};
    min-height: 48px;
    border-radius: 8px;
    border: 2px solid rgba(255, 255, 255, 0.2);
}}
QScrollBar::handle:vertical:hover, QScrollBar::handle:vertical:pressed {{
    background: {accent_border};
    border-color: #ffffff;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
    background: none;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
}}
QWidget#ScrollContent {{
    background-color: transparent;
}}
QFrame.SectionCard {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {card1}, stop:1 {card2});
    border: 1px solid {border};
    border-radius: 10px;
}}
QLabel.SectionTitle {{
    color: #9ca3af;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
}}
QLabel.RowLabel {{
    color: #e5e7eb;
    font-size: 13px;
    font-weight: 500;
}}
QLabel.ValueBadge {{
    color: #ffffff;
    font-size: 13px;
    font-weight: 700;
}}
QPushButton.TabBtn {{
    background-color: {card};
    color: #9ca3af;
    border: 1px solid {border};
    border-bottom: 2px solid transparent;
    border-radius: 6px;
    padding: 8px 8px;
    font-weight: 600;
    font-size: 13px;
}}
QPushButton.TabBtn:hover {{
    background-color: {ctrl_hover};
}}
QPushButton.TabBtn[active="true"] {{
    background-color: {ctrl_hover};
    color: #ffffff;
    border-bottom: 2px solid {accent};
    font-weight: 700;
}}
QPushButton.GearBtn {{
    background-color: {card};
    color: #d1d5db;
    border: 1px solid {border};
    border-radius: 14px;
    font-size: 15px;
    font-weight: 700;
}}
QPushButton.GearBtn:hover {{
    background-color: {ctrl_hover};
    color: #ffffff;
}}
QPushButton.WindowCtrlBtn {{
    background-color: {card};
    color: #9ca3af;
    border: 1px solid {border};
    border-radius: 14px;
    font-size: 12px;
    font-weight: 700;
}}
QPushButton.WindowCtrlBtn:hover {{
    background-color: {ctrl_hover};
    color: #ffffff;
}}
QPushButton.WindowCtrlBtn#BtnClose:hover {{
    background-color: #ef4444;
    color: #ffffff;
    border-color: #f87171;
}}
QPushButton.DockBtn {{
    background-color: {card};
    color: #f3f4f6;
    border: 1px solid {border};
    border-radius: 10px;
    font-size: 24px;
    font-weight: 800;
    padding-bottom: 2px;
}}
QPushButton.DockBtn:hover {{
    background-color: {ctrl_hover};
    color: #ffffff;
    border-color: {accent_border};
}}
QPushButton.DockBtn:pressed {{
    background-color: {accent};
    color: #ffffff;
}}
QFrame#DockHandle {{
    background-color: {card};
    border: 1.5px solid {border};
    border-right: none;
    border-top-left-radius: 14px;
    border-bottom-left-radius: 14px;
}}
QFrame#DockHandle:hover {{
    background-color: {ctrl_hover};
    border-color: {accent_border};
}}
QFrame#DockHandle[dockSide="right"] {{
    border: 1.5px solid {border};
    border-right: none;
    border-top-left-radius: 14px;
    border-bottom-left-radius: 14px;
    border-top-right-radius: 0px;
    border-bottom-right-radius: 0px;
}}
QFrame#DockHandle[dockSide="left"] {{
    border: 1.5px solid {border};
    border-left: none;
    border-top-right-radius: 14px;
    border-bottom-right-radius: 14px;
    border-top-left-radius: 0px;
    border-bottom-left-radius: 0px;
}}
QFrame#DockHandle[dockSide="top"] {{
    border: 1.5px solid {border};
    border-top: none;
    border-bottom-left-radius: 14px;
    border-bottom-right-radius: 14px;
    border-top-left-radius: 0px;
    border-top-right-radius: 0px;
}}
QFrame#DockHandle[dockSide="bottom"] {{
    border: 1.5px solid {border};
    border-bottom: none;
    border-top-left-radius: 14px;
    border-top-right-radius: 14px;
    border-bottom-left-radius: 0px;
    border-bottom-right-radius: 0px;
}}
QPushButton.ActionBtn {{
    background-color: {ctrl_bg};
    color: #f3f4f6;
    border: 1px solid {border};
    border-radius: 6px;
    padding: 6px 10px;
    font-weight: 600;
}}
QPushButton.ActionBtn:hover {{
    background-color: {ctrl_hover};
}}
QComboBox {{
    background-color: {ctrl_bg};
    color: #f3f4f6;
    border: 1px solid {border};
    border-radius: 6px;
    padding: 4px 8px;
    min-width: 130px;
}}
QComboBox::drop-down {{
    border: none;
}}
QComboBox QAbstractItemView {{
    background-color: {card};
    color: #f3f4f6;
    selection-background-color: {ctrl_hover};
}}
QCheckBox {{
    color: #e5e7eb;
    font-weight: 500;
    spacing: 8px;
}}
QCheckBox::indicator {{
    width: 36px;
    height: 20px;
    border-radius: 10px;
    background-color: {ctrl_bg};
    border: 1px solid {border};
}}
QCheckBox::indicator:checked {{
    background-color: {accent};
    border: 1px solid {accent_border};
}}
QSlider::groove:horizontal {{
    height: 14px;
    background: {ctrl_bg};
    border-radius: 7px;
}}
QSlider::sub-page:horizontal {{
    background: {accent};
    border-radius: 7px;
}}
QSlider::handle:horizontal {{
    background: #ffffff;
    border: 3px solid {accent};
    width: 28px;
    height: 28px;
    margin: -7px 0;
    border-radius: 14px;
}}
QSlider#HueSlider::groove:horizontal {{
    height: 16px;
    border-radius: 8px;
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:0,
        stop:0.00 hsl(0, 100%, 50%),
        stop:0.17 hsl(60, 100%, 50%),
        stop:0.33 hsl(120, 100%, 50%),
        stop:0.50 hsl(180, 100%, 50%),
        stop:0.67 hsl(240, 100%, 50%),
        stop:0.83 hsl(300, 100%, 50%),
        stop:1.00 hsl(359, 100%, 50%)
    );
}}
QCheckBox:disabled {{
    color: #6b7280;
}}
QCheckBox::indicator:disabled {{
    background-color: rgba(255, 255, 255, 0.04);
    border-color: rgba(255, 255, 255, 0.08);
}}
QLabel:disabled {{
    color: #6b7280;
}}
QPushButton:disabled {{
    color: #6b7280;
    background-color: rgba(255, 255, 255, 0.03);
    border-color: rgba(255, 255, 255, 0.08);
}}
QComboBox:disabled {{
    color: #6b7280;
    background-color: rgba(255, 255, 255, 0.03);
    border-color: rgba(255, 255, 255, 0.08);
}}
QSlider:disabled {{
    opacity: 0.35;
}}
QSlider::sub-page:horizontal:disabled {{
    background: #4b5563;
}}
QSlider::handle:horizontal:disabled {{
    background: #6b7280;
    border-color: #4b5563;
}}
"""


class ThemeSettingsDialog(QDialog):
    def __init__(
        self,
        parent,
        bg_color: str,
        content_color: str,
        accent_color: str,
        current_lang: str,
        on_apply_callback,
        dock_mode: bool = True,
        content_color_2: str = "",
        dock_position: str = "right",
    ):
        super().__init__(parent)
        self.bg_color = bg_color
        self.content_color = content_color
        self.content_color_2 = content_color_2 or lighten_hex(content_color, 1.15)
        self.accent_color = accent_color or DEFAULT_ACCENT_COLOR
        self.current_lang = current_lang or "es"
        self.dock_mode = bool(dock_mode)
        self.dock_position = dock_position if dock_position in ("right", "left", "top", "bottom") else "right"
        self.on_apply = on_apply_callback

        self.setWindowTitle(tr("settings_title", self.current_lang))
        self.setFixedSize(410, 555)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(11)

        self.title_lbl = QLabel(tr("theme_custom_title", self.current_lang))
        self.title_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #ffffff;")
        layout.addWidget(self.title_lbl)

        lang_row = QHBoxLayout()
        self.lbl_lang = QLabel(tr("lbl_language", self.current_lang))
        self.lbl_lang.setStyleSheet("color: #e5e7eb; font-weight: 600; font-size: 13px;")
        self.cmb_lang = QComboBox()
        for code, name in get_supported_languages():
            self.cmb_lang.addItem(name, code)
        idx = self.cmb_lang.findData(self.current_lang)
        if idx >= 0:
            self.cmb_lang.setCurrentIndex(idx)
        self.cmb_lang.currentIndexChanged.connect(self._on_lang_changed)
        lang_row.addWidget(self.lbl_lang)
        lang_row.addStretch()
        lang_row.addWidget(self.cmb_lang)
        layout.addLayout(lang_row)

        dock_box = QVBoxLayout()
        dock_box.setSpacing(2)
        self.chk_dock_mode = QCheckBox(tr("chk_dock_mode", self.current_lang))
        self.chk_dock_mode.setChecked(self.dock_mode)
        self.chk_dock_mode.setStyleSheet("color: #e5e7eb; font-weight: 600; font-size: 13px;")
        self.chk_dock_mode.toggled.connect(self._on_dock_mode_toggled)
        dock_box.addWidget(self.chk_dock_mode)

        self.lbl_dock_desc = QLabel(tr("chk_dock_mode_desc", self.current_lang))
        self.lbl_dock_desc.setStyleSheet("color: #9ca3af; font-size: 11px; margin-left: 22px;")
        self.lbl_dock_desc.setWordWrap(True)
        dock_box.addWidget(self.lbl_dock_desc)

        pos_row = QHBoxLayout()
        self.lbl_dock_pos = QLabel(tr("lbl_dock_pos", self.current_lang))
        self.lbl_dock_pos.setStyleSheet("color: #e5e7eb; font-weight: 600; font-size: 13px;")
        self.cmb_dock_pos = QComboBox()
        for code in ("right", "left", "top", "bottom"):
            self.cmb_dock_pos.addItem(tr(f"dock_pos_{code}", self.current_lang), code)
        idx = self.cmb_dock_pos.findData(self.dock_position)
        if idx >= 0:
            self.cmb_dock_pos.setCurrentIndex(idx)
        self.cmb_dock_pos.currentIndexChanged.connect(self._on_dock_pos_changed)
        pos_row.addWidget(self.lbl_dock_pos)
        pos_row.addStretch()
        pos_row.addWidget(self.cmb_dock_pos)
        dock_box.addLayout(pos_row)
        layout.addLayout(dock_box)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("color: rgba(255, 255, 255, 0.15);")
        layout.addWidget(sep)

        bg_row = QHBoxLayout()
        self.lbl_bg = QLabel(tr("lbl_bg_color", self.current_lang))
        self.lbl_bg.setProperty("class", "RowLabel")
        self.btn_pick_bg = QPushButton(self.bg_color)
        self.btn_pick_bg.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_pick_bg.clicked.connect(self._pick_bg_color)
        bg_row.addWidget(self.lbl_bg)
        bg_row.addStretch()
        bg_row.addWidget(self.btn_pick_bg)
        layout.addLayout(bg_row)

        ct_row = QHBoxLayout()
        self.lbl_ct = QLabel(tr("lbl_ct_color", self.current_lang))
        self.lbl_ct.setProperty("class", "RowLabel")
        self.btn_pick_ct = QPushButton(self.content_color)
        self.btn_pick_ct.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_pick_ct.clicked.connect(self._pick_content_color)
        ct_row.addWidget(self.lbl_ct)
        ct_row.addStretch()
        ct_row.addWidget(self.btn_pick_ct)
        layout.addLayout(ct_row)

        ct2_row = QHBoxLayout()
        self.lbl_ct2 = QLabel(tr("lbl_ct2_color", self.current_lang))
        self.lbl_ct2.setProperty("class", "RowLabel")
        self.btn_pick_ct2 = QPushButton(self.content_color_2)
        self.btn_pick_ct2.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_pick_ct2.clicked.connect(self._pick_content_color_2)
        ct2_row.addWidget(self.lbl_ct2)
        ct2_row.addStretch()
        ct2_row.addWidget(self.btn_pick_ct2)
        layout.addLayout(ct2_row)

        ac_row = QHBoxLayout()
        self.lbl_ac = QLabel(tr("lbl_ac_color", self.current_lang))
        self.lbl_ac.setProperty("class", "RowLabel")
        self.btn_pick_ac = QPushButton(self.accent_color)
        self.btn_pick_ac.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_pick_ac.clicked.connect(self._pick_accent_color)
        ac_row.addWidget(self.lbl_ac)
        ac_row.addStretch()
        ac_row.addWidget(self.btn_pick_ac)
        layout.addLayout(ac_row)

        self.lbl_pre = QLabel(tr("lbl_quick_themes", self.current_lang))
        self.lbl_pre.setStyleSheet("color: #9ca3af; font-size: 11px; font-weight: 700; text-transform: uppercase;")
        layout.addWidget(self.lbl_pre)

        grid = QGridLayout()
        grid.setSpacing(6)
        self.theme_preset_btns = []
        for i, (key, p_bg, p_ct, p_ct2) in enumerate(THEME_PRESETS):
            btn = QPushButton(tr(key, self.current_lang))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                f"background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {p_ct}, stop:1 {p_ct2}); "
                f"color: #ffffff; border: 1px solid {lighten_hex(p_ct, 1.4)}; "
                f"border-radius: 6px; padding: 6px; font-size: 12px; font-weight: 600;"
            )
            btn.clicked.connect(
                lambda checked=False, b=p_bg, c=p_ct, c2=p_ct2: self._set_colors(b, c, self.accent_color, c2)
            )
            grid.addWidget(btn, i // 2, i % 2)
            self.theme_preset_btns.append((btn, key))
        layout.addLayout(grid)

        layout.addStretch()

        bot_row = QHBoxLayout()
        self.btn_reset = QPushButton(tr("btn_reset", self.current_lang))
        self.btn_reset.setProperty("class", "ActionBtn")
        self.btn_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reset.clicked.connect(
            lambda: self._set_colors(
                DEFAULT_BG_COLOR, DEFAULT_CONTENT_COLOR, DEFAULT_ACCENT_COLOR, DEFAULT_CONTENT_COLOR_2
            )
        )

        self.btn_accept = QPushButton(tr("btn_accept", self.current_lang))
        self.btn_accept.setProperty("class", "ActionBtn")
        self.btn_accept.setStyleSheet("font-weight: 700; padding: 6px 20px;")
        self.btn_accept.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_accept.clicked.connect(self._on_accept_clicked)

        bot_row.addWidget(self.btn_reset)
        bot_row.addStretch()
        bot_row.addWidget(self.btn_accept)
        layout.addLayout(bot_row)

        self._update_swatch_buttons()

    def _on_dock_mode_toggled(self, checked: bool):
        self.dock_mode = bool(checked)
        self.on_apply(
            self.bg_color,
            self.content_color,
            self.accent_color,
            self.current_lang,
            self.dock_mode,
            self.content_color_2,
            self.dock_position,
        )

    def _on_dock_pos_changed(self, idx: int):
        pos = self.cmb_dock_pos.currentData()
        if pos in ("right", "left", "top", "bottom"):
            self.dock_position = pos
            self.on_apply(
                self.bg_color,
                self.content_color,
                self.accent_color,
                self.current_lang,
                self.dock_mode,
                self.content_color_2,
                self.dock_position,
            )

    def _on_accept_clicked(self):
        self.dock_mode = self.chk_dock_mode.isChecked()
        self.dock_position = self.cmb_dock_pos.currentData() or self.dock_position
        self.on_apply(
            self.bg_color,
            self.content_color,
            self.accent_color,
            self.current_lang,
            self.dock_mode,
            self.content_color_2,
            self.dock_position,
        )
        self.accept()

    def _update_swatch_buttons(self):
        self.btn_pick_bg.setText(self.bg_color.upper())
        self.btn_pick_bg.setStyleSheet(
            f"background-color: {self.bg_color}; color: #ffffff; border: 1px solid #6b7280; "
            f"border-radius: 6px; padding: 4px 10px; font-weight: 700;"
        )
        self.btn_pick_ct.setText(self.content_color.upper())
        self.btn_pick_ct.setStyleSheet(
            f"background-color: {self.content_color}; color: #ffffff; border: 1px solid #6b7280; "
            f"border-radius: 6px; padding: 4px 10px; font-weight: 700;"
        )
        self.btn_pick_ct2.setText(self.content_color_2.upper())
        self.btn_pick_ct2.setStyleSheet(
            f"background-color: {self.content_color_2}; color: #ffffff; border: 1px solid #6b7280; "
            f"border-radius: 6px; padding: 4px 10px; font-weight: 700;"
        )
        self.btn_pick_ac.setText(self.accent_color.upper())
        self.btn_pick_ac.setStyleSheet(
            f"background-color: {self.accent_color}; color: #ffffff; border: 1px solid #6b7280; "
            f"border-radius: 6px; padding: 4px 10px; font-weight: 700;"
        )

    def _pick_bg_color(self):
        c = QColorDialog.getColor(QColor(self.bg_color), self, tr("btn_color_pick_bg", self.current_lang))
        if c.isValid():
            self._set_colors(c.name(), self.content_color, self.accent_color, self.content_color_2)

    def _pick_content_color(self):
        c = QColorDialog.getColor(QColor(self.content_color), self, tr("btn_color_pick_ct", self.current_lang))
        if c.isValid():
            self._set_colors(self.bg_color, c.name(), self.accent_color, self.content_color_2)

    def _pick_content_color_2(self):
        c = QColorDialog.getColor(QColor(self.content_color_2), self, tr("btn_color_pick_ct2", self.current_lang))
        if c.isValid():
            self._set_colors(self.bg_color, self.content_color, self.accent_color, c.name())

    def _pick_accent_color(self):
        c = QColorDialog.getColor(QColor(self.accent_color), self, tr("btn_color_pick_ac", self.current_lang))
        if c.isValid():
            self._set_colors(self.bg_color, self.content_color, c.name(), self.content_color_2)

    def _on_lang_changed(self, idx: int):
        new_lang = self.cmb_lang.currentData()
        if new_lang:
            self.current_lang = new_lang
            self.setWindowTitle(tr("settings_title", self.current_lang))
            self.title_lbl.setText(tr("theme_custom_title", self.current_lang))
            self.lbl_lang.setText(tr("lbl_language", self.current_lang))
            self.chk_dock_mode.setText(tr("chk_dock_mode", self.current_lang))
            self.lbl_dock_desc.setText(tr("chk_dock_mode_desc", self.current_lang))
            self.lbl_dock_pos.setText(tr("lbl_dock_pos", self.current_lang))
            for i in range(self.cmb_dock_pos.count()):
                code = self.cmb_dock_pos.itemData(i)
                self.cmb_dock_pos.setItemText(i, tr(f"dock_pos_{code}", self.current_lang))
            self.lbl_bg.setText(tr("lbl_bg_color", self.current_lang))
            self.lbl_ct.setText(tr("lbl_ct_color", self.current_lang))
            if hasattr(self, "lbl_ct2"):
                self.lbl_ct2.setText(tr("lbl_ct2_color", self.current_lang))
            self.lbl_ac.setText(tr("lbl_ac_color", self.current_lang))
            self.lbl_pre.setText(tr("lbl_quick_themes", self.current_lang))
            for p_btn, p_key in getattr(self, "theme_preset_btns", []):
                p_btn.setText(tr(p_key, self.current_lang))
            self.btn_reset.setText(tr("btn_reset", self.current_lang))
            self.btn_accept.setText(tr("btn_accept", self.current_lang))
            self.on_apply(
                self.bg_color,
                self.content_color,
                self.accent_color,
                self.current_lang,
                self.dock_mode,
                self.content_color_2,
                self.dock_position,
            )

    def _set_colors(self, bg: str, ct: str, ac: str, ct2: str = ""):
        self.bg_color = bg
        self.content_color = ct
        self.content_color_2 = ct2 or lighten_hex(ct, 1.15)
        self.accent_color = ac
        self._update_swatch_buttons()
        self.on_apply(bg, ct, ac, self.current_lang, self.dock_mode, self.content_color_2, self.dock_position)
