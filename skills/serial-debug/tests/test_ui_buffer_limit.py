import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

try:
    from serial_gui_qt import Workbench, BUFFER_LIMITS, DEFAULT_OPTIONS, RECORD_LIMIT, parse_log_text
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, 'PySide6 is required for workbench integration tests')
class BufferLimitTests(unittest.TestCase):
    """「屏幕缓冲」设置项：档位控件、记录裁剪与视图块数同步。"""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make_window(self, **kwargs):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        window = Workbench(persist=False,
                           settings_path=Path(directory.name) / 'settings.json',
                           port_provider=lambda: [], **kwargs)
        self.addCleanup(window.close)
        return window

    def set_combo(self, window, limit):
        pos = window.buffer_limit.findData(limit)
        self.assertGreaterEqual(pos, 0, f'档位 {limit} 不在下拉框里')
        window.buffer_limit.blockSignals(True)
        window.buffer_limit.setCurrentIndex(pos)
        window.buffer_limit.blockSignals(False)

    def add_records(self, window, index, count):
        for i in range(count):
            window.add_record(index, 'RX', f'line-{i}\n', datetime.now())

    def test_setting_lives_in_display_section(self):
        window = self.make_window()
        self.assertIn('buffer_limit', DEFAULT_OPTIONS)
        self.assertEqual(list(BUFFER_LIMITS), [1000, 2000, 5000, 10000, 20000, 50000])
        labels = [window.buffer_limit.itemText(i) for i in range(window.buffer_limit.count())]
        datas = [window.buffer_limit.itemData(i) for i in range(window.buffer_limit.count())]
        self.assertEqual(labels, [f'{n:,} 行' for n in BUFFER_LIMITS])
        self.assertEqual(datas, list(BUFFER_LIMITS))
        layout = window.settings_sections['display']
        rows = [layout.itemAt(i).widget() for i in range(layout.count())]
        self.assertIn(window.buffer_limit.parent(), rows,
                      '屏幕缓冲下拉框应归属「显示」分区')

    def test_combo_change_trims_records_and_view(self):
        window = self.make_window()
        index = window.active
        window.options()['buffer_limit'] = 200
        self.add_records(window, index, 500)
        self.assertEqual(len(window.sessions[index]['records']), 200)
        # 切到更大档位：视图块数上限立即同步放大。
        self.set_combo(window, 1000)
        window.apply_buffer_limit()
        s = window.sessions[index]
        self.assertEqual(s['options']['buffer_limit'], 1000)
        self.assertLessEqual(len(s['records']), 1000)
        self.assertEqual(window.views[index].document().maximumBlockCount(), 1000)

    def test_add_record_uses_session_limit_not_module_default(self):
        window = self.make_window()
        index = window.active
        window.options()['buffer_limit'] = 300
        self.add_records(window, index, RECORD_LIMIT + 100)
        self.assertEqual(len(window.sessions[index]['records']), 300)

    def test_switch_restores_limit_and_applies_to_views(self):
        window = self.make_window()
        index = window.active
        # switch() 开头会先 capture_session() 把控件状态写回会话，
        # 所以合法路径是先选档位再切换：控件 → 选项 → 视图块数。
        self.set_combo(window, 1000)
        window.switch(index)
        self.assertEqual(window.buffer_limit.currentData(), 1000)
        self.assertEqual(window.options()['buffer_limit'], 1000)
        self.assertEqual(window.views[index].document().maximumBlockCount(), 1000)

    def test_restore_settings_rejects_unknown_limit(self):
        # 直接构造配置文件：非法档位回落默认值。
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        settings = Path(directory.name) / 'settings.json'
        settings.write_text(json.dumps({
            'version': 1, 'active': 0,
            'sessions': [{'port': 'COM77', 'options': {'buffer_limit': 777}}]}), encoding='utf-8')
        window = Workbench(persist=True, settings_path=settings, port_provider=lambda: [])
        self.addCleanup(window.close)
        self.assertEqual(window.sessions[0]['options']['buffer_limit'], 5000)

    def test_live_overflow_spills_to_file_and_loads_older(self):
        """实时收发超过档位：更早记录转存垫底文件，可回滚加载且文件可完整解析。"""
        window = self.make_window()
        session = window.sessions[0]
        session['options']['buffer_limit'] = 5
        for i in range(12):
            window.add_record(0, 'RX', f'行{i}\n', datetime(2026, 10, 20, 10, 0, i))
        # 内存一窗 = 最近 5 条 LOG；更早记录在垫底文件里。
        recs = [r for r in session['records'] if r['tag'] != 'SYS']
        self.assertEqual([r['text'] for r in recs], [f'行{i}\n' for i in range(7, 12)])
        h = session['backing']
        self.assertIsNotNone(h)
        self.assertTrue(h['path'].exists())
        # 垫底文件只含实记录（提示不入文件），可用 parse_log_text 完整往返。
        parsed, _stats = parse_log_text(h['path'].read_text('utf-8'), datetime(2026, 10, 20))
        self.assertEqual(len(parsed), 12)
        self.assertEqual(parsed[0]['text'], '行0\n')
        self.assertEqual(parsed[-1]['text'], '行11\n')
        # 回滚一窗：win=7，读 [2,7) = 行2..行6。
        self.assertTrue(window.load_older(0))
        recs = [r for r in session['records'] if r['tag'] != 'SYS']
        self.assertEqual([r['text'] for r in recs], [f'行{i}\n' for i in range(2, 7)])
        # 再回滚：first=max(0,2-5)=0，读 [0,2) = 行0..行1，并窗后 [0,5)。
        self.assertTrue(window.load_older(0))
        recs = [r for r in session['records'] if r['tag'] != 'SYS']
        self.assertEqual([r['text'] for r in recs], [f'行{i}\n' for i in range(0, 5)])
        self.assertFalse(window.load_older(0))

    def test_spill_notice_appended_to_session(self):
        """溢出时给会话追加 SYS 提示；提示本身受同一档位约束，会被后续记录挤掉。"""
        window = self.make_window()
        session = window.sessions[0]
        session['options']['buffer_limit'] = 5
        for i in range(6):
            window.add_record(0, 'RX', f'行{i}\n', datetime(2026, 10, 20, 10, 0, i))
        notes = [r['text'] for r in session['records'] if r['tag'] == 'SYS']
        self.assertEqual(len(notes), 1)
        self.assertIn('转存', notes[0])
        self.assertIn('history.log', notes[0])
        self.assertTrue(session['backing']['path'].exists())

if __name__ == '__main__':
    unittest.main()
