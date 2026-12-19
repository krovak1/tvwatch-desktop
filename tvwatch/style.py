"""Vzhled TV Watch – stejný designový jazyk jako Stahovač, Strážce a Čistič
(boční navigace s akcentovým proužkem, karty se zaoblenými rohy, motivy Tmavý / Světlý / Mušle)."""
from .config import THEMES, ACCENTS, accent_color


def build_style(theme, accent):
    t = dict(THEMES.get(theme, THEMES["Tmavý"]))
    acc = accent_color(theme, accent)
    t["accent"] = acc
    t["stage"] = "#000000" if t.get("dark") else t["card"]      # u světlých motivů světlé pozadí videa
    if ACCENTS.get(accent):
        t["accent2"] = acc                      # vlastní barva: bez přechodu
    css = """
    QWidget { color: @fg@; font-family: 'Inter','Segoe UI Variable','Segoe UI','Noto Sans','Cantarell','DejaVu Sans',sans-serif; font-size: 13px; }
    QMainWindow, QDialog, QWidget#Root, QMessageBox { background: @bg@; }
    QLabel { background: transparent; }

    /* ---- boční navigace (jako Strážce) */
    QFrame#Sidebar { background: @side@; border-right: 1px solid @border@; }
    QFrame#Sidebar QLabel { background: transparent; }
    QLabel#Brand { font-size: 18px; font-weight: 700; letter-spacing: 0.3px; }
    QLabel#BrandSub { color: @dim@; font-size: 11px; }
    QLabel#Section { color: @dim@; font-size: 11px; font-weight: 700; letter-spacing: 1px; }

    /* ---- karty a panely */
    QFrame#ChanPanel { background: @panel@; border: 1px solid @border@; border-radius: 14px; }
    QFrame#ChanPanel QLabel { background: transparent; }
    QFrame#Card { background: @panel@; border: 1px solid @border@; border-radius: 14px; }
    QFrame#Segment { background: @seg@; border: 1px solid @border@; border-radius: 10px; }
    QFrame#Stage { background: @stage@; border: none; border-radius: 0px; }
    QFrame#Hline { background: @border@; border: none; max-height: 1px; min-height: 1px; }

    QLabel#Title { font-size: 19px; font-weight: 700; }
    QLabel#Sub { color: @dim@; font-size: 12px; }
    QLabel#Hint { color: @dim@; font-size: 11px; }
    QLabel#Rec { color: #ef4444; font-weight: 700; background: rgba(239,68,68,30); border-radius: 10px; padding: 4px 10px; }
    QLabel#Chip { color: @dim@; background: @card@; border: 1px solid @border@; border-radius: 9px; padding: 2px 8px; font-size: 11px; }
    QLabel#LogoTile { background: @card@; border: 1px solid @border@; border-radius: 12px; }
    QLabel#FsTitle { color: white; background: rgba(10,12,20,170); border-radius: 12px;
        padding: 8px 14px; font-size: 16px; font-weight: 700; margin: 20px; }

    QProgressBar { background: @card@; border: none; border-radius: 3px; max-height: 6px; }
    QProgressBar::chunk { border-radius: 3px; background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 @accent@, stop:1 @accent2@); }

    /* ---- vstupy */
    QComboBox, QLineEdit, QSpinBox, QDateTimeEdit {
        background: @card@; border: 1px solid @border@; border-radius: 9px; padding: 7px 10px;
        selection-background-color: @accent@; selection-color: white; }
    QComboBox:hover, QLineEdit:hover, QSpinBox:hover, QDateTimeEdit:hover { border-color: @dim@; }
    QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDateTimeEdit:focus { border: 1px solid @accent@; }
    QLineEdit#Search { padding: 8px 12px; border-radius: 16px; }
    QComboBox::drop-down { border: 0; width: 24px; }
    QComboBox QAbstractItemView { background: @panel@; border: 1px solid @border@; border-radius: 10px;
        selection-background-color: @hover@; selection-color: @fg@; outline: 0; padding: 4px; }
    QCheckBox { spacing: 9px; }
    QCheckBox::indicator { width: 16px; height: 16px; border-radius: 5px; border: 2px solid @dim@; background: transparent; }
    QCheckBox::indicator:checked { background: @accent@; border-color: @accent@; }
    QRadioButton { spacing: 8px; }
    QRadioButton::indicator { width: 16px; height: 16px; border-radius: 9px; border: 1px solid @dim@; background: @card@; }
    QRadioButton::indicator:checked { background: @accent@; border: 4px solid @card@; outline: 1px solid @accent@; }
    QPlainTextEdit { background: @card@; border: 1px solid @border@; border-radius: 9px; padding: 8px; }
    QSpinBox { padding: 7px 10px; }
    QSpinBox::up-button, QSpinBox::down-button { width: 0; border: none; }

    /* ---- tlačítka */
    QPushButton { background: @card@; border: 1px solid @border@; border-radius: 9px; padding: 8px 16px; font-weight: 600; }
    QPushButton:hover { background: @hover@; }
    QPushButton:pressed { background: @border@; }
    QPushButton:checked { background: @sel@; border-color: @accent@; }
    QPushButton:disabled { color: @dim@; }
    QPushButton[active="true"] { border: 1px solid @accent@; color: @accent@; }
    QPushButton#Primary { color: white; border: none; background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 @accent@, stop:1 @accent2@); }
    QPushButton#Primary:hover { background: @accent@; }
    QPushButton#Icon { background: transparent; border: 1px solid transparent; border-radius: 9px; padding: 0;
        min-width: 38px; max-width: 38px; min-height: 38px; max-height: 38px; }
    QPushButton#Icon:hover { background: @hover@; border-color: @border@; }
    QPushButton#Icon:checked { background: transparent; border-color: transparent; }
    QPushButton#IconBox { background: @card@; border: 1px solid @border@; border-radius: 9px; padding: 0;
        min-width: 38px; max-width: 38px; min-height: 38px; max-height: 38px; }
    QPushButton#IconBox:hover { background: @hover@; border-color: @dim@; }
    QPushButton#IconBox[active="true"] { border-color: @accent@; }
    QPushButton#Play { border: none; border-radius: 23px; padding: 0; min-width: 46px; max-width: 46px; min-height: 46px; max-height: 46px;
        background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 @accent@, stop:1 @accent2@); }
    QPushButton#Play:hover { border: 2px solid rgba(255,255,255,70); }
    QPushButton#RecBtn { background: @card@; border: 1px solid @border@; border-radius: 19px; padding: 0 16px 0 12px; min-height: 38px; font-weight: 600; }
    QPushButton#RecBtn:hover { border-color: #ef4444; }
    QPushButton#RecOn { background: #dc2626; color: white; border: none; border-radius: 19px; padding: 0 16px 0 12px; min-height: 38px; font-weight: 700; }
    QPushButton#Tab { background: transparent; border: none; border-radius: 8px; padding: 7px 10px; color: @dim@; font-weight: 600; }
    QPushButton#Tab:hover { color: @fg@; background: @hover@; }
    QPushButton#Tab:checked { background: @panel@; color: @fg@; border: 1px solid @border@; }
    QPushButton#LiveBtn { background: rgba(239,68,68,200); color: white; border: none; border-radius: 12px; padding: 4px 12px; font-weight: 700; }
    QPushButton::menu-indicator { image: none; width: 0; }

    /* ---- ovládání přes video */
    QFrame#OverlayBar { background: rgba(14,16,24,240); border: 1px solid rgba(255,255,255,26); border-radius: 24px; }
    QFrame#OverlayBar QLabel { color: #ffffff; background: transparent; }
    QFrame#OverlayBar QPushButton#Icon:hover { background: rgba(255,255,255,36); border-color: transparent; }
    QFrame#OverlayBar QPushButton#RecBtn { background: rgba(255,255,255,22); color: white; border: none; }
    QFrame#OverlayBar QPushButton#RecBtn:hover { background: rgba(239,68,68,90); }
    QFrame#OverlayBar QPushButton#RecOn { background: #dc2626; color: white; border: none; }
    QFrame#OverlayBar QSlider::groove:horizontal { background: rgba(255,255,255,60); }
    QFrame#OverlayBar QLabel#LiveTag { color: #ff6b6b; font-weight: 700; font-size: 12px; padding: 0 6px; }
    QWidget#OverlayWrap { background: transparent; }

    /* ---- seznamy, stromy, záložky */
    QTreeWidget#Panel { background: @panel@; border: 1px solid @border@; border-radius: 12px; padding: 6px; outline: 0; }
    QTreeWidget#Panel::item { padding: 5px 4px; border-radius: 7px; }
    QTreeWidget#Panel::item:selected { background: @sel@; color: @fg@; }
    QHeaderView { background: transparent; border: none; }
    QHeaderView::section { background: transparent; color: @dim@; border: none; border-bottom: 1px solid @border@; padding: 6px; font-weight: 600; font-size: 12px; }
    QTreeView::indicator, QListView::indicator { width: 16px; height: 16px; border-radius: 5px; border: 2px solid @dim@; background: transparent; }
    QTreeView::indicator:checked, QListView::indicator:checked { background: @accent@; border-color: @accent@; }
    QListWidget { background: transparent; border: none; outline: 0; }
    QListWidget::item { border: none; }
    QListWidget#Panel { background: @panel@; border: 1px solid @border@; border-radius: 12px; padding: 6px; }
    QListWidget#Panel::item { padding: 10px 12px; border-radius: 8px; margin: 1px 0; }
    QListWidget#Panel::item:hover { background: @hover@; }
    QListWidget#Panel::item:selected { background: @sel@; color: @fg@; }
    QTabWidget::pane { border: none; }
    QTabBar::tab { background: transparent; color: @dim@; padding: 8px 16px; margin-right: 4px; border-bottom: 2px solid transparent; font-weight: 600; }
    QTabBar::tab:selected { color: @fg@; border-bottom: 2px solid @accent@; }
    QTabBar::tab:hover { color: @fg@; }
    QTabBar QToolButton { background: @card@; border: 1px solid @border@; border-radius: 6px; margin: 2px; }
    QTabBar QToolButton:hover { background: @hover@; }
    QScrollArea { background: transparent; border: none; }
    QScrollArea > QWidget > QWidget { background: transparent; }

    /* ---- posuvníky */
    QSlider::groove:horizontal { height: 4px; background: @border@; border-radius: 2px; }
    QSlider::sub-page:horizontal { background: @accent@; border-radius: 2px; }
    QSlider::handle:horizontal { background: white; width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; }
    QSlider::handle:horizontal:hover { width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }
    QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
    QScrollBar::handle:vertical { background: @border@; border-radius: 4px; min-height: 30px; }
    QScrollBar::handle:vertical:hover { background: @dim@; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
    QScrollBar:horizontal { height: 0; }

    /* ---- nabídky */
    QMenu { background: @panel@; border: 1px solid @border@; border-radius: 10px; padding: 6px; }
    QMenu::item { padding: 7px 24px 7px 12px; border-radius: 6px; }
    QMenu::item:selected { background: @hover@; color: @fg@; }
    QMenu::item:disabled { color: @dim@; }
    QMenu::separator { height: 1px; background: @border@; margin: 5px 8px; }
    QToolTip { background: @card@; color: @fg@; border: 1px solid @border@; border-radius: 6px; padding: 5px 8px; }
    QVideoWidget { background: @stage@; }
    """
    if t.get("nacre"):
        css += """
    QWidget#Root { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #f6f3fa, stop:0.5 #f2f4f9, stop:1 #f6f1f6); }
    QFrame#Sidebar { background: qlineargradient(x1:0,y1:0,x2:0.4,y2:1, stop:0 #f3effa, stop:0.45 #e9eef8, stop:0.8 #f1eaf3, stop:1 #ebe8f5);
        border-right: 1px solid @border@; }
    QPushButton#Primary, QPushButton#Play { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #2f3a78, stop:0.55 @accent@, stop:1 @accent2@); }
    QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 @accent@, stop:0.5 #6d8fd0, stop:1 @accent2@); }
    """
    for k, v in t.items():
        css = css.replace("@%s@" % k, str(v))
    return css
