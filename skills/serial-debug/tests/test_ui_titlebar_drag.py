"""标题栏拖拽死区回归（HB-07，修复 998c023：DragMenuBar/DragStrip 空白区转 begin_window_move）。

历史缺陷（998c023 减侧）：QMenuBar 默认 MinimumExpanding 水平铺宽超过可见菜单项
（真机实测 496px laid vs 321px hint），空白区 mousePressEvent 被 QMenuBar 就地吞掉，
无边框窗口在「菜单右侧空白」拖不动（tools/serial-gui-drag-repro/drag_repro7.py 判定表
✗ 行：press_menubar=1、moved=[0,0]）；其下的会话标签行空白也不是拖拽目标。修复：
DragMenuBar/DragStrip 把空白区按下交给 begin_window_move（最大化先还原再跟手），
菜单项本体照常打开（smoke_after_fix.py 四条按下路径）。

离屏回归手法（真键序注入，仿 smoke_after_fix.py）：QMouseEvent MouseButtonPress 逐点
注入 + spy 模块级 begin_window_move ——
- 菜单栏铺宽死区（HB-07 主诉）：空白区按下必须路由到拖拽；突变态
  （recipes HB-07 把 menu = DragMenuBar() 退回 QMenuBar()）类型回退 + spy 零调用 → 红；
- 标签行空白（998c023 第二处）：DragStrip 承载的标签行空白按下同样必须路由；
- 菜单项本体按下不得触发拖拽（actionAt 非 None → 走 QMenuBar 原路径）。

离屏注记：offscreen 平台不支持 propagateSizeHints，菜单栏 laid width == sizeHint
（真机的 496>321 铺宽不复现），故不断言「laid>hint」前提，改以扫描确定 actionAt
为 None 的空白点（真机死区与条目间隙同受 DragMenuBar 的同一路由谓词管辖）；
铺宽前提本身由 drag_repro7 判定表留档。
"""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

try:
    from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication, QMenuBar
    import serial_gui_qt_prototype as proto
    from serial_gui_qt import Workbench
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


def dispose_window(window):
    """Destroy a Workbench inside a long-lived QApplication (see test_ui_style)."""
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@unittest.skipUnless(HAVE_QT, 'PySide6 is required for workbench integration tests')
class TitleBarDragTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make_window(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        # 全程 patch _shell_runtime_dir（test_ui_conpty_render 既有纪律：防异步 pid
        # 写落进真实 windows/.runtime）。
        runtime = Path(directory.name) / 'runtime'
        patcher = mock.patch('serial_gui_qt._shell_runtime_dir', return_value=runtime)
        patcher.start()
        self.addCleanup(patcher.stop)
        window = Workbench(persist=False,
                           settings_path=Path(directory.name) / 'settings.json',
                           port_provider=lambda: [])
        self.addCleanup(dispose_window, window)
        window.resize(1150, 760)   # 足够宽，铺出菜单栏右侧空白死区
        window.show()
        self.app.processEvents()
        return window

    def press(self, widget, local):
        event = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(local),
                            QPointF(widget.mapToGlobal(local)),
                            Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                            Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(widget, event)

    def spy_window_move(self):
        """把模块级 begin_window_move 换成计数桩（headless 下 startSystemMove 无窗口
        管理器可谈；路由事实——谁收到按下——才是 998c023 的修复合同）。"""
        calls = []
        patcher = mock.patch.object(proto, 'begin_window_move',
                                    lambda widget, event: calls.append(type(widget).__name__))
        patcher.start()
        self.addCleanup(patcher.stop)
        return calls

    def menubar(self, window):
        bars = window.title_strip.findChildren(QMenuBar)
        self.assertTrue(bars, 'title strip must host a menu bar')
        return bars[0]

    def blank_point(self, bar):
        """自右向左扫描第一个 actionAt 为 None 的空白点（确定性、免铺宽前提）。"""
        for x in range(bar.width() - 2, 0, -2):
            point = QPoint(x, bar.height() // 2)
            if bar.actionAt(point) is None:
                return point
        self.fail('no blank point on the menu bar; dead-zone premise broken')

    def test_hb07_menubar_blank_area_routes_press_to_window_move(self):
        """菜单栏空白区（MinimumExpanding 铺宽死区的路由合同）按下必须转交
        begin_window_move。

        突变态（HB-07 配方：menu = DragMenuBar() → QMenuBar()）：类型回退为
        DragMenuBar 的祖先、空白区按下被 QMenuBar 就地吞掉、spy 零调用——
        即 drag_repro7 判定表的 ✗ 行（窗口拖不动的死区）。
        """
        window = self.make_window()
        bar = self.menubar(window)
        self.assertIsInstance(bar, proto.DragMenuBar,
                              'menu bar must be the drag-capable DragMenuBar (998c023)')
        blank = self.blank_point(bar)
        self.assertIsNone(bar.actionAt(blank), 'press point must be blank menu-bar space')
        calls = self.spy_window_move()
        self.press(bar, blank)
        self.assertEqual(calls, ['DragMenuBar'],
                         'blank-area press must route to begin_window_move')

    def test_hb07_tab_row_blank_area_routes_press_to_window_move(self):
        """标签行空白（998c023 第二处）：DragStrip 承载的标签行空白按下必须可拖。

        修复前标签行宿主是普通 QWidget+QHBoxLayout，空白处按下无处转发。
        """
        window = self.make_window()
        tab_row = window.tabs.parentWidget()
        self.assertIsInstance(tab_row, proto.DragStrip,
                              'session tab row must be hosted by DragStrip (998c023)')
        blank = QPoint(tab_row.width() - 60, tab_row.height() // 2)
        self.assertIsNone(tab_row.childAt(blank), 'press point must be blank tab-row space')
        calls = self.spy_window_move()
        self.press(tab_row, blank)
        self.assertEqual(calls, ['DragStrip'],
                         'tab-row blank press must route to begin_window_move')

    def test_hb07_menu_item_press_does_not_drag(self):
        """菜单项本体按下仍走 QMenuBar 原路径（actionAt 非 None → super()）。

        死区接管不得吞掉菜单：点在真实菜单项上必须不触发拖拽（菜单照常打开）。
        """
        window = self.make_window()
        bar = self.menubar(window)
        rect = bar.actionGeometry(bar.actions()[0])
        calls = self.spy_window_move()
        self.press(bar, rect.center())
        self.assertEqual(calls, [], 'press on a real menu item must not start a window drag')


if __name__ == '__main__':
    unittest.main()
