"""Bring-up console dialog: command builders, settings round-trip, and one
real QProcess round trip (powershell echo, exit 3) plus the workbench entry
points (「更多」menu action + settings-tab button) — all offscreen.
ICON die bin 直写（icon_burn_command / icon_die_burn.py 纯函数）同套覆盖。
"""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from PySide6.QtWidgets import QApplication, QDialog

from serial_bringup import (BringupDialog, ATOM_PYTHON, atom_burn_command,
                            atom_release_command, cygwin_path,
                            icon_burn_command, make_command, ps_command,
                            recover_argline, atom_flash_command,
                            atom_flash_env_path, atom_make_command)
import serial_bringup
import serial_gui_qt


def pump(app, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.02)


class Builders(unittest.TestCase):
    def test_cygwin_path(self):
        self.assertEqual(cygwin_path(r'C:\QUAN\Code\ATOM02_ate\ICON_DIE'),
                         '/cygdrive/c/QUAN/Code/ATOM02_ate/ICON_DIE')

    def test_ps_command_forces_utf8_and_quotes_script(self):
        program, args = ps_command(r'C:\dir with space\x.ps1', "-RepoPath 'C:\\r'")
        self.assertTrue(program.lower().endswith('powershell.exe'))
        self.assertIn('-Command', args)
        inner = args[-1]
        self.assertIn('[Console]::OutputEncoding=[System.Text.Encoding]::UTF8', inner)
        self.assertIn("& 'C:\\dir with space\\x.ps1'", inner)
        self.assertIn("-RepoPath 'C:\\r'", inner)

    def test_recover_argline_assembles_flags(self):
        line = recover_argline('C:\\repo', 'C:\\img.elf', True, False, True)
        self.assertIn("-RepoPath 'C:\\repo'", line)
        self.assertIn("-Image 'C:\\img.elf'", line)
        self.assertIn('-SkipProbe', line)
        self.assertIn('-NoRetry', line)
        self.assertNotIn('-NoConsoleCheck', line)
        probe = recover_argline('C:\\repo', probe_only=True)
        self.assertIn('-ProbeOnly', probe)
        self.assertNotIn('-Image', probe)

    def test_make_command_replicates_wrapper_env(self):
        program, args = make_command('C:\\repo', 'BURN', False, True)
        self.assertTrue(program.lower().endswith('bash.exe'))
        self.assertEqual(args[:2], ['--login', '-c'])
        cmd = args[2]
        self.assertIn('export LANG=en_US.UTF-8', cmd)
        self.assertIn("cd '/cygdrive/c/repo/ICON_DIE/validation/c/compile_without_ide'", cmd)
        self.assertIn('make clean &&', cmd)
        self.assertIn('MODE=BURN DEBUG=0', cmd)
        self.assertIn('$(nproc)', cmd)

    def test_atom_make_command_uses_32bit_softfloat_toolchain(self):
        """ATOM die 是 32 位软浮点（rv32imaxandes/ilp32）：工具链必须是
        nds32le-elf-newlib-v5（-v5d 硬浮点会链接失败），目录走 ATOM_DIE。"""
        program, args = atom_make_command('C:\\repo', 'XIP', True, True)
        self.assertTrue(program.lower().endswith('bash.exe'))
        self.assertEqual(args[:2], ['--login', '-c'])
        cmd = args[2]
        self.assertIn('nds32le-elf-newlib-v5/bin', cmd)
        self.assertNotIn('nds64le', cmd)
        self.assertNotIn('newlib-v5d', cmd)
        self.assertIn("cd '/cygdrive/c/repo/ATOM_DIE/validation/c/compile_without_ide'", cmd)
        self.assertIn('make clean &&', cmd)
        self.assertIn('MODE=XIP DEBUG=1', cmd)
        self.assertIn('$(nproc)', cmd)

    def test_atom_flash_command_assembles_flags_and_normalizes_addr(self):
        program, args = atom_flash_command(
            r'C:\repo\ATOM_DIE\validation\c\Flash Algo\target_burn_frontend.exe',
            r'C:\fw.bin', addr='0x40000',
            algorithm=r'C:\repo\ATOM_DIE\validation\c\Flash Algo\target_burn.bin',
            verify=True)
        self.assertEqual(program, r'C:\repo\ATOM_DIE\validation\c\Flash Algo\target_burn_frontend.exe')
        self.assertIn('--image', args)
        self.assertIn(r'C:\fw.bin', args)
        self.assertIn('--algorithm-bin', args)
        self.assertIn(r'C:\repo\ATOM_DIE\validation\c\Flash Algo\target_burn.bin', args)
        self.assertIn('--verify', args)
        self.assertIn('--host', args)
        self.assertIn('127.0.0.1', args)
        self.assertIn('--telnet', args)
        self.assertIn('4444', args)
        # 前端用 sscanf("0x%x") 解析：纯十进制会被静默忽略退回 0 — builder 必须规格化
        self.assertEqual(args[args.index('--addr') + 1], '0x40000')
        _, args2 = atom_flash_command(r'C:\\f.exe', r'C:\\fw.bin', addr='262144', verify=False)
        self.assertEqual(args2[args2.index('--addr') + 1], '0x40000')
        self.assertNotIn('--verify', args2)

    def test_atom_flash_env_path_prepends_cygwin_bin(self):
        """target_burn_frontend.exe 是 cygwin 构建（依赖 cygwin1.dll）：子进程
        PATH 必须前置 v532 cygwin\\bin，否则 0xC0000135 起不来（实测）。"""
        env_path = atom_flash_env_path()
        self.assertTrue(env_path.lower().endswith(r'cygwin\bin'), env_path)
        self.assertTrue(Path(env_path).is_dir(), env_path)
        self.assertTrue((Path(env_path) / 'cygwin1.dll').exists())

    def test_atom_burn_command_assembles_flags(self):
        program, args = atom_burn_command(
            r'C:\die-bringup\windows\atom_burn\atom_die_burn.py',
            bin_path=r'C:\fw.bin', addr='0xEC0000', vect='0xEC0000', die=3,
            adapter='ft232', verify=False, release=True, hold=True)
        self.assertEqual(program, 'python')
        self.assertEqual(args[0], r'C:\die-bringup\windows\atom_burn\atom_die_burn.py')
        self.assertIn('--bin', args)
        self.assertIn(r'C:\fw.bin', args)
        self.assertIn('--addr', args)
        self.assertIn('0xEC0000', args)
        self.assertIn('--vect', args)
        self.assertIn('--die', args)
        self.assertIn('3', args)
        self.assertIn('--adapter', args)
        self.assertIn('ft232', args)
        self.assertIn('--no-verify', args)
        self.assertIn('--hold-reset', args)
        self.assertNotIn('--no-release', args)
        self.assertNotIn('--release-only', args)
        self.assertNotIn('--probe-only', args)

    def test_atom_burn_command_defaults_stay_minimal(self):
        _, args = atom_burn_command(r'C:\\s.py')
        # addr 是烧录必备参数，默认 0xEC0000 恒传；其余默认（ch347/die0/校验/释放）不产生 flag
        self.assertIn('--addr', args)
        self.assertIn('0xEC0000', args)
        for flag in ('--bin', '--vect', '--die', '--adapter',
                     '--no-verify', '--no-release', '--hold-reset'):
            self.assertNotIn(flag, args)
        # vect 单独指定、die=0 默认不传；ch347 是默认适配器也不传
        _, args2 = atom_burn_command(r'C:\\s.py', addr='0x100000', vect='0xEC0000', die=0)
        self.assertIn('--addr', args2)
        self.assertIn('0x100000', args2)
        self.assertIn('--vect', args2)
        self.assertNotIn('--die', args2)
        self.assertNotIn('--adapter', args2)
        # release-only / probe-only 各自的独立开关
        _, args3 = atom_burn_command(r'C:\\s.py', release_only=True)
        self.assertIn('--release-only', args3)
        _, args4 = atom_burn_command(r'C:\\s.py', probe_only=True, release=False)
        self.assertIn('--probe-only', args4)
        self.assertIn('--no-release', args4)

    def test_icon_burn_command_assembles_flags(self):
        program, args = icon_burn_command(
            r'C:\die-bringup\windows\atom_burn\icon_die_burn.py',
            bin_path=r'C:\fw.bin', addr='0x0', adapter='ft232',
            verify=False, release=False)
        self.assertEqual(program, 'python')
        self.assertEqual(args[0], r'C:\die-bringup\windows\atom_burn\icon_die_burn.py')
        self.assertIn('--bin', args)
        self.assertIn(r'C:\fw.bin', args)
        self.assertIn('--addr', args)
        self.assertIn('0x0', args)
        self.assertIn('--adapter', args)
        self.assertIn('ft232', args)
        self.assertIn('--no-verify', args)
        self.assertIn('--no-release', args)
        self.assertNotIn('--probe-only', args)

    def test_icon_burn_command_defaults_stay_minimal(self):
        _, args = icon_burn_command(r'C:\\s.py')
        # addr 是烧录必备参数，ICON die 默认 0x0（RAM0 平铺基址）恒传；
        # 其余默认（ch347/校验/复位启动）不产生 flag
        self.assertIn('--addr', args)
        self.assertIn('0x0', args)
        for flag in ('--bin', '--adapter', '--no-verify', '--no-release', '--probe-only'):
            self.assertNotIn(flag, args)
        # probe-only 独立开关；ch347 是默认适配器不传，ft232 才传
        _, args2 = icon_burn_command(r'C:\\s.py', probe_only=True)
        self.assertIn('--probe-only', args2)
        _, args3 = icon_burn_command(r'C:\\s.py', adapter='ch347')
        self.assertNotIn('--adapter', args3)


class Ch347JtagBuilders(unittest.TestCase):
    """CH347 JTAG 调试（OpenOCD）命令构造：连接测试单发命令 + wrapper 注入 ANDES_ROOT。"""

    def test_ch347_probe_command_assembles_flags(self):
        from serial_bringup import ch347_probe_command
        program, args = ch347_probe_command(r'C:\u\CH347_Tool', r'C:\repo\v542\atom_ch347.cfg')
        self.assertEqual(program, r'C:\u\CH347_Tool\openocd\bin\openocd.exe')
        self.assertEqual(args, ['-s', r'C:\u\CH347_Tool\openocd\share\openocd\scripts',
                                '-f', r'C:\repo\v542\atom_ch347.cfg',
                                '-c', 'init', '-c', 'halt', '-c', 'reg pc', '-c', 'shutdown'])

    def test_ch347_gdb_cmdline_injects_andes_root(self):
        """wrapper 默认 ANDES_ROOT 指向 D 盘（本机不存在）：必须显式注入 v532。

        命令行必须是【字符串】（subprocess 原样传 cmd）——QProcess.startDetached
        的数组参数会对引号做 MSVC 转义（" 变 \\"），cmd 不认，wrapper 起不来
        （2026-12-04 实锤：窗口一闪而过，bat 报 not recognized）。"""
        from serial_bringup import ch347_gdb_cmdline
        cmdline, env = ch347_gdb_cmdline(r'C:\repo\v542\gdb_wrapper_ch347.bat',
                                         r'C:\repo\out\atom_emulation.elf',
                                         r'C:\Andestech\AndeSight_STD_v532')
        self.assertIsInstance(cmdline, str)
        self.assertTrue(cmdline.startswith('cmd /c call "'))
        self.assertIn('call "%s"' % r'C:\repo\v542\gdb_wrapper_ch347.bat', cmdline)
        self.assertIn('"C:\\repo\\out\\atom_emulation.elf"', cmdline)
        self.assertNotIn('\\"', cmdline)                       # 禁止 MSVC 转义形状
        self.assertNotIn('set ANDES_ROOT', cmdline)            # env 走 env，不走 cmd set
        self.assertEqual(env['ANDES_ROOT'], r'C:\Andestech\AndeSight_STD_v532')
        # elf 为空 = 裸连调试：不追加 elf 参数
        cmdline_bare, env_bare = ch347_gdb_cmdline(
            r'C:\repo\v542\gdb_wrapper_ch347.bat', '', r'C:\Andes')
        self.assertNotIn('atom_emulation.elf', cmdline_bare)
        self.assertEqual(env_bare['ANDES_ROOT'], r'C:\Andes')


class DbgBridgeBuilders(unittest.TestCase):
    """dbg 桥（共享 gdb 会话）：proc://cmd 终端桥命令拼装，stub 不真起进程。"""

    def test_dbg_bridge_command_assembles_proc_session(self):
        """dbg 桥 = proc://cmd 终端桥包同一份 gdb bat；参数与终端桥同构。"""
        from serial_bringup import (DBG_BRIDGE_CONTROL, DBG_BRIDGE_TCP,
                                    app_dir, dbg_bridge_command)
        argv, env, log_path = dbg_bridge_command(
            r'C:\repo\v542\gdb_wrapper_ch347.bat',
            r'C:\repo\out\atom_emulation.elf',
            r'C:\Andestech\AndeSight_STD_v532')
        self.assertEqual(argv[0], sys.executable)
        self.assertEqual(Path(argv[1]).name, 'shared_serial_bridge.py')  # 源码形态
        i = argv.index('--port')
        self.assertEqual(argv[i + 1], 'proc://cmd')
        self.assertEqual(argv[argv.index('--host') + 1], '127.0.0.1')
        self.assertEqual(argv[argv.index('--tcp') + 1], str(DBG_BRIDGE_TCP))       # 8892
        self.assertEqual(argv[argv.index('--control') + 1], str(DBG_BRIDGE_CONTROL))  # 8893
        proc_args = argv[argv.index('--proc-args') + 1]
        self.assertEqual(proc_args,
                         'call "%s" "%s"' % (r'C:\repo\v542\gdb_wrapper_ch347.bat',
                                             r'C:\repo\out\atom_emulation.elf'))
        self.assertNotIn('\\"', proc_args)                   # 禁止 MSVC 转义形状
        self.assertEqual(Path(argv[argv.index('--proc-cwd') + 1]),
                         Path(r'C:\repo\v542'))              # cwd = bat 目录
        self.assertEqual(Path(argv[argv.index('--log') + 1]).parent,
                         app_dir() / 'logs')
        self.assertTrue(log_path.name.startswith('dbg_bridge_'))
        self.assertTrue(log_path.name.endswith('.log'))
        self.assertEqual(env['ANDES_ROOT'], r'C:\Andestech\AndeSight_STD_v532')

    def test_dbg_bridge_command_bare_connect_and_frozen_entry(self):
        """elf 缺省 = 裸连调试；打包形态以 exe 自身 --bridge 双模式入口拉起。"""
        from serial_bringup import dbg_bridge_command
        argv, env, _ = dbg_bridge_command(r'C:\repo\v542\gdb_wrapper_ch347.bat')
        proc_args = argv[argv.index('--proc-args') + 1]
        self.assertNotIn('atom_emulation.elf', proc_args)
        self.assertTrue(proc_args.startswith('call "'))
        self.assertNotIn('ANDES_ROOT', env)                  # 未指定不注入
        with mock.patch.object(sys, 'frozen', True, create=True):
            argv_f, _, _ = dbg_bridge_command(r'C:\repo\v542\gdb_wrapper_ch347.bat')
        self.assertEqual(argv_f[:2], [sys.executable, '--bridge'])
        self.assertEqual(argv_f[2], 'bridge')


class DialogBehaviour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='bringup_test_'))
        # QMessageBox 在 offscreen 下模态阻塞等点击，全部 mock 掉（仓库既有测试同款做法）。
        self._msg_patcher = mock.patch('serial_bringup.QMessageBox')
        self._msg_patcher.start()
        self.dialog = BringupDialog(settings_path=self.tmp / 'bringup.json')

    def tearDown(self):
        if self.dialog.proc is not None:
            subprocess.run(['taskkill', '/PID', str(self.dialog.proc.processId()), '/T', '/F'],
                           creationflags=0x08000000, capture_output=True)
        self.dialog.close()
        pump(self.app, 0.1)
        self._msg_patcher.stop()

    def test_jtag_routes_listed_on_both_die_tabs(self):
        from PySide6.QtWidgets import QLabel
        routes = [w.text() for w in self.dialog.findChildren(QLabel)
                  if w.text().startswith('JTAG 路线一览')]
        self.assertEqual(len(routes), 2)                 # ICON + ATOM die 页各一条
        for text in routes:
            self.assertIn('① J-Link', text)
            self.assertIn('② CH347 + OpenOCD', text)
            self.assertIn('③ ICEman', text)

    def test_settings_roundtrip(self):
        self.dialog.repo_edit.setText(r'C:\some\repo')
        self.dialog.image_edit.setText(r'C:\some\img.elf')
        self.dialog.mode_combo.setCurrentText('BURN')
        self.dialog.ck_debug.setChecked(False)
        self.dialog.ck_auto_bridge.setChecked(False)
        self.dialog.ck_dbg_bridge.setChecked(True)
        self.dialog.flash_edit.setText(r'C:\some\flash.bin')
        self.dialog.flash_offset_edit.setText('0x40000')
        self.dialog.icon_bin_edit.setText(r'C:\some\icon_fw.bin')
        self.dialog.icon_addr_edit.setText('0x0')
        self.dialog.icon_iface_combo.setCurrentText('ft232')
        self.dialog.ck_icon_verify.setChecked(False)
        self.dialog.ck_icon_release.setChecked(False)
        self.dialog.atom_bin_edit.setText(r'C:\some\fw.bin')
        self.dialog.atom_addr_edit.setText('0x100000')
        self.dialog.atom_vect_edit.setText('0xEC0000')
        self.dialog.atom_die_spin.setValue(3)
        self.dialog.atom_iface_combo.setCurrentText('ft232')
        self.dialog.ck_atom_verify.setChecked(False)
        self.dialog.ck_atom_hold.setChecked(True)
        self.dialog.atom_mode_combo.setCurrentText('XIP')
        self.dialog.ck_atom_debug.setChecked(True)
        self.dialog.ck_atom_clean.setChecked(True)
        self.dialog.atom_flash_edit.setText(r'C:\some\atom_flash.bin')
        self.dialog.atom_flash_addr_edit.setText('0x40000')
        self.dialog.ck_atom_flash_verify.setChecked(False)
        self.dialog.ch347_elf_edit.setText(r'C:\some\atom_emulation.elf')
        self.dialog.ch347_andes_edit.setText(r'C:\Andestech\AndeSight_STD_v532')
        self.dialog.ch347_oocd_edit.setText(r'C:\Users\u\CH347_Tool')
        self.dialog._save_settings()
        again = BringupDialog(settings_path=self.tmp / 'bringup.json')
        self.assertEqual(again.repo_edit.text(), r'C:\some\repo')
        self.assertEqual(again.image_edit.text(), r'C:\some\img.elf')
        self.assertEqual(again.mode_combo.currentText(), 'BURN')
        self.assertFalse(again.ck_debug.isChecked())
        self.assertFalse(again.ck_auto_bridge.isChecked())
        self.assertTrue(again.ck_dbg_bridge.isChecked())
        self.assertEqual(again.flash_edit.text(), r'C:\some\flash.bin')
        self.assertEqual(again.flash_offset_edit.text(), '0x40000')
        self.assertEqual(again.icon_bin_edit.text(), r'C:\some\icon_fw.bin')
        self.assertEqual(again.icon_addr_edit.text(), '0x0')
        self.assertEqual(again.icon_iface_combo.currentText(), 'ft232')
        self.assertFalse(again.ck_icon_verify.isChecked())
        self.assertFalse(again.ck_icon_release.isChecked())
        self.assertEqual(again.atom_bin_edit.text(), r'C:\some\fw.bin')
        self.assertEqual(again.atom_addr_edit.text(), '0x100000')
        self.assertEqual(again.atom_vect_edit.text(), '0xEC0000')
        self.assertEqual(again.atom_die_spin.value(), 3)
        self.assertEqual(again.atom_iface_combo.currentText(), 'ft232')
        self.assertFalse(again.ck_atom_verify.isChecked())
        self.assertTrue(again.ck_atom_hold.isChecked())
        self.assertEqual(again.atom_mode_combo.currentText(), 'XIP')
        self.assertTrue(again.ck_atom_debug.isChecked())
        self.assertTrue(again.ck_atom_clean.isChecked())
        self.assertEqual(again.atom_flash_edit.text(), r'C:\some\atom_flash.bin')
        self.assertEqual(again.atom_flash_addr_edit.text(), '0x40000')
        self.assertFalse(again.ck_atom_flash_verify.isChecked())
        self.assertEqual(again.ch347_elf_edit.text(), r'C:\some\atom_emulation.elf')
        self.assertEqual(again.ch347_andes_edit.text(), r'C:\Andestech\AndeSight_STD_v532')
        self.assertEqual(again.ch347_oocd_edit.text(), r'C:\Users\u\CH347_Tool')

    def test_tabs_separate_die_sections(self):
        """共用功能留外层，die 专属功能分页：一次只见一个 die 的功能区。"""
        self.assertEqual(self.dialog.tabs.count(), 3)
        self.assertEqual(self.dialog.tabs.tabText(0), 'ICON die')
        self.assertEqual(self.dialog.tabs.tabText(1), 'ATOM die')
        self.assertEqual(self.dialog.tabs.tabText(2), '串口桥')
        # 工程目录（共用）不在任何 tab 里，ATMer/ICON 专属控件各自在自己的页
        self.assertIsNotNone(self.dialog.repo_edit.parentWidget())
        atom_page = self.dialog.tabs.widget(1)
        self.assertIn(atom_page, [w for w in self._ancestors(self.dialog.atom_bin_edit)])
        icon_page = self.dialog.tabs.widget(0)
        self.assertIn(icon_page, [w for w in self._ancestors(self.dialog.image_edit)])
        # ICON die 页新直写烧录区：bin 行 + flash 偏移行都在 ICON 页
        self.assertIn(icon_page, [w for w in self._ancestors(self.dialog.icon_bin_edit)])
        self.assertIn(icon_page, [w for w in self._ancestors(self.dialog.icon_addr_edit)])
        self.assertIn(icon_page, [w for w in self._ancestors(self.dialog.flash_offset_edit)])
        self.assertIn(icon_page, [w for w in self._ancestors(self.dialog.btn_icon_burn)])
        self.assertIn(icon_page, [w for w in self._ancestors(self.dialog.btn_icon_probe)])
        # ATOM die 页新增编译区 + flash 烧写区都在 ATOM 页
        self.assertIn(atom_page, [w for w in self._ancestors(self.dialog.atom_mode_combo)])
        self.assertIn(atom_page, [w for w in self._ancestors(self.dialog.btn_atom_build)])
        self.assertIn(atom_page, [w for w in self._ancestors(self.dialog.atom_flash_edit)])
        self.assertIn(atom_page, [w for w in self._ancestors(self.dialog.atom_flash_addr_edit)])
        self.assertIn(atom_page, [w for w in self._ancestors(self.dialog.btn_atom_flash_burn)])
        # ATOM die 页 CH347 JTAG 调试区也在 ATOM 页
        self.assertIn(atom_page, [w for w in self._ancestors(self.dialog.ch347_elf_edit)])
        self.assertIn(atom_page, [w for w in self._ancestors(self.dialog.ch347_andes_edit)])
        self.assertIn(atom_page, [w for w in self._ancestors(self.dialog.ch347_oocd_edit)])
        self.assertIn(atom_page, [w for w in self._ancestors(self.dialog.btn_ch347_probe)])
        self.assertIn(atom_page, [w for w in self._ancestors(self.dialog.btn_ch347_gdb)])

    @staticmethod
    def _ancestors(widget):
        while widget is not None:
            yield widget
            widget = widget.parentWidget()

    def test_missing_repo_warns_without_spawning(self):
        self.dialog.repo_edit.setText(r'Z:\definitely\not\here')
        self.dialog._recover()
        self.dialog._probe()
        self.dialog._build()
        self.dialog._atom_build()
        self.dialog._atom_flash_burn()
        self.dialog._ch347_probe()
        self.dialog._ch347_gdb()
        self.assertIsNone(self.dialog.proc)

    def test_ch347_probe_warns_without_openocd_or_cfg(self):
        """OpenOCD 未安装 / cfg 缺失：警告且不 spawn（QMessageBox 已被 mock）。"""
        self.dialog.ch347_oocd_edit.setText(r'Z:\no\CH347_Tool')
        self.dialog._ch347_probe()
        self.assertIsNone(self.dialog.proc)
        # OpenOCD 在但 repo 无 cfg：仍然不 spawn（用假 repo 路径）
        self.dialog.ch347_oocd_edit.setText(
            r'C:\QUAN\Agent\agent-workspace\serial-debug-offline-py310\serial-debug\.venv')
        self.dialog.repo_edit.setText(str(self.tmp))                  # tmp 下无 v542/atom_ch347.cfg
        self.dialog._ch347_probe()
        self.assertIsNone(self.dialog.proc)

    def test_ch347_gdb_spawns_detached_with_andes_root(self):
        """gdb 调试 = 新控制台窗口跑 wrapper（不占 GUI QProcess 槽）；elf 缺失降级裸连。"""
        fake_repo = self.tmp
        bat_dir = fake_repo / 'ATOM_DIE' / 'validation' / 'c' / 'compile_without_ide' / 'v542'
        bat_dir.mkdir(parents=True)
        bat = bat_dir / 'gdb_wrapper_ch347.bat'
        bat.write_text('@echo off\r\n', encoding='ascii')
        self.dialog.repo_edit.setText(str(fake_repo))
        self.dialog.ch347_elf_edit.setText(r'Z:\missing\atom_emulation.elf')
        with mock.patch('serial_bringup.subprocess.Popen') as po:
            self.dialog._ch347_gdb()
        self.assertEqual(po.call_count, 1)
        args, kwargs = po.call_args
        cmdline = args[0]
        self.assertIn('cmd /c call', cmdline)
        self.assertIn('gdb_wrapper_ch347.bat', cmdline)
        self.assertNotIn('atom_emulation.elf', cmdline)               # 缺 elf → 裸连
        self.assertEqual(kwargs['env']['ANDES_ROOT'],
                         self.dialog.ch347_andes_edit.text())
        self.assertEqual(kwargs['creationflags'], 0x10)               # CREATE_NEW_CONSOLE
        self.assertIsNone(self.dialog.proc)                            # 不占 GUI 子进程槽

    def test_dbg_bridge_checkbox_lives_on_serial_bridge_tab(self):
        """dbg 桥勾选框在「串口桥」页，默认关。"""
        from PySide6.QtWidgets import QCheckBox
        self.assertIsInstance(self.dialog.ck_dbg_bridge, QCheckBox)
        self.assertFalse(self.dialog.ck_dbg_bridge.isChecked())
        bridge_page = self.dialog.tabs.widget(2)             # 「串口桥」
        self.assertIn(bridge_page,
                      list(self._ancestors(self.dialog.ck_dbg_bridge)))

    def test_dbg_bridge_checked_routes_all_gdb_paths(self):
        """勾选 dbg 桥后四条 gdb 路线都改走 _dbg_bridge_start：
        不开独立控制台（subprocess.Popen / startDetached 均不触发）。"""
        fake_repo = self.tmp
        bat_dir = fake_repo / 'ATOM_DIE' / 'validation' / 'c' / 'compile_without_ide' / 'v542'
        bat_dir.mkdir(parents=True)
        (bat_dir / 'gdb_wrapper_ch347.bat').write_text('@echo off\r\n', encoding='ascii')
        (fake_repo / 'tools').mkdir()
        (fake_repo / 'tools' / 'gdb_debug_window.bat').write_text('@echo off\r\n', encoding='ascii')
        self.dialog.repo_edit.setText(str(fake_repo))
        self.dialog.ch347_andes_edit.setText(str(self.tmp))   # 存在性检查用
        self.dialog.ck_dbg_bridge.setChecked(True)
        with mock.patch.object(BringupDialog, '_dbg_bridge_start') as dbg, \
                mock.patch('serial_bringup.subprocess.Popen') as po, \
                mock.patch('serial_bringup.QProcess.startDetached') as sd:
            self.dialog._ch347_gdb()
            self.dialog._gdb_window()
        self.assertEqual(dbg.call_count, 2)
        self.assertFalse(po.called)
        self.assertFalse(sd.called)
        for call in dbg.call_args_list:
            self.assertIsNone(self.dialog.proc)               # 不占 GUI 子进程槽

    def test_dbg_bridge_checked_routes_icon_and_jlink_paths(self):
        """ICON CH347 / ATOM JLink 两条路线同款路由（bat 在 die-bringup 技能内）。"""
        import serial_bringup
        if not ((Path(serial_bringup.DIE_BRINGUP_WIN) / 'icon_gdb_ch347.bat').exists()
                and (Path(serial_bringup.DIE_BRINGUP_WIN) / 'atom_jlink_debug.bat').exists()):
            self.skipTest('die-bringup windows bat 不在本机，跳过')
        self.dialog.ch347_andes_edit.setText(str(self.tmp))
        self.dialog.ck_dbg_bridge.setChecked(True)
        with mock.patch.object(BringupDialog, '_dbg_bridge_start') as dbg, \
                mock.patch('serial_bringup.subprocess.Popen') as po:
            self.dialog._icon_ch347_gdb()
            self.dialog._atom_jlink_gdb()
        self.assertEqual(dbg.call_count, 2)
        self.assertFalse(po.called)

    def test_dbg_bridge_start_spawns_hidden_and_records_pid(self):
        """控制口离线：隐藏窗口拉起桥（CREATE_NO_WINDOW），pid 落 .runtime，
        控制口就绪即返回 True。全部 stub，不真起进程。"""
        import serial_bringup
        with mock.patch('serial_bringup.app_dir', return_value=self.tmp), \
                mock.patch('serial_bringup.bridge_online',
                           side_effect=[False, True]), \
                mock.patch('serial_bringup.subprocess.Popen') as po, \
                mock.patch('serial_bringup.time.sleep'):
            po.return_value = mock.Mock(pid=4321, poll=lambda: None)
            ok = self.dialog._dbg_bridge_start(self.tmp / 'any.bat',
                                               elf=r'C:\fw.elf',
                                               andes_root=str(self.tmp))
        self.assertTrue(ok)
        args, kwargs = po.call_args
        argv = args[0]
        self.assertEqual(argv[0], sys.executable)             # 源码形态
        self.assertIn('proc://cmd', argv)
        self.assertEqual(kwargs['creationflags'], serial_bringup.CREATE_NO_WINDOW)
        self.assertEqual(kwargs['env']['ANDES_ROOT'], str(self.tmp))
        self.assertEqual(kwargs['cwd'], str(self.tmp))
        pid_file = self.tmp / '.runtime' / 'bridge_dbg.pid'
        self.assertEqual(pid_file.read_text(encoding='ascii'), '4321')

    def test_dbg_bridge_start_reuses_running_bridge(self):
        """控制口已在线：直接接入，不重复拉起桥进程。"""
        with mock.patch('serial_bringup.bridge_online', return_value=True), \
                mock.patch('serial_bringup.dbg_bridge_status',
                           return_value={'connected': True, 'instance': 'live1'}), \
                mock.patch('serial_bringup.subprocess.Popen') as po:
            ok = self.dialog._dbg_bridge_start(self.tmp / 'any.bat', note='N1')
        self.assertTrue(ok)
        self.assertFalse(po.called)
        self.assertTrue(any('8892' in line and 'N1' in line
                            for line in self.dialog.log_view.toPlainText().splitlines()))

    def test_dbg_bridge_start_recycles_dead_session(self):
        """桥在线但 gdb 会话已结束（no_respawn 驻留）：service.stop 停旧桥后重新拉起。"""
        with mock.patch('serial_bringup.app_dir', return_value=self.tmp), \
                mock.patch('serial_bringup.bridge_online',
                           side_effect=[True, False, True]), \
                mock.patch('serial_bringup.dbg_bridge_status',
                           return_value={'connected': False, 'instance': 'zombie9'}), \
                mock.patch('serial_bringup.dbg_bridge_stop',
                           return_value=True) as stop, \
                mock.patch('serial_bringup.subprocess.Popen') as po, \
                mock.patch('serial_bringup.time.sleep'):
            po.return_value = mock.Mock(pid=99, poll=lambda: None)
            ok = self.dialog._dbg_bridge_start(self.tmp / 'any.bat')
        self.assertTrue(ok)
        stop.assert_called_once()
        self.assertIn('zombie9', str(stop.call_args))
        po.assert_called_once()                               # 旧桥停掉后走了正常拉起

    def test_dbg_bridge_start_recycle_failure_reports(self):
        """驻留桥 service.stop 失败：返回 False 并提示，不尝试拉起（端口必撞车）。"""
        with mock.patch('serial_bringup.bridge_online', return_value=True), \
                mock.patch('serial_bringup.dbg_bridge_status',
                           return_value={'connected': False, 'instance': 'zombie9'}), \
                mock.patch('serial_bringup.dbg_bridge_stop', return_value=False), \
                mock.patch('serial_bringup.subprocess.Popen') as po:
            ok = self.dialog._dbg_bridge_start(self.tmp / 'any.bat')
        self.assertFalse(ok)
        self.assertFalse(po.called)

    def test_dbg_bridge_status_none_keeps_direct_attach(self):
        """状态查询不可达（旧版桥/协议不识别）：保持原行为直接接入，不误杀在线会话。"""
        with mock.patch('serial_bringup.bridge_online', return_value=True), \
                mock.patch('serial_bringup.dbg_bridge_status', return_value=None), \
                mock.patch('serial_bringup.subprocess.Popen') as po:
            ok = self.dialog._dbg_bridge_start(self.tmp / 'any.bat')
        self.assertTrue(ok)
        self.assertFalse(po.called)

    def test_dbg_bridge_start_dead_process_reports_log(self):
        """桥进程秒退（如 bat 路径坏）：返回 False，不无限轮询。"""
        with mock.patch('serial_bringup.app_dir', return_value=self.tmp), \
                mock.patch('serial_bringup.bridge_online', return_value=False), \
                mock.patch('serial_bringup.subprocess.Popen') as po:
            po.return_value = mock.Mock(pid=7, poll=lambda: 1)
            ok = self.dialog._dbg_bridge_start(self.tmp / 'any.bat')
        self.assertFalse(ok)

    def test_dbg_bridge_start_auto_release_runs_before_launch(self):
        """auto_release=True：拉桥前先跑释放复位，成功后继续正常拉起。"""
        order = []
        with mock.patch('serial_bringup.app_dir', return_value=self.tmp), \
                mock.patch('serial_bringup.bridge_online',
                           side_effect=[False, True]), \
                mock.patch('serial_bringup.atom_release_reset',
                           side_effect=lambda *a, **kw: order.append('release') or
                           (True, 'Hart released ok')) as rel, \
                mock.patch('serial_bringup.subprocess.Popen',
                           side_effect=lambda *a, **kw: order.append('popen') or
                           mock.Mock(pid=5, poll=lambda: None)) as po, \
                mock.patch('serial_bringup.time.sleep'):
            ok = self.dialog._dbg_bridge_start(self.tmp / 'any.bat', auto_release=True)
        self.assertTrue(ok)
        self.assertEqual(order, ['release', 'popen'])
        self.assertEqual(rel.call_count, 1)
        self.assertTrue(any('释放完成' in line
                            for line in self.dialog.log_view.toPlainText().splitlines()))

    def test_dbg_bridge_start_auto_release_failure_aborts(self):
        """释放复位失败（CH347 缺位/被占）：返回 False，不拉桥。"""
        with mock.patch('serial_bringup.bridge_online', return_value=False), \
                mock.patch('serial_bringup.atom_release_reset',
                           return_value=(False, 'exit 3: can not open ch347')), \
                mock.patch('serial_bringup.subprocess.Popen') as po:
            ok = self.dialog._dbg_bridge_start(self.tmp / 'any.bat', auto_release=True)
        self.assertFalse(ok)
        self.assertFalse(po.called)
        text = self.dialog.log_view.toPlainText()
        self.assertTrue(any('释放失败' in line for line in text.splitlines()))
        self.assertIn('仅设 VECT+释放复位', text)

    def test_dbg_bridge_start_auto_release_skipped_on_attach(self):
        """桥已在线且有活会话：直接接入，不做释放复位（会打扰运行中的目标）。"""
        with mock.patch('serial_bringup.bridge_online', return_value=True), \
                mock.patch('serial_bringup.dbg_bridge_status',
                           return_value={'connected': True, 'instance': 'live1'}), \
                mock.patch('serial_bringup.atom_release_reset') as rel, \
                mock.patch('serial_bringup.subprocess.Popen') as po:
            ok = self.dialog._dbg_bridge_start(self.tmp / 'any.bat', auto_release=True)
        self.assertTrue(ok)
        rel.assert_not_called()
        self.assertFalse(po.called)

    def test_atom_release_command_release_only(self):
        """atom_release_command：--release-only、不写 SRAM、不带 --addr。"""
        program, args = atom_release_command(die=2)
        self.assertEqual(program, ATOM_PYTHON)
        self.assertIn('--release-only', args)
        self.assertNotIn('--bin', args)
        self.assertNotIn('--addr', args)
        self.assertIn('--die', args)

    def test_atom_flash_bad_address_warns_without_spawning(self):
        tmp_bin = self.tmp / 'flash_fw.bin'
        tmp_bin.write_bytes(b'\x00' * 16)
        self.dialog.atom_flash_edit.setText(str(tmp_bin))
        self.dialog.atom_flash_addr_edit.setText('0xZZ')
        self.dialog._atom_flash_burn()
        self.assertIsNone(self.dialog.proc)
        self.dialog.atom_flash_addr_edit.setText('0x0')
        self.dialog.atom_flash_edit.setText(r'Z:\definitely\not\here.bin')
        self.dialog._atom_flash_burn()
        self.assertIsNone(self.dialog.proc)

    def test_atom_burn_bad_address_warns_without_spawning(self):
        self.dialog.atom_addr_edit.setText('0xZZ')
        self.dialog._atom_burn()
        self.assertIsNone(self.dialog.proc)
        self.dialog.atom_addr_edit.setText('0xEC0000')
        self.dialog.atom_vect_edit.setText('not-a-number')
        self.dialog._atom_burn()
        self.assertIsNone(self.dialog.proc)

    def test_icon_burn_bad_address_warns_without_spawning(self):
        self.dialog.icon_addr_edit.setText('0xZZ')
        self.dialog._icon_burn()
        self.assertIsNone(self.dialog.proc)
        self.dialog.icon_addr_edit.setText('0x0')
        self.dialog.icon_bin_edit.setText(r'Z:\definitely\not\here.bin')
        self.dialog._icon_burn()
        self.assertIsNone(self.dialog.proc)

    def test_process_streams_log_and_exit_code(self):
        program, _ = ps_command('')
        # 同形状的 powershell 命令直接验证 QProcess 管线：stdout/stderr 流式、UTF-8、退出码。
        self.dialog._start('管线自检', program, [
            '-NoLogo', '-NoProfile', '-Command',
            "Write-Host 'BRINGUP-TEST-HELLO'; Write-Host 'BRINGUP-TEST-中文行'; "
            "[Console]::Error.WriteLine('BRINGUP-TEST-ERRLINE'); exit 3"])
        deadline = time.monotonic() + 20
        while self.dialog.proc is not None and time.monotonic() < deadline:
            pump(self.app, 0.2)
        self.assertIsNone(self.dialog.proc, 'process did not finish in 20s')
        text = self.dialog.log_view.toPlainText()
        self.assertIn('BRINGUP-TEST-HELLO', text)
        self.assertIn('BRINGUP-TEST-中文行', text)
        self.assertIn('BRINGUP-TEST-ERRLINE', text)
        self.assertIn('退出码 3', text)
        self.assertIn('失败（退出码 3）', self.dialog.status_label.text())


class WorkbenchEntryPoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        from serial_gui_qt import Workbench
        cls.Workbench = Workbench

    def test_menu_action_and_settings_button_open_dialog(self):
        tmp = Path(tempfile.mkdtemp(prefix='bringup_wb_'))
        w = self.Workbench(persist=False, settings_path=tmp / 'serial_qt_settings.json')
        w.show()
        pump(self.app, 0.3)
        w.show_bringup_console()
        pump(self.app, 0.3)
        self.assertIsNotNone(w._bringup_dialog)
        self.assertIsInstance(w._bringup_dialog, QDialog)
        self.assertTrue(w._bringup_dialog.isVisible())
        # 按钮在右侧「设置」页的 Bring-up 分区：分区默认收起，先切页并展开再断言。
        settings_tab = next(wd for wd, name in w.modules if name == '设置')
        w.inspector.setCurrentWidget(settings_tab)
        pump(self.app, 0.2)
        header, _body = w.settings_section_chrome['Bring-up']
        header.setChecked(True)
        pump(self.app, 0.1)
        self.assertTrue(w.bringup_open.isVisible())
        w._bringup_dialog.close()
        w.close()
        pump(self.app, 0.3)


class StandaloneEntry(unittest.TestCase):
    """serial_bringup_main: 独立 exe 入口（frozen 路径解析 + 离屏自检）。"""

    def test_skill_root_follows_exe_location_when_frozen(self):
        import serial_bringup
        exe = Path(tempfile.mkdtemp(prefix='bringup_frozen_')) / 'windows' / 'BringupConsole.exe'
        with mock.patch.object(serial_bringup.sys, 'frozen', True, create=True), \
             mock.patch.object(serial_bringup.sys, 'executable', str(exe)):
            self.assertEqual(serial_bringup.skill_root(), exe.parent.parent)

    def test_selftest_round_trip_reports_script_paths(self):
        import serial_bringup_main
        tmp = Path(tempfile.mkdtemp(prefix='bringup_main_'))
        self.assertEqual(serial_bringup_main.run_selftest(log_path=tmp / 'selftest.log'), 0)
        text = (tmp / 'selftest.log').read_text(encoding='utf-8')
        self.assertIn('SELFTEST PASS', text)
        self.assertIn('serial_console.ps1', text)


class IconBurnerScript(unittest.TestCase):
    """icon_die_burn.py（die-bringup 技能自包含烧录器）的纯函数回归。

    GUI 按实际解析路径 import 该脚本，验证双岛切分、10 字节帧格式、
    写完成判据（buf[9]==0）与 srstcon0 bit10 复位语义 —— 全程 fake 后端，
    不碰硬件。t1 调研点名的高危差异点（帧长/地址宽度/判据极性）在这里锁死。
    """

    @classmethod
    def setUpClass(cls):
        import serial_bringup
        script = Path(serial_bringup.icon_burn_script())
        if not script.exists():
            raise unittest.SkipTest('icon_die_burn.py 不可达: %s' % script)
        cls.script_dir = str(script.parent)
        sys.path.insert(0, cls.script_dir)
        import icon_die_burn
        cls.ib = icon_die_burn

    @classmethod
    def tearDownClass(cls):
        sys.modules.pop('icon_die_burn', None)
        if sys.path and sys.path[0] == cls.script_dir:
            sys.path.pop(0)

    # ---- fake 后端：把 SPI 帧回灌成寄存器语义 ----
    class _FakeBackend:
        name = 'ch347'

        def __init__(self, regs=None, mem=None):
            self.sent = []
            self.regs = dict(regs or {})
            self.mem = dict(mem or {})

        def write_read(self, buf, length):
            self.sent.append(list(buf))
            if buf[0] == 0xA1:
                addr = (buf[1] << 24) | (buf[2] << 16) | (buf[3] << 8) | buf[4]
                self.mem[addr] = (buf[5] << 24) | (buf[6] << 16) | (buf[7] << 8) | buf[8]
                buf[9] = 0
            elif buf[0] == 0xA0:
                addr = (buf[1] << 24) | (buf[2] << 16) | (buf[3] << 8) | buf[4]
                val = self.regs.get(addr, self.mem.get(addr, 0))
                buf[6], buf[7], buf[8], buf[9] = (
                    (val >> 24) & 0xFF, (val >> 16) & 0xFF, (val >> 8) & 0xFF, val & 0xFF)

        def close(self):
            pass

    def test_split_islands_load_layout(self):
        """LOAD-ram1 平铺 bin：代码岛截到 0x1000000 前最后非零字节（4 对齐），
        数据岛 = 文件 [0x1000000, EOF)，16MB 零洞不写。"""
        size = 0x1000000 + 0x3FFF0
        data = bytearray(size)
        data[0x54:0x58] = struct.pack('<I', 0x0102c197)
        data[0x70AB8] = 0xAA
        data[0x1000000:0x1000004] = struct.pack('<I', 0xDEADBEEF)
        data[0x103FFEC:0x103FFF0] = b'\x11\x22\x33\x44'
        islands = self.ib.split_islands(bytes(data), 0x0)
        self.assertEqual(len(islands), 2)
        self.assertEqual(islands[0][0], 0x0)
        self.assertEqual(len(islands[0][1]), 0x70ABC)
        self.assertEqual(islands[1][0], 0x1000000)
        self.assertEqual(len(islands[1][1]), 0x3FFF0)
        self.assertEqual(islands[0][1][0x54:0x58], struct.pack('<I', 0x0102c197))
        self.assertEqual(islands[1][1][-4:], b'\x11\x22\x33\x44')

    def test_split_islands_rejects_burn_and_oversized(self):
        with self.assertRaises(ValueError):
            self.ib.split_islands(bytes(0x80000), 0x0)          # BURN/紧凑 bin：无数据岛
        big = bytearray(0x1000000 + 0x90000)
        big[0x1000000] = 1
        with self.assertRaises(ValueError):
            self.ib.split_islands(bytes(big), 0x0)              # 数据岛越 RAM1

    def test_frame_format_10byte_32bit_addr(self):
        """t1 高危差异点：ICON die 帧长 10 字节、地址 32 位大端、写判据 buf[9]==0。"""
        self.assertEqual(self.ib.FRAME_CMD_LEN, 10)
        fb = self._FakeBackend()
        burner = self.ib.IconDieBurner(fb)
        self.assertTrue(burner.frame_cmd_wr(0x031E002C, 0x12345678))
        f = fb.sent[-1]
        self.assertEqual(f, [0xA1, 0x03, 0x1E, 0x00, 0x2C,
                             0x12, 0x34, 0x56, 0x78, 0x00])
        burner.frame_cmd_rd(0x30200000)
        f = fb.sent[-1]
        self.assertEqual(f[0], 0xA0)
        self.assertEqual(f[1:5], [0x30, 0x20, 0x00, 0x00])
        self.assertEqual(f[5], 0x00)

        class _DeadEcho(self._FakeBackend):
            def write_read(self, buf, length):
                self.sent.append(list(buf))
                buf[9] = 0x55 if buf[0] == 0xA1 else 0x00      # 写回显非 0 = 失败

        dead = self.ib.IconDieBurner(_DeadEcho())
        self.assertFalse(dead.frame_cmd_wr(0, 1))
        self.assertEqual(dead.wr_err_cnt, 1)

    def test_read_frame_returns_buf6_to_9(self):
        fb = self._FakeBackend(regs={0x30200000: 0xAABBCCDD})
        burner = self.ib.IconDieBurner(fb)
        self.assertEqual(burner.frame_cmd_rd(0x30200000), 0xAABBCCDD)

    def test_core_reset_bit10_semantics(self):
        """按住复位只清 bit10，释放只置 bit10，其余位保留（vendor spislv 流程）。"""
        SRSTCON0 = self.ib.SRSTCON0
        fb = self._FakeBackend(regs={SRSTCON0: 0x00000400 | 0x137})
        burner = self.ib.IconDieBurner(fb)
        burner.set_core_reset(True)                             # 按住：清 bit10
        written = fb.mem[SRSTCON0]
        self.assertEqual(written, 0x137)
        fb2 = self._FakeBackend(regs={SRSTCON0: 0x137})         # bit10=0（在复位）
        burner2 = self.ib.IconDieBurner(fb2)
        burner2.set_core_reset(False)                           # 释放：置 bit10
        self.assertEqual(fb2.mem[SRSTCON0], 0x137 | 0x400)

    def test_link_alive_uses_idrev_and_sfr(self):
        dead = self.ib.IconDieBurner(self._FakeBackend())       # 全 0 = 不通
        self.assertFalse(dead.link_alive())
        alive = self.ib.IconDieBurner(
            self._FakeBackend(regs={self.ib.UART1_IDREV: 0x00010203}))
        self.assertTrue(alive.link_alive())

    def test_wr_and_verify_islands_against_mem_die(self):
        img = bytearray(0x1000000 + 0x100)
        img[0x50:0x60] = b'\xAA\xBB\xCC\xDD' * 4
        img[0x1000000:0x1000010] = b'\x01\x02\x03\x04' * 4
        islands = self.ib.split_islands(bytes(img), 0x0)
        die = self._FakeBackend()
        burner = self.ib.IconDieBurner(die)
        burner.wr_islands(islands)
        self.assertEqual(burner.wr_err_cnt, 0)
        self.assertTrue(burner.verify_islands(islands))
        die.mem[0x1000000] = 0x99999999                         # 损坏一字节
        self.assertFalse(burner.verify_islands(islands))


class DbgSettingsHelpers(unittest.TestCase):
    """save_bringup_settings / elf 预填候选（Workbench gdb 调试桥共用）。"""

    def test_save_bringup_settings_merges_and_roundtrips(self):
        with tempfile.TemporaryDirectory() as tmp:
            sp = Path(tmp) / 'serial_bringup_settings.json'
            self.assertEqual(serial_bringup.save_bringup_settings(
                {'ch347_elf': 'C:/x/a.elf'}, settings_path=sp), sp)
            self.assertTrue(sp.exists())
            data = serial_bringup.load_bringup_settings(settings_path=sp)
            self.assertEqual(data['ch347_elf'], 'C:/x/a.elf')
            self.assertEqual(data['repo'], serial_bringup.DEFAULT_REPO)  # 默认键保留
            # 二次合并不覆盖其他键；None 值跳过
            serial_bringup.save_bringup_settings(
                {'ch347_andes': 'C:/Andes', 'ch347_elf': None}, settings_path=sp)
            data = serial_bringup.load_bringup_settings(settings_path=sp)
            self.assertEqual(data['ch347_elf'], 'C:/x/a.elf')
            self.assertEqual(data['ch347_andes'], 'C:/Andes')

    def test_dbg_default_elves_settings_then_repo_default(self):
        route = 'atom_ch347'
        # 设置键优先
        got = serial_gui_qt._dbg_default_elves(route, {'ch347_elf': 'C:/e/a.elf',
                                                       'repo': 'C:/r'})
        self.assertEqual(got[0], 'C:/e/a.elf')
        self.assertEqual(len(got), 2)  # atom 路线补 repo 派生默认
        self.assertEqual(got[1], str(Path('C:/r') / 'ATOM_DIE' / 'validation' / 'c'
                                     / 'compile_without_ide' / 'out' / 'atom_emulation.elf'))
        # 空设置：只剩 repo 派生候选（不存在则列表空）
        self.assertEqual(serial_gui_qt._dbg_default_elves(route, {}), [])
        # icon 路线不派生默认，空设置键 → 无候选
        got = serial_gui_qt._dbg_default_elves('icon_ch347', {'repo': 'C:/r'})
        self.assertEqual(got, [])


if __name__ == '__main__':
    unittest.main()
