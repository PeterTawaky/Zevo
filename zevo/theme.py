"""Zevo colour palette and Qt stylesheet."""

MIDNIGHT = "#0f1b29"      # Source Midnight - main background
MIDNIGHT_2 = "#15263a"    # raised panels (midnight, lifted)
MIDNIGHT_3 = "#1d3249"    # hover / inputs
STEEL = "#5f5f5f"         # Neural Steel - borders, secondary text
MIST = "#e5e7eb"          # Zero Mist - primary text, light surfaces
GREEN = "#57bc7d"         # Signal Green - accent
GREEN_HOVER = "#6fd394"
GREEN_PRESS = "#459a66"

STYLESHEET = f"""
* {{
    font-family: "Segoe UI", "Inter", "Helvetica Neue", Arial, sans-serif;
    font-size: 10pt;
    color: {MIST};
}}
QMainWindow, QWidget#root {{ background: {MIDNIGHT}; }}
QWidget#header {{ background: {MIDNIGHT}; border-bottom: 1px solid {MIDNIGHT_3}; }}
QLabel#logo {{ font-size: 20pt; font-weight: 800; color: {GREEN}; letter-spacing: 1px; }}
QLabel#tagline {{ color: #9aa3ad; }}
QLabel#sectionTitle {{
    color: #9aa3ad; font-size: 8.5pt; font-weight: 700; letter-spacing: 1px;
    text-transform: uppercase; padding-top: 6px;
}}
QLabel#muted {{ color: #9aa3ad; }}
QLabel#quality {{
    color: {GREEN}; background: rgba(87,188,125,0.10);
    border: 1px solid rgba(87,188,125,0.35); border-radius: 8px; padding: 8px;
}}
QFrame#updateBanner {{ background: {GREEN}; }}
QLabel#bannerText {{ color: {MIDNIGHT}; font-weight: 700; }}
QPushButton#bannerPrimary {{
    background: {MIDNIGHT}; color: {MIST}; border: none; font-weight: 700; padding: 6px 14px;
}}
QPushButton#bannerPrimary:hover {{ background: {MIDNIGHT_3}; }}
QPushButton#bannerButton {{
    background: transparent; color: {MIDNIGHT}; border: 1px solid {MIDNIGHT}; padding: 6px 12px;
}}
QPushButton#bannerButton:hover {{ background: rgba(15,27,41,0.12); }}
QFrame#updateBanner QProgressBar {{ background: rgba(15,27,41,0.25); }}
QFrame#updateBanner QProgressBar::chunk {{ background: {MIDNIGHT}; }}
QFrame#panel {{ background: {MIDNIGHT_2}; border: 1px solid {MIDNIGHT_3}; border-radius: 12px; }}

QPushButton {{
    background: {MIDNIGHT_3}; border: 1px solid {STEEL}; border-radius: 8px;
    padding: 7px 14px;
}}
QPushButton::menu-indicator {{ image: none; width: 0; }}
QPushButton:hover {{ border-color: {GREEN}; }}
QPushButton:pressed {{ background: {MIDNIGHT}; }}
QPushButton:disabled {{ color: {STEEL}; border-color: {MIDNIGHT_3}; }}
QPushButton#primary {{
    background: {GREEN}; color: {MIDNIGHT}; border: none; font-weight: 700; padding: 8px 18px;
}}
QPushButton#primary:hover {{ background: {GREEN_HOVER}; }}
QPushButton#primary:pressed {{ background: {GREEN_PRESS}; }}
QPushButton#primary:disabled {{ background: {STEEL}; color: {MIDNIGHT}; }}
QPushButton#seg {{ border-radius: 0; padding: 6px 8px; }}
QPushButton#seg:checked {{ background: {GREEN}; color: {MIDNIGHT}; border-color: {GREEN}; font-weight: 700; }}
QPushButton#segL {{ border-top-right-radius: 0; border-bottom-right-radius: 0; padding: 6px 8px; }}
QPushButton#segR {{ border-top-left-radius: 0; border-bottom-left-radius: 0; padding: 6px 8px; }}
QPushButton#segL:checked, QPushButton#segR:checked {{
    background: {GREEN}; color: {MIDNIGHT}; border-color: {GREEN}; font-weight: 700;
}}

QComboBox, QDoubleSpinBox, QLineEdit {{
    min-height: 22px;
    background: {MIDNIGHT_3}; border: 1px solid {STEEL}; border-radius: 8px; padding: 5px 8px;
    selection-background-color: {GREEN}; selection-color: {MIDNIGHT};
}}
QComboBox:hover, QDoubleSpinBox:hover, QLineEdit:hover {{ border-color: {GREEN}; }}
QComboBox QAbstractItemView {{
    background: {MIDNIGHT_2}; border: 1px solid {STEEL};
    selection-background-color: {GREEN}; selection-color: {MIDNIGHT}; outline: 0;
}}
QDoubleSpinBox {{ padding-right: 26px; }}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border; width: 22px; border: none; background: transparent;
}}
QDoubleSpinBox::up-button {{ subcontrol-position: top right; }}
QDoubleSpinBox::down-button {{ subcontrol-position: bottom right; }}
QDoubleSpinBox::up-arrow {{ image: url(@ASSETS@/up.svg); width: 10px; height: 6px; }}
QDoubleSpinBox::down-arrow {{ image: url(@ASSETS@/down.svg); width: 10px; height: 6px; }}
QComboBox::down-arrow {{ image: url(@ASSETS@/down.svg); width: 10px; height: 6px; }}
QComboBox::drop-down {{ border: none; width: 22px; }}

QListWidget {{
    background: {MIDNIGHT_2}; border: 1px solid {MIDNIGHT_3}; border-radius: 12px; padding: 6px; outline: 0;
}}
QListWidget::item {{ border-radius: 8px; padding: 6px; margin: 2px 0; }}
QListWidget::item:hover {{ background: {MIDNIGHT_3}; }}
QListWidget::item:selected {{ background: rgba(87,188,125,0.22); border: 1px solid {GREEN}; color: {MIST}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {STEEL}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {GREEN}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QProgressBar {{
    background: {MIDNIGHT_3}; border: none; border-radius: 6px; height: 10px; text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{ background: {GREEN}; border-radius: 6px; }}
QStatusBar {{ background: {MIDNIGHT}; color: #9aa3ad; border-top: 1px solid {MIDNIGHT_3}; }}
QToolTip {{ background: {MIST}; color: {MIDNIGHT}; border: none; padding: 5px; }}
QMessageBox, QDialog {{ background: {MIDNIGHT_2}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {STEEL}; background: {MIDNIGHT_3}; }}
QCheckBox::indicator:checked {{ background: {GREEN}; border-color: {GREEN}; }}
"""


def stylesheet(assets_dir: str) -> str:
    return STYLESHEET.replace("@ASSETS@", assets_dir.replace("\\", "/"))
