"""Vzhled TV Watch – stejný designový jazyk jako AudioForge a NewsForge (theme.py)."""
import os
import tempfile
import zlib

from .config import THEMES, ACCENTS, accent_color
from .icons import mix, on_accent


def lighten(c, amt=0.14):
    return mix(c, "#ffffff", amt)


CHECK = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M3.5 8.5l3 3 6-7" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
ARROW_R = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M6 3.5l4.5 4.5L6 12.5" fill="none" stroke="COLOR" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
ARROW_D = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M3.5 6l4.5 4.5L12.5 6" fill="none" stroke="COLOR" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'


def _asset(name, svg):
    """Uloží SVG do dočasné složky (pro url() ve stylu) a vrátí cestu."""
    d = os.path.join(tempfile.gettempdir(), "tvwatch-assets-%s" % (os.getuid() if hasattr(os, "getuid") else "win"))
    os.makedirs(d, exist_ok=True)
    stem, ext = os.path.splitext(name)
    p = os.path.join(d, "%s-%08x%s" % (stem, zlib.crc32(svg.encode()), ext))
    if not os.path.exists(p):
        with open(p, "w") as f:
            f.write(svg)
    return p.replace("\\", "/")


FONTS = '"Segoe UI Variable Text", "Segoe UI", ' if os.name == "nt" else ""


def build_style(theme, accent):
    t = dict(THEMES.get(theme, THEMES["Tmavý"]))
    t["accent"] = accent_color(theme, accent)
    if ACCENTS.get(accent):
        t["accent2"] = t["accent"]              # vlastní barva: bez přechodu
    t["stage"] = "#000000" if t.get("dark") else t["card"]      # u světlých motivů světlé pozadí videa
    css = f"""
* {{ font-family: {FONTS}"Inter", "Noto Sans", "Cantarell", "DejaVu Sans", sans-serif; }}
QWidget {{ color: {t['fg']}; font-size: 13px; }}
QMainWindow, #Root {{ background: {t['bg']}; }}
#Sidebar {{ background: {t['side']}; border-right: 1px solid {t['border']}; }}
#Brand {{ font-size: 18px; font-weight: 700; letter-spacing: .3px; }}
#BrandSub {{ color: {t['dim']}; font-size: 11px; }}
QLabel#H1 {{ font-size: 26px; font-weight: 700; }}
QLabel#H2 {{ font-size: 17px; font-weight: 600; }}
QLabel#H3 {{ font-size: 14px; font-weight: 600; }}
QLabel#Muted {{ color: {t['dim']}; }}
QLabel#Big {{ font-size: 36px; font-weight: 700; color: {t['accent']}; }}
QLabel#Caption {{ color: {t['dim']}; font-size: 11px; font-weight: 600; letter-spacing: 1px; }}
QLabel#Toast {{ background: {t['panel']}; color: {t['fg']}; border: 1px solid {t['accent']}; border-radius: 12px; padding: 12px 20px; font-weight: 600; }}
QLabel#Version {{ color: {t['dim']}; font-size: 11px; }}
#Card, #Stage {{ background: {t['panel']}; border: 1px solid {t['border']}; border-radius: 14px; }}
#Hero {{ border-radius: 18px; border: 1px solid {t['border']};
    background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {t['panel']}, stop:1 {t['card']}); }}
QPushButton {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 9px;
    padding: 8px 16px; font-weight: 600; outline: 0; }}
QPushButton:hover {{ background: {t['hover']}; }}
QPushButton:pressed {{ background: {t['border']}; }}
QPushButton:disabled {{ color: {t['dim']}; }}
QPushButton#Primary {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {t['accent']}, stop:1 {t['accent2']});
    color: {on_accent(t)}; border: none; }}
QPushButton#Primary:hover {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {lighten(t['accent'])}, stop:1 {lighten(t['accent2'])}); }}
QPushButton#Primary:disabled {{ background: {t['border']}; color: {t['dim']}; }}
QPushButton#Danger {{ background: {t['danger']}; color: white; border: none; }}
QPushButton#Danger:hover {{ background: {lighten(t['danger'], 0.12)}; }}
QPushButton#Danger:disabled {{ background: {t['border']}; color: {t['dim']}; }}
QPushButton#Ghost {{ background: transparent; border: none; color: {t['accent']}; padding: 6px 8px; }}
QPushButton#Ghost:hover {{ background: {t['hover']}; }}
QTreeWidget QPushButton#Ghost {{ padding: 0 8px; }}
QListView#Shelf {{ background: transparent; border: none; padding: 0; }}
QPushButton#Nav {{ background: transparent; border: none; border-left: 3px solid transparent; text-align: left;
    padding: 6px 14px; border-radius: 10px; color: {t['dim']}; font-weight: 600; }}
QPushButton#Nav:hover {{ background: {t['hover']}; color: {t['fg']}; }}
QPushButton#Nav:checked {{ background: {t['hover']}; color: {t['accent']}; border-left: 3px solid {t['accent']}; }}
QLineEdit, QComboBox, QSpinBox {{ background: {t['card']}; border: 1px solid {t['border']};
    border-radius: 8px; padding: 6px 9px; selection-background-color: {t['accent']}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border: 1px solid {t['accent']}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url({_asset('arrow-down.svg', ARROW_D.replace('COLOR', t['dim']))}); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {t['panel']}; border: 1px solid {t['border']};
    selection-background-color: {t['hover']}; selection-color: {t['fg']}; outline: 0; }}
QTreeWidget, QListWidget, QListView#Rows {{ background: {t['panel']}; border: 1px solid {t['border']};
    border-radius: 10px; alternate-background-color: {t['card']};
    selection-background-color: {t['hover']}; selection-color: {t['fg']}; outline: 0; }}
QTreeWidget::item {{ padding: 7px 2px; }}
QTreeWidget::item:hover {{ background: {t['hover']}; }}
QListWidget::item {{ padding: 6px; }}
QHeaderView::section {{ background: {t['panel']}; color: {t['dim']}; border: none;
    border-bottom: 1px solid {t['border']}; padding: 8px 6px; font-weight: 600; font-size: 12px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t['border']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {t['dim']}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {t['border']}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QCheckBox {{ spacing: 9px; }}
QCheckBox::indicator, QTreeView::indicator, QTableView::indicator {{ width: 16px; height: 16px; border: 2px solid {t['dim']}; border-radius: 5px; background: {t['card']}; }}
QCheckBox::indicator:hover, QTreeView::indicator:hover, QTableView::indicator:hover {{ border-color: {t['accent']}; }}
QCheckBox::indicator:checked, QTreeView::indicator:checked, QTableView::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; image: url({_asset('check.svg', CHECK)}); }}
QCheckBox::indicator:disabled, QTreeView::indicator:disabled, QTableView::indicator:disabled {{ border-color: {t['border']}; background: {t['bg']}; }}
QTreeView::branch {{ background: transparent; border-image: none; image: none; }}
QTreeView::branch:has-children:closed {{ image: url({_asset('arrow-right.svg', ARROW_R.replace('COLOR', t['dim']))}); }}
QTreeView::branch:has-children:open {{ image: url({_asset('arrow-down.svg', ARROW_D.replace('COLOR', t['dim']))}); }}
QToolTip {{ background: {t['card']}; color: {t['fg']}; border: 1px solid {t['border']}; padding: 6px; border-radius: 6px; }}
QMenu {{ background: {t['panel']}; border: 1px solid {t['border']}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 22px 7px 12px; border-radius: 6px; }}
QMenu::item:selected {{ background: {t['hover']}; }}
QMenu::separator {{ height: 1px; background: {t['border']}; margin: 5px 8px; }}
QProgressBar {{ background: {t['border']}; border: none; border-radius: 4px; height: 8px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ border-radius: 4px; background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {t['accent']}, stop:1 {t['accent2']}); }}
QDialog, QMessageBox {{ background: {t['bg']}; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: {t['dim']}; padding: 9px 16px; margin-right: 4px;
    border-bottom: 2px solid transparent; font-weight: 600; }}
QTabBar::tab:selected {{ color: {t['fg']}; border-bottom: 2px solid {t['accent']}; }}
QTabBar::tab:hover {{ color: {t['fg']}; }}
QPlainTextEdit {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 8px; padding: 6px; }}
QSplitter::handle {{ background: transparent; width: 8px; }}
QLabel#Preview {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 10px; }}
QTableView {{ background: {t['panel']}; border: 1px solid {t['border']}; border-radius: 10px;
    alternate-background-color: {t['card']}; selection-background-color: {t['hover']}; selection-color: {t['fg']};
    outline: 0; gridline-color: transparent; }}
QTableView::item {{ padding: 0 6px; border: none; }}
QTableCornerButton::section {{ background: {t['panel']}; border: none; }}
QHeaderView {{ background: transparent; }}
#Deck {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {t['panel']}, stop:1 {t['card']});
    border: 1px solid {t['border']}; border-radius: 18px; }}
QToolButton {{ background: transparent; border: none; border-radius: 9px; padding: 6px; }}
QToolButton:hover {{ background: {t['hover']}; }}
QToolButton:checked {{ background: {t['hover']}; }}
QToolButton::menu-indicator {{ image: none; }}
QToolButton#Play {{ border-radius: 23px; background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {t['accent']}, stop:1 {t['accent2']}); }}
QToolButton#Play:hover {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {lighten(t['accent'])}, stop:1 {lighten(t['accent2'])}); }}
QSlider::groove:horizontal {{ height: 5px; border-radius: 2px; background: {t['border']}; }}
QSlider::sub-page:horizontal {{ border-radius: 2px; background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {t['accent']}, stop:1 {t['accent2']}); }}
QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; background: {t['fg']}; }}
QSlider::handle:horizontal:hover {{ background: {t['accent']}; }}
QSlider#Center::sub-page:horizontal {{ background: {t['border']}; }}
QPushButton#Pad {{ border-radius: 6px; padding: 0 2px; font-size: 11px; font-weight: 700; }}
QPushButton#Chip {{ border-radius: 14px; padding: 5px 13px; color: {t['dim']}; }}
QPushButton#Chip:checked {{ background: {t['accent']}; color: {on_accent(t)}; border-color: {t['accent']}; }}

/* ---- TV Watch */
#Page {{ background: transparent; }}
QLabel {{ background: transparent; }}
QLabel#Title {{ font-size: 26px; font-weight: 700; }}
QLabel#Name {{ font-size: 19px; font-weight: 700; }}
QLabel#Sub {{ color: {t['dim']}; }}
QLabel#Hint {{ color: {t['dim']}; font-size: 12px; }}
QLabel#Rec {{ color: #ef4444; font-weight: 700; background: rgba(239,68,68,30); border-radius: 10px; padding: 5px 10px; }}
QLabel#FsTitle {{ color: white; background: rgba(10,12,20,170); border-radius: 12px; padding: 8px 14px; font-size: 16px; font-weight: 700; margin: 20px; }}
QLineEdit#Search {{ padding: 8px 10px; border-radius: 9px; }}
QPushButton[active="true"] {{ border: 1px solid {t['accent']}; color: {t['accent']}; }}
QPushButton#Icon, QPushButton#IconBox {{ background: transparent; border: none; border-radius: 9px; padding: 0;
    min-width: 36px; max-width: 36px; min-height: 36px; max-height: 36px; }}
QPushButton#Icon:hover, QPushButton#IconBox:hover {{ background: {t['hover']}; }}
QPushButton#IconBox[active="true"] {{ background: {t['hover']}; border: none; }}
QPushButton#Play {{ border: none; border-radius: 23px; padding: 0; min-width: 46px; max-width: 46px; min-height: 46px; max-height: 46px;
    background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {t['accent']}, stop:1 {t['accent2']}); }}
QPushButton#Play:hover {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {lighten(t['accent'])}, stop:1 {lighten(t['accent2'])}); }}
QPushButton#RecBtn {{ padding: 8px 14px; }}
QPushButton#RecBtn:hover {{ border-color: #ef4444; }}
QPushButton#RecOn {{ background: #dc2626; color: white; border: none; padding: 9px 15px; font-weight: 700; }}
QPushButton#Tab {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 14px; padding: 5px 12px; color: {t['dim']}; font-weight: 600; }}
QPushButton#Tab:hover {{ background: {t['hover']}; color: {t['fg']}; }}
QPushButton#Tab:checked {{ background: {t['accent']}; color: {on_accent(t)}; border-color: {t['accent']}; }}
QPushButton#LiveBtn {{ background: #dc2626; color: white; border: none; border-radius: 12px; padding: 4px 12px; font-weight: 700; }}
QLabel#LiveTag {{ color: #ef4444; font-weight: 700; font-size: 12px; padding: 0 6px; }}
QPushButton::menu-indicator {{ image: none; width: 0; }}
#Stage {{ background: {t['stage']}; border-radius: 0; border: none; }}
#Stage[idle="true"] {{ background: transparent; }}
QAbstractScrollArea::corner {{ background: transparent; border: none; }}
#Idle, #HomeHero {{ border-radius: 18px; border: 1px solid {t['border']};
    background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {t['panel']}, stop:1 {t['card']}); }}
QFrame#OverlayBar {{ background: transparent; border: none; }}
QFrame#OverlayBar[fs="true"] {{ background: rgba(14,16,24,240); border: 1px solid rgba(255,255,255,26); border-radius: 24px; }}
QFrame#OverlayBar[fs="true"] QLabel {{ color: #ffffff; }}
QFrame#OverlayBar[fs="true"] QLabel#LiveTag {{ color: #ff6b6b; }}
QFrame#OverlayBar[fs="true"] QPushButton#Icon:hover {{ background: rgba(255,255,255,36); }}
QFrame#OverlayBar[fs="true"] QPushButton#RecBtn {{ background: rgba(255,255,255,22); color: white; border: none; }}
QFrame#OverlayBar[fs="true"] QSlider::groove:horizontal {{ background: rgba(255,255,255,60); }}
QFrame#OverlayBar[fs="true"] QSlider::handle:horizontal {{ background: #ffffff; }}
QListWidget#Channels {{ background: transparent; border: none; }}
QListWidget#Channels::item {{ border: none; padding: 0; }}
QListWidget#Panel {{ padding: 6px; }}
QListWidget#Panel::item {{ padding: 9px 11px; border-radius: 8px; margin: 1px 0; }}
QListWidget#Panel::item:hover, QListWidget#Panel::item:selected {{ background: {t['hover']}; color: {t['fg']}; }}
QDateTimeEdit {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 8px; padding: 6px 9px; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}
QRadioButton {{ spacing: 8px; }}
QRadioButton::indicator {{ width: 14px; height: 14px; border-radius: 9px; border: 2px solid {t['dim']}; background: {t['card']}; }}
QRadioButton::indicator:checked {{ border: 5px solid {t['accent']}; width: 8px; height: 8px; background: white; }}
QMenu::item:disabled {{ color: {t['dim']}; }}
QVideoWidget {{ background: {t['stage']}; }}
"""
    if t.get("nacre"):
        css += f"""
#Root {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #f6f3fa, stop:0.5 #f2f4f9, stop:1 #f6f1f6); }}
"""
    return css
