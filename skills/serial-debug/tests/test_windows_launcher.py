"""HB-17 回归：windows/serial_gui.cmd 启动器必须可读失败，不静默闪退（修复 0308d3f）。

历史缺陷（0308d3f 减侧）：启动器「先 start 后验证」——旧拷贝无 .venv、PATH python
无 PySide6 时，start 的新控制台打印 ModuleNotFoundError 即闪退，双击「打开没反应」
（零反馈）。修复：先验证（入口脚本存在 + `python -c "import PySide6"` 可导入），
失败打印英文可读指引（uv venv 建库命令 / exe 替代）并 pause（窗口不闪退）、exit /b 1。

自动化布局（%TEMP% 隔离，复刻 0308d3f 交付时的失败分支验证法）：
- windows/serial_gui.cmd 原字节拷贝进 <tmp>/windows/（产品码只读；突变态下 runner
  已把产品文件临时换回缺陷态，这里拷到的即缺陷态字节——杀伤通道）；
- <tmp>/scripts/serial_gui_qt.py 占位存在（入口检查通过 → 走 PySide6 验证分支）；
- 无 <tmp>/.venv；
- PATH 首位指向一个 import PySide6 必败的真实解释器目录（首选 venv 的 base
  解释器——正是历史用户场景「PATH python 是无 PySide6 的裸解释器」；兜底用
  .NET csc 编译 exit 1 的 python.exe）。注意桩绝不能用 python.cmd/bat：批处理
  调批处理不经 call 会把控制权整个转走，启动器后续行永远不执行；
- `chcp 437 >nul & call` 前缀 = 测试环境控制（类比 QT_QPA_PLATFORM=offscreen）：
  无控制台的子进程按系统 OEM 代码页（中文系统 CP936）解析批处理字节，UTF-8 rem
  行可能破坏行结构（0308d3f 记录的编码陷阱）；指引文本按合同全 ASCII，先切单字节
  CP437 再 call 才有确定解析；
- stdin 喂入回车供 pause 消费（自动化下不等人按键）。
断言：exit 1 + `[serial_gui]` 英文指引可见。突变态（先 start）：start 立即返回
exit 0、无任何指引 → 双断言皆红。
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = SKILL_ROOT / 'windows' / 'serial_gui.cmd'


def no_pyside6_python_dir(root):
    """找一个 `python -c "import PySide6"` 必败的真实解释器目录（用户场景复刻）。

    候选顺序：venv 的 base 解释器（PySide6 只装在 venv 内，base 必败）→ PATH 上
    其他 python.exe。都带 PySide6 时用 .NET csc 编译 exit 1 的 python.exe 兜底。
    返回目录 Path 或 None。
    """
    candidates = []
    base_exe = getattr(sys, '_base_executable', None) or (Path(sys.base_prefix) / 'python.exe')
    if Path(base_exe).name.lower() == 'python.exe':
        candidates.append(Path(base_exe).parent)
    for entry in os.environ.get('PATH', '').split(os.pathsep):
        directory = Path(entry)
        if (directory / 'python.exe').is_file() and directory not in candidates:
            candidates.append(directory)
    for directory in candidates:
        exe = directory / 'python.exe'
        try:
            probe = subprocess.run([str(exe), '-c', 'import PySide6'],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if probe.returncode != 0:
            return directory
    windir = Path(os.environ.get('SystemRoot', r'C:\Windows'))
    for bit in ('Framework64', 'Framework'):
        csc = windir / 'Microsoft.NET' / bit / 'v4.0.30319' / 'csc.exe'
        if not csc.is_file():
            continue
        stub = root / 'stub_bin'
        stub.mkdir(exist_ok=True)
        (stub / 'pyside_stub.cs').write_text(
            'static class Stub { static int Main(string[] a) { return 1; } }')
        out = stub / 'python.exe'
        build = subprocess.run([str(csc), '/nologo', '/out:' + str(out), str(stub / 'pyside_stub.cs')],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        if build.returncode == 0 and out.is_file():
            return stub
    return None


@unittest.skipUnless(sys.platform.startswith('win'),
                     'cmd.exe launcher regression requires Windows')
class WindowsLauncherFailureTests(unittest.TestCase):
    def build_layout(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / 'windows').mkdir()
        (root / 'scripts').mkdir()
        (root / 'windows' / 'serial_gui.cmd').write_bytes(LAUNCHER.read_bytes())
        (root / 'scripts' / 'serial_gui_qt.py').write_text(
            '# entry stub: exists only so the launcher entry check passes\n',
            encoding='utf-8')
        return root

    def run_launcher(self, root, python_dir):
        env = dict(os.environ)
        env['PATH'] = str(python_dir) + os.pathsep + env.get('PATH', '')
        batch = root / 'windows' / 'serial_gui.cmd'
        # 见模块 docstring：chcp 437 是测试环境控制，非产品行为改动。这里按整串
        # 命令行传给 CreateProcess（绕开 subprocess list 形式的引号改写），cmd /c
        # 收到的即 `chcp 437 >nul & call "<batch>"`。
        comspec = os.environ.get('ComSpec', 'cmd.exe')
        command_line = f'"{comspec}" /d /c chcp 437 >nul & call "{batch}"'
        try:
            proc = subprocess.run(command_line, cwd=str(root), env=env,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  input=b'\r\n', timeout=120)  # input 隐含 stdin=PIPE：喂回车给 pause
        except subprocess.TimeoutExpired:
            self.fail('serial_gui.cmd did not finish within 120s '
                      '(pause consumed no stdin / start hung)')
        return proc.returncode, proc.stdout

    def test_no_venv_no_pyside6_fails_loudly_with_guidance(self):
        """无 .venv + PATH python 无 PySide6：必须 exit 1 且英文指引可见（不闪退）。"""
        root = self.build_layout()
        python_dir = no_pyside6_python_dir(root)
        self.assertIsNotNone(
            python_dir,
            'no PySide6-less python candidate found and no csc to build a stub; '
            'cannot simulate the historical broken layout')
        rc, out = self.run_launcher(root, python_dir)
        text = out.decode('utf-8', 'replace')
        self.assertEqual(1, rc,
                         f'launcher must exit 1 after failed validation, '
                         f'got rc={rc}; output={text[:400]!r}')
        self.assertIn('[serial_gui]', text, 'guidance must be printed, not a silent flash')
        self.assertIn('PySide6 not available', text)
        self.assertIn('uv venv', text, 'guidance must name the repo-local venv setup')
        self.assertIn('SerialWorkbench.exe', text, 'guidance must name the packaged fallback')


if __name__ == '__main__':
    unittest.main()
