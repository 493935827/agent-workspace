"""UI 几何回归：重叠 / 越界 / 零尺寸 的 offscreen 扫描（多尺寸 × 双主题）。

背景：视觉缺陷里「结构层」可以离屏自动化——控件树几何不依赖字体渲染。
本文件把 2026-12-21 探针（.tmp-ui-probe/，主会话演示）固化为常驻回归：

- 越界/裁切：可见控件 geometry 必须完整落在直接父级 rect 内；
- 兄弟重叠：同一直接父级下可见 QWidget 两两相交超过 4×4 像素即报告；
- 零尺寸：可见控件不得 0 宽/0 高。

已知豁免逐条写在 is_intentional_* 里并注明理由（有意叠层 / Qt 内部布局 /
现存待确认项）。新引入的重叠、越界或零尺寸会直接红；若属有意设计，修复判
定后加豁免条目并写明原因。QAbstractItemView 的条目控件（setItemWidget）在
离屏未布局时几何不可靠，整类排除。离屏环境无字体，文字观感类问题不在本
文件范围（真机验收见 docs/test-plan.md 第 6 节）。
"""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

try:
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import (QAbstractItemView, QApplication, QWidget)
    from serial_gui_qt import Workbench
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


def dispose_window(window):
    """Destroy a Workbench inside a long-lived QApplication (see test_ui_style)."""
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def widget_name(widget):
    """用于豁免匹配与报错信息的可读名：objectName > accessibleName > 文本。"""
    if widget.objectName():
        return widget.objectName()
    for attr in ('accessibleName', 'text', 'currentText', 'toolTip'):
        value = getattr(widget, attr, None)
        if callable(value):
            try:
                value = value()
            except Exception:
                value = None
        if value:
            return str(value)[:24]
    return ''


def is_intentional_oob(cls_name, name, parent_cls_name):
    """越界白名单：返回 True 表示该越界属已知豁免。"""
    if cls_name == 'QToolButton' and name.startswith('折叠') and parent_cls_name == 'QTabWidget':
        # QTabWidget cornerWidget 由 Qt 内部布局定位，offscreen 下 y=-1（QTabBar
        # 计算 corner widget 几何的固有行为），非本项目布局代码。
        return True
    return False


def is_intentional_overlap(cls_a, name_a, cls_b, name_b, parent_cls_name):
    """兄弟重叠白名单：返回 True 表示该重叠属有意设计/已知豁免。"""
    if '_ResizeHandle' in (cls_a, cls_b):
        # 窗口四边/四角的拖拽调尺寸手柄（类名 _ResizeHandle），有意覆盖在
        # windowFrame 上（8 对，随窗口尺寸变化）。
        return True
    if parent_cls_name == 'QWidget' and {'QLineEdit', 'QToolButton'} == {cls_a, cls_b} \
            and '命令输入' in (name_a + name_b):
        # 命令输入框右缘内嵌「历史命令」按钮的设计（窄窗口时按钮压住输入框右端）。
        return True
    if parent_cls_name == 'QWidget' and {'QLineEdit', 'QComboBox'} == {cls_a, cls_b} \
            and '命令输入' in (name_a + name_b):
        # 命令输入框右缘内嵌行尾选择器的设计（窄窗口时压住输入框右端 ≤5px）。
        return True
    return False


def is_intentional_zero(cls_name, name, size):
    """零尺寸白名单：返回 True 表示该零尺寸属已知豁免。"""
    if cls_name == 'QLabel' and size.width() == 0:
        # 现存匿名 0 宽 QLabel（高 25，主窗口内三层 QWidget 下，2026-12-21 起即
        # 存在；疑似折叠态占位。待人工确认：确认是残留应删除产品代码并移除本条）。
        return True
    return False


@unittest.skipUnless(HAVE_QT, 'PySide6 is required for workbench geometry tests')
class UiGeometryTests(unittest.TestCase):
    SIZES = [(1280, 800), (1024, 640), (880, 600)]   # 宽 / 中 / 窄（挤压布局）

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make_window(self, size):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        # command_port=0：本测试三个窗口在 addCleanup 前同时存活，固定命令口
        # 8893 会让后建实例绑定失败并经 report_error 写入宽行，触发行号/滚动条
        # 重叠误报（2026-12-23 全量门禁）。
        window = Workbench(persist=False,
                           settings_path=Path(directory.name) / 'settings.json',
                           port_provider=lambda: [], command_port=0)
        self.addCleanup(dispose_window, window)
        window.resize(*size)
        window.show()
        self.app.processEvents()
        # 重建过的条目控件走 deleteLater，先冲掉再扫，避免陈旧几何干扰。
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        return window

    def scan(self, window):
        """返回未豁免的 (越界, 兄弟重叠, 零尺寸) 故障，元素为可读描述串。"""
        viewports = {v.viewport() for v in window.findChildren(QAbstractItemView)}
        oob, overlaps, zeros = [], [], []
        widgets = [c for c in window.findChildren(QWidget) if c.isVisibleTo(window)]
        for child in widgets:
            parent = child.parentWidget()
            if parent is None or parent in viewports:
                continue   # 条目控件几何由视图布局时机决定，离屏不可靠，整类排除
            cls_name, name = type(child).__name__, widget_name(child)
            if not parent.rect().contains(child.geometry()):
                if not is_intentional_oob(cls_name, name, type(parent).__name__):
                    oob.append(f'{cls_name}({name!r}) 几何 {child.geometry()} 超出父级 '
                               f'{type(parent).__name__} rect {parent.rect()}')
            size = child.geometry().size()
            if (child.width() <= 0 or child.height() <= 0) \
                    and not is_intentional_zero(cls_name, name, size):
                zeros.append(f'{cls_name}({name!r}) 可见但尺寸为 '
                             f'{size.width()}x{size.height()}')
        for parent in {c.parentWidget() for c in widgets}:
            if parent is None or parent in viewports:
                continue
            kids = [k for k in parent.children() if isinstance(k, QWidget)
                    and k.isVisibleTo(window)]
            for i in range(len(kids)):
                for j in range(i + 1, len(kids)):
                    a, b = kids[i], kids[j]
                    inter = a.geometry() & b.geometry()
                    if inter.width() <= 4 or inter.height() <= 4:
                        continue
                    cls_a, cls_b = type(a).__name__, type(b).__name__
                    name_a, name_b = widget_name(a), widget_name(b)
                    if is_intentional_overlap(cls_a, name_a, cls_b, name_b,
                                              type(parent).__name__):
                        continue
                    overlaps.append(f'{cls_a}({name_a!r}) 与 {cls_b}({name_b!r}) 在 '
                                    f'{type(parent).__name__} 下重叠 '
                                    f'{inter.width()}x{inter.height()}')
        return oob, overlaps, zeros

    def test_layout_geometry_across_sizes_and_themes(self):
        for size in self.SIZES:
            window = self.make_window(size)
            for dark in (True, False):
                window.theme(dark)
                self.app.processEvents()
                with self.subTest(size=size, theme='dark' if dark else 'light'):
                    oob, overlaps, zeros = self.scan(window)
                    faults = ([f'[越界] {row}' for row in oob]
                              + [f'[重叠] {row}' for row in overlaps]
                              + [f'[零尺寸] {row}' for row in zeros])
                    self.assertEqual(faults, [], '发现几何缺陷')


if __name__ == '__main__':
    unittest.main()
