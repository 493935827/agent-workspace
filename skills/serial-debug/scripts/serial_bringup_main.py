"""Standalone Bring-up console entry (PyInstaller target: BringupConsole.exe).

双击 exe（或 `python scripts/serial_bringup_main.py`）直接打开 Bring-up 控制台：
不需要 Serial Workbench 外壳，也不需要 .venv——onefile 打包自带 Python 与
PySide6。外观与工作台内嵌版完全一致（同一份 app 级 QSS/palette）；设置沿用
BringupDialog 的默认位置（源码运行 = scripts\\，exe 运行 = exe 同目录）。

用法：
    BringupConsole.exe             打开控制台
    BringupConsole.exe --selftest  离屏自检（退出码 0 = 通过，日志 .runtime\\）

打包：双击 windows\\build_exe.cmd（产物落在 dist\\ 并复制到 windows\\，不入
Git，随时可重建）。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from serial_bringup import (BringupDialog, atom_burn_script, icon_burn_script,
                            recover_ps1, serial_console_ps1, app_dir)


def _apply_dark_palette(app):
    """Dark QPalette for the standalone console.

    并行会话的界面重构（2026-12-08）把 app 级 apply_app_theme/color_aliases
    从 serial_gui_qt_prototype 移除，主题收敛进 Preview/Workbench 实例方法。
    独立控制台没有外壳窗口，这里按同一数据源（qt-preview-tokens.json 的
    aliases.colors）本地组深色 QPalette，role→alias 映射照抄 prototype
    Preview.theme() 的现行实现。
    """
    from PySide6.QtGui import QPalette, QColor
    tokens = json.loads(
        (Path(__file__).parent / 'qt-preview-tokens.json').read_text('utf-8')
    )['aliases']['colors']
    c = {name: value['dark'] for name, value in tokens.items()}
    palette = QPalette()
    for role, alias in [('Window', 'window_background'), ('WindowText', 'text_primary'),
                        ('Base', 'canvas_background'), ('AlternateBase', 'surface_secondary'),
                        ('Text', 'text_primary'), ('Button', 'surface_background'),
                        ('ButtonText', 'text_primary'), ('Highlight', 'brand_background'),
                        ('HighlightedText', 'text_on_brand'), ('PlaceholderText', 'text_secondary'),
                        ('ToolTipBase', 'tooltip_background'), ('ToolTipText', 'tooltip_foreground')]:
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(c[alias]))
    for role in [QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText, QPalette.ColorRole.WindowText]:
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(c['text_disabled']))
    app.setPalette(palette)


def build_app():
    """QApplication with Fusion + the workbench's dark palette (本地化实现)。"""
    app = QApplication.instance() or QApplication([])
    app.setStyle('Fusion')
    app.setFont(QFont('Microsoft YaHei UI', 7))
    _apply_dark_palette(app)
    return app


def selftest_log_path():
    """Log next to the program (windows\\.runtime\\), falling back to %TEMP%."""
    runtime = app_dir() / '.runtime'
    try:
        runtime.mkdir(exist_ok=True)
        return runtime / 'bringup_selftest.log'
    except OSError:
        return Path(tempfile.gettempdir()) / 'bringup_selftest.log'


def run_selftest(log_path=None):
    """Offscreen smoke test: theme, dialog construction, settings round-trip,
    and the script lookups an exe living in windows\\ must resolve."""
    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    log = Path(log_path) if log_path else selftest_log_path()
    lines = []
    try:
        app = build_app()
        settings = Path(tempfile.mkdtemp(prefix='bringup_selftest_')) / 'settings.json'
        dialog = BringupDialog(settings_path=settings)
        dialog.show()
        for _ in range(25):
            app.processEvents()
        lines.append('console script: %s' % serial_console_ps1())
        lines.append('recover script: %s' % recover_ps1())
        lines.append('atom_burn script: %s' % atom_burn_script())
        lines.append('icon_burn script: %s' % icon_burn_script())
        assert Path(serial_console_ps1()).exists(), 'serial_console.ps1 未找到'
        assert Path(recover_ps1()).exists(), 'recover_icon_sram.ps1 未找到'
        assert Path(atom_burn_script()).exists(), 'atom_die_burn.py 未找到'
        assert Path(icon_burn_script()).exists(), 'icon_die_burn.py 未找到'
        dialog._save_settings()
        assert settings.exists() and '"repo"' in settings.read_text(encoding='utf-8')
        dialog.close()
        dialog.deleteLater()
        lines.append('SELFTEST PASS')
        log.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        return 0
    except Exception:
        lines.append(traceback.format_exc())
        lines.append('SELFTEST FAIL')
        log.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        return 1


def main():
    argv = sys.argv[1:]
    if '--bridge' in argv:
        # 打包 exe 双模式入口（同 serial_gui_qt.main）：exe --bridge <shared_serial_bridge
        # 子命令…>，让 Bring-up 控制台能把自己当 dbg 桥子进程拉起（打包形态没有独立
        # 的 shared_serial_bridge.py 可跑，模块随 exe 打包）。
        if sys.stdout is None or sys.stderr is None:
            # --windowed 打包且未继承控制台时 stdio 为 None，桥模块的 print 会崩
            if sys.stdout is None:
                sys.stdout = open(os.devnull, 'w')
            if sys.stderr is None:
                sys.stderr = open(os.devnull, 'w')
        from shared_serial_bridge import build_parser
        extra = argv[argv.index('--bridge') + 1:]
        bridge_args = build_parser().parse_args(extra)
        return bridge_args.func(bridge_args)
    if '--selftest' in argv:
        return run_selftest()
    app = build_app()
    dialog = BringupDialog()
    dialog.show()
    # QDialog 的 Esc/reject 默认只隐藏窗口不退出：finished 时统一落盘设置再退出。
    dialog.finished.connect(dialog._save_settings)
    dialog.finished.connect(app.quit)
    return app.exec()


if __name__ == '__main__':
    raise SystemExit(main())
