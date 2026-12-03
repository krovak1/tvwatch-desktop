from .config import THEMES, ACCENTS


def build_style(theme, accent):
    t = THEMES.get(theme, THEMES["Tmavý"])
    a = ACCENTS.get(accent, ACCENTS["Modrá"])
    css = """
    QWidget { color: @fg@; font-family: 'Inter','Segoe UI Variable','Segoe UI','Noto Sans',sans-serif; font-size: 13px; }
    QMainWindow, QDialog, QWidget#Root { background: @bg@; }
    QLabel { background: transparent; }
    QFrame#Sidebar { background: @panel@; border-right: 1px solid @border@; }
    QFrame#Card { background: @panel@; border: 1px solid @border@; border-radius: 18px; }
    QFrame#Segment { background: @seg@; border: 1px solid @border@; border-radius: 12px; }
    QFrame#Stage { background: #000; border: none; border-radius: 0px; }
    QLabel#Brand { font-size: 16px; font-weight: 700; letter-spacing: 0.3px; }
    QLabel#Title { font-size: 19px; font-weight: 700; }
    QLabel#Sub { color: @dim@; font-size: 12px; }
    QLabel#Hint { color: @dim@; font-size: 11px; }
    QLabel#Rec { color: #ef4444; font-weight: 700; background: rgba(239,68,68,30); border-radius: 10px; padding: 4px 10px; }
    QLabel#Chip { color: @dim@; background: @card@; border: 1px solid @border@; border-radius: 9px; padding: 2px 8px; font-size: 11px; }
    QLabel#LogoTile { background: @card@; border: 1px solid @border@; border-radius: 12px; }
    QLabel#FsTitle { color: white; background: rgba(10,12,20,170); border-radius: 12px;
        padding: 8px 14px; font-size: 16px; font-weight: 700; margin: 20px; }
    QProgressBar { background: @border@; border: none; border-radius: 2px; max-height: 4px; }
    QProgressBar::chunk { background: @accent@; border-radius: 2px; }
    QComboBox, QLineEdit, QSpinBox, QDateTimeEdit {
        background: @card@; border: 1px solid @border@; border-radius: 12px; padding: 8px 12px;
        selection-background-color: @accent@; selection-color: white; }
    QComboBox:hover, QLineEdit:hover, QSpinBox:hover, QDateTimeEdit:hover { border-color: @dim@; }
    QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDateTimeEdit:focus { border: 1px solid @accent@; }
    QLineEdit#Search { padding: 9px 12px; border-radius: 14px; }
    QComboBox::drop-down { border: 0; width: 24px; }
    QComboBox QAbstractItemView { background: @panel@; border: 1px solid @border@; border-radius: 10px;
        selection-background-color: @accent@; selection-color: white; outline: 0; padding: 4px; }
    QCheckBox { spacing: 8px; }
    QCheckBox::indicator { width: 18px; height: 18px; border-radius: 6px; border: 1px solid @border@; background: @card@; }
    QCheckBox::indicator:checked { background: @accent@; border-color: @accent@; }
    QPushButton { background: @card@; border: 1px solid @border@; border-radius: 12px; padding: 8px 14px; }
    QPushButton:hover { border-color: @dim@; background: @hover@; }
    QPushButton:pressed { background: @accent@; color: white; border-color: @accent@; }
    QPushButton:checked { background: @accent@; color: white; border-color: @accent@; }
    QPushButton[active="true"] { border: 1px solid @accent@; color: @accent@; }
    QTreeWidget#Panel { background: @panel@; border: 1px solid @border@; border-radius: 14px; padding: 6px; }
    QTreeWidget#Panel::item { padding: 5px 4px; border-radius: 7px; }
    QTreeWidget#Panel::item:selected { background: @accent@; color: white; }
    QHeaderView { background: transparent; border: none; }
    QTreeView::indicator, QListView::indicator { width: 16px; height: 16px; border-radius: 5px; border: 1px solid @dim@; background: @card@; }
    QTreeView::indicator:checked, QListView::indicator:checked { background: @accent@; border: 2px solid rgba(255,255,255,0.85); }
    QHeaderView::section { background: transparent; color: @dim@; border: none; padding: 6px; font-weight: 600; }
    QPushButton#Primary { background: @accent@; color: white; border: none; font-weight: 600; }
    QPushButton#Primary:hover { background: @accent@; border: none; }
    QPushButton#Icon { background: transparent; border: none; border-radius: 12px; padding: 0; min-width: 38px; max-width: 38px; min-height: 38px; max-height: 38px; }
    QPushButton#Icon:hover { background: @hover@; }
    QPushButton#Icon:checked { background: rgba(255,255,255,0.0); }
    QPushButton#IconBox { background: @card@; border: 1px solid @border@; border-radius: 12px; padding: 0;
        min-width: 38px; max-width: 38px; min-height: 38px; max-height: 38px; }
    QPushButton#IconBox:hover { background: @hover@; border-color: @dim@; }
    QPushButton#IconBox[active="true"] { border-color: @accent@; }
    QPushButton#Play { background: @accent@; border: none; border-radius: 23px; padding: 0;
        min-width: 46px; max-width: 46px; min-height: 46px; max-height: 46px; }
    QPushButton#Play:hover { background: @accent@; border: 2px solid rgba(255,255,255,70); }
    QPushButton#RecBtn { background: @card@; border: 1px solid @border@; border-radius: 19px; padding: 0 16px 0 12px; min-height: 38px; font-weight: 600; }
    QPushButton#RecBtn:hover { border-color: #ef4444; }
    QPushButton#RecOn { background: #dc2626; color: white; border: none; border-radius: 19px; padding: 0 16px 0 12px; min-height: 38px; font-weight: 700; }
    QPushButton#NavTab { background: transparent; border: none; border-radius: 9px; padding: 7px 16px; color: @dim@; font-weight: 600; }
    QPushButton#NavTab:hover { color: @fg@; background: transparent; }
    QPushButton#NavTab:checked { background: @card@; color: @fg@; border: 1px solid @border@; }
    QFrame#OverlayBar { background: rgba(14,16,24,240); border: 1px solid rgba(255,255,255,26); border-radius: 24px; }
    QFrame#OverlayBar QLabel { color: #ffffff; background: transparent; }
    QFrame#OverlayBar QPushButton#Icon:hover { background: rgba(255,255,255,36); }
    QFrame#OverlayBar QPushButton#RecBtn { background: rgba(255,255,255,22); color: white; border: none; }
    QFrame#OverlayBar QPushButton#RecBtn:hover { background: rgba(239,68,68,90); }
    QFrame#OverlayBar QPushButton#RecOn { background: #dc2626; color: white; border: none; }
    QFrame#OverlayBar QSlider::groove:horizontal { background: rgba(255,255,255,60); }
    QPushButton#LiveBtn { background: rgba(239,68,68,200); color: white; border: none; border-radius: 12px; padding: 4px 12px; font-weight: 700; }
    QFrame#OverlayBar QLabel#LiveTag { color: #ff6b6b; font-weight: 700; font-size: 12px; padding: 0 6px; }
    QWidget#OverlayWrap { background: transparent; }
    QPushButton#Tab { background: transparent; border: none; border-radius: 9px; padding: 7px 10px; color: @dim@; font-weight: 600; }
    QPushButton#Tab:hover { color: @fg@; background: transparent; }
    QPushButton#Tab:checked { background: @card@; color: @fg@; border: 1px solid @border@; }
    QPushButton::menu-indicator { image: none; width: 0; }
    QListWidget { background: transparent; border: none; outline: 0; }
    QListWidget::item { border: none; }
    QListWidget#Panel { background: @panel@; border: 1px solid @border@; border-radius: 14px; padding: 6px; }
    QListWidget#Panel::item { padding: 10px 12px; border-radius: 9px; margin: 1px 0; }
    QListWidget#Panel::item:hover { background: @hover@; }
    QListWidget#Panel::item:selected { background: @accent@; color: white; }
    QTabWidget::pane { border: none; }
    QTabBar::tab { background: transparent; color: @dim@; padding: 9px 16px; border-radius: 9px; margin-right: 2px; font-weight: 600; }
    QTabBar::tab:selected { background: @card@; color: @fg@; border: 1px solid @border@; }
    QTabBar::tab:hover { color: @fg@; }
    QPlainTextEdit { background: @card@; border: 1px solid @border@; border-radius: 12px; padding: 8px; }
    QRadioButton { spacing: 8px; }
    QRadioButton::indicator { width: 16px; height: 16px; border-radius: 9px; border: 1px solid @dim@; background: @card@; }
    QRadioButton::indicator:checked { background: @accent@; border: 4px solid @card@; outline: 1px solid @accent@; }
    QScrollArea { background: transparent; border: none; }
    QScrollArea > QWidget > QWidget { background: transparent; }
    QSpinBox { padding: 7px 10px; }
    QSpinBox::up-button, QSpinBox::down-button { width: 0; border: none; }
    QSlider::groove:horizontal { height: 4px; background: @border@; border-radius: 2px; }
    QSlider::sub-page:horizontal { background: @accent@; border-radius: 2px; }
    QSlider::handle:horizontal { background: white; width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; }
    QSlider::handle:horizontal:hover { width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }
    QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
    QScrollBar::handle:vertical { background: @border@; border-radius: 3px; min-height: 30px; margin: 0 2px; }
    QScrollBar::handle:vertical:hover { background: @dim@; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
    QScrollBar:horizontal { height: 0; }
    QMenu { background: @panel@; border: 1px solid @border@; border-radius: 12px; padding: 6px; }
    QMenu::item { padding: 8px 24px 8px 14px; border-radius: 8px; }
    QMenu::item:selected { background: @accent@; color: white; }
    QMenu::separator { height: 1px; background: @border@; margin: 6px 8px; }
    QToolTip { background: @panel@; color: @fg@; border: 1px solid @border@; border-radius: 6px; padding: 5px 8px; }
    QVideoWidget { background: #000; }
    """
    for k, v in t.items():
        css = css.replace("@%s@" % k, v)
    return css.replace("@accent@", a)
