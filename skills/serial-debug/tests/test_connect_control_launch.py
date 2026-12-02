# -*- coding: utf-8 -*-
r"""R1 实测拉起路径:connect --control 真子进程(t16 增补,关闭 t15 评审 R1)。

层定位:L1-C(真实 Windows 控制台,marker console)。与 tests/test_connect_console.py
的 S1-S5 不同点:connect 子进程**显式携带 `--control <port>`** 起真桥(临时口)——
真跑 GUI「打开交互终端」最终落到的那条命令行(服务会话 control 透传,契约 §4.4),
非 monkeypatch、非缺省巧合(S3 走的是 connect 缺省 tcp+1 命中桥缺省口)。

验收点(队长 t16 增补 ①):
- argparse 接受:真 spawn 的 connect 带 --control 存活(argparse unrecognized
  arguments 会立即以退出码 2 死亡;提示符渲染 + 尺寸同步成功即存活证据);
- 尺寸同步上报:子控制台几何 100x26 → 桥 status pty_cols/pty_rows==100/26;
- terminal.resize 生效:无 token 控制调用 → 真 ConPTY 尺寸变化并稳定
  (last-writer-wins:connect 仅在控制台尺寸变化时重发,不回写覆盖);
- status 含 pty_cols/pty_rows 字段。

时序注记(t16 门禁实测):几何改定在提示符出现**之后**施加(与 S3 同款稳定
次序)。桥 spawn 的 pty 默认 120x30,子控制台同尺寸起步;spawn 期(ConPTY/shell
初始化窗口内)改几何存在宿主侧复位竞态——t16 全量门禁两次实测 connect 侧
测得尺寸停在 120x30(15s 窗口无上报,pytest 隔离复跑 8 轮绿;提示符就绪后
改几何数十轮稳定)。生产侧 0.25s 变化复查不受影响:真实用户在 shell 运行中
改窗口尺寸即走该路径,S3/test_r1_terminal_resize 已钉住。

错误口径(按 t14 F2 修正标准):桥启动失败/端口未监听→fail(不降级 skip);
仅 AttachConsole 失败(无控制台)→skip。本文件为 t16 集成增补,独立成文件以
避免与在途任务并发编辑 tests/test_connect_console.py;事后保留为拉起路径契约
的永久回归。GUI→「打开交互终端」完整链路的其余环节(QInputDialog 弹窗、新控制台
窗口呈现、打包 exe 形态)无头环境不可测,列入 docs/test-plan.md §6 L3 实机清单。
"""
import os
import subprocess
import sys
import time
import warnings
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from console_user_driver import (  # noqa: E402
    BRIDGE_SCRIPT, ConsoleSession, wait_until)
from serial_service_client import Client  # noqa: E402

with warnings.catch_warnings():
    warnings.simplefilter('ignore')  # console marker 未注册(仓库无 pytest 配置文件)
    pytestmark = [
        pytest.mark.console,
        pytest.mark.skipif(os.name != 'nt',
                           reason='R1 拉起路径实测需要 Windows 真实控制台'),
    ]

# 与桥 spawn 缺省(120x30)、S3 场景(90x24)、resize 目标(80x25)均不同:
# status 显示这两个值只可能来自本会话 connect 的实测上报。
R1_COLS, R1_ROWS = 100, 26
RESIZE_COLS, RESIZE_ROWS = 80, 25


class ControlConnectSession(ConsoleSession):
    """R1 会话:connect 子进程显式带 --control <control>(真拉起路径)。"""

    def _spawn_child(self):
        # R1 核心:真 spawn `connect --control <port>`。argparse 不认识该旗标时
        # 子进程立即退出(码 2),后续提示符/尺寸同步断言全部落空——存活即验收。
        self.child = subprocess.Popen(
            [self.python, str(BRIDGE_SCRIPT), 'connect', '--host', '127.0.0.1',
             '--tcp', str(self.tcp), '--control', str(self.control)],
            cwd=str(self.root), creationflags=subprocess.CREATE_NEW_CONSOLE)


@pytest.fixture()
def control_launch_session():
    """桥(临时口)+ 真 connect --control 子进程 + 控制台附着(F2 修正口径)。

    几何时序(见模块 docstring 时序注记):默认 120x30 起步等提示符,提示符
    就绪后再改 100x26(S3 同款稳定次序,规避 spawn 期宿主复位竞态)。"""
    session = ControlConnectSession()
    try:
        session.start()
    except OSError as exc:
        # start() 失败时已自 close()。仅「无控制台」降级 skip(t14 F2 口径:
        # 桥启动失败/端口冲突是环境故障,skip 会制造假绿)。
        if 'AttachConsole' in str(exc):
            pytest.skip(f'真实控制台不可用: {exc}')
        pytest.fail(f'R1 桥/connect 拉起失败(不降级 skip): {exc}', pytrace=True)
    session.resize_console(R1_COLS, R1_ROWS)
    yield session
    session.close()


def _wait_pty(client, cols, rows, timeout=15):
    """轮询桥 status 至 pty 尺寸等于 (cols, rows);返回命中的 status 快照。"""
    last_status = {}

    def pty_matches():
        last_status.clear()
        last_status.update(client.call('status'))
        return (last_status.get('pty_cols') == cols
                and last_status.get('pty_rows') == rows)

    try:
        wait_until(pty_matches, timeout=timeout, interval=0.25)
    except AssertionError:
        raise AssertionError(
            f'bridge status 未达 pty {cols}x{rows};末次 status 字段='
            f'{sorted(last_status)}, pty=({last_status.get("pty_cols")},'
            f'{last_status.get("pty_rows")})')
    return last_status


def test_r1_connect_control_launch_and_size_sync(control_launch_session):
    """R1:真 spawn connect --control → argparse 接受、尺寸同步上报、status 字段齐。"""
    s = control_launch_session
    client = Client('127.0.0.1', s.control, timeout=5)
    try:
        # 提示符已就绪(存活=argparse 接受的直接证据);fixture 已把控制台改为
        # 100x26,connect 的 0.25s 变化复查应上报该实测尺寸。
        # 若 connect 死于 argparse(退出码 2),提示符不会出现(fixture 已失败),
        # 此处同步也永不命中——存活与上报互为印证。
        status = _wait_pty(client, R1_COLS, R1_ROWS)
    finally:
        client.close()
    # status 含 pty_cols/pty_rows 字段(契约 §1.6)。
    assert 'pty_cols' in status and 'pty_rows' in status, sorted(status)
    # 真 spawn 的 connect 仍存活(argparse 接受 --control 的直接判据)。
    assert s.child.poll() is None, 'connect --control 子进程不应退出'


def test_r1_terminal_resize_via_control_effective(control_launch_session):
    """R1:无 token 调 terminal.resize → 真 ConPTY 尺寸变化,connect 不回写覆盖。"""
    s = control_launch_session
    client = Client('127.0.0.1', s.control, timeout=5)
    try:
        # 前置:等 connect 的自动同步先就位(100x26),确保随后 80x25 只可能
        # 来自本测试的 terminal.resize 调用(排他归因)。
        _wait_pty(client, R1_COLS, R1_ROWS)
        # token=None:与 connect/GUI 同款无租约调用路径(分发位于 occupied 前)。
        result = client.call('terminal.resize', cols=RESIZE_COLS, rows=RESIZE_ROWS)
        assert result.get('pty_cols') == RESIZE_COLS, result
        assert result.get('pty_rows') == RESIZE_ROWS, result
        # 负断言窗口(固定等待,先例 t14 F7 评审口径):超过 connect 键盘循环
        # 0.25s 复查周期×4,其 last 仍为控制台几何 100x26(未变化不重发),
        # 不得把 80x25 回写覆盖——last-writer-wins 语义。
        time.sleep(1.0)
        status = client.call('status')
        assert (status.get('pty_cols'), status.get('pty_rows')) == (RESIZE_COLS, RESIZE_ROWS), \
            f'terminal.resize 结果被回写覆盖: pty=({status.get("pty_cols")},' \
            f'{status.get("pty_rows")}),期望 ({RESIZE_COLS},{RESIZE_ROWS})'
        # resize 未打断交互终端:connect 子进程仍存活。
        assert s.child.poll() is None, 'terminal.resize 后 connect 子进程不应退出'
    finally:
        client.close()
