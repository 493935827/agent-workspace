# -*- coding: utf-8 -*-
r"""L1-C 真实用户控制台测试(契约 §5.1;marker console;非 Windows/无控制台 skip)。

五个场景断言的是 ReadConsoleOutput 读回的屏幕单元格(VT 解释后用户实际所见),
不是原始字节流;桥与 connect 客户端在测试内自起自停(临时端口;进程级零残留,
临时日志目录尽力清理——OpenConsole/ConPTY 句柄迟释竞态,评审 F5)。

交付记录(2026-12-02 本机实测,缺陷未修基线,`pytest tests/test_connect_console.py -q`
结果 `3 passed, 2 failed`;修复后由 t12 verify-connect 转绿):

- S1 test_s1_per_key_single_echo:绿。逐键注入 z/q,提示符行恰一次 `zq`、光标紧随
  行尾。默认控制台几何(120x30)与 pty(--proc-cols 120 --proc-rows 30)匹配 +
  Win11 默认终端解释 VT → 整行差分重绘落在正确单元格(与 repro-findings §3 一致)。
- S2 test_s2_backspace_deletes_single_char:红。屏幕实锤:一次 BS 后提示符行回到
  `PS D:\...>`,zq 整行消失(一次退格删除两个字符)。红因→契约 §3(退格双删
  微实验载体,根因 t11 定案)、AC2。
- S3 test_s3_console_geometry_mismatch_resync:红。缩窗 90x24 成功(驱动层验证),
  但 bridge status 无 pty_cols/pty_rows 字段(末次 status 字段清单见失败信息),
  connect 亦无 VT/尺寸上报链路。红因→契约 §1.1-1.6(terminal.resize/状态字段)、
  §2.1-2.4(connect VT+尺寸同步),AC3/AC5。
- S4 test_s4_enter_submits_and_prompt_returns:绿。`echo zq`+CR 后输出行恰为
  `zq`、提交行与所键一致、下方新提示符(repro-findings §2.4)。
- S5 test_s5_driver_sanity_and_cleanup:绿。读屏形状(rows==height、行长≤宽)、
  type_keys 往返生效;close() 后 connect 子进程与 bridge 进程均终止、
  控制台附着恢复(console_restored)。

运行环境注意:本层真实控制台,跑全套时请勿加 `-s`(pytest 默认捕获与
FreeConsole/AttachConsole 切换不冲突);每次场景起独立桥+connect(约 10s/场景)。
"""
import os
import sys
import warnings
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from console_user_driver import (  # noqa: E402
    BridgeStartupError, ConsoleSession, ConsoleUnavailableError,
    cursor_row, format_screen, wait_until)
from serial_service_client import Client  # noqa: E402

with warnings.catch_warnings():
    warnings.simplefilter('ignore')  # console marker 未注册(仓库无 pytest 配置文件)
    pytestmark = [
        pytest.mark.console,
        pytest.mark.skipif(os.name != 'nt',
                           reason='L1-C 真实控制台层需要 Windows 控制台'),
    ]

KEY_TIMEOUT = 10


@pytest.fixture()
def console_session():
    """每场景独立的桥+connect+控制台会话。

    skip 仅用于「控制台环境不可用」(非 Windows 语义的 Windows 等价项);
    桥启动失败(端口冲突/早退/控制口不可达)是真实故障,必须 fail 并附
    诊断,不得吞成 skip 制造假绿向量(评审 F2)。"""
    session = ConsoleSession()
    try:
        session.start()
    except ConsoleUnavailableError as exc:
        session.close()
        pytest.skip(f'真实控制台不可用: {exc}')
    except BridgeStartupError as exc:
        session.close()
        pytest.fail(f'桥启动失败(非控制台环境问题,诊断见下):\n{exc}', pytrace=False)
    yield session
    session.close()


def _type_and_wait(session, text, suffix, timeout=KEY_TIMEOUT):
    """注入文本并轮询到光标行以 suffix 结尾、光标停在其末尾;返回命中屏幕。"""
    session.type_keys(text)
    return session.wait_screen(
        lambda sc: cursor_row(sc).rstrip().endswith(suffix)
        and sc['cursor'][0] == len(cursor_row(sc).rstrip()),
        timeout=timeout)


def _assert_single_echo(screen):
    """单回显断言:标记序列恰在一行出现一次、行尾、光标紧随其后。"""
    rows_with = [r.rstrip() for r in screen['rows'] if 'zq' in r.rstrip()]
    assert len(rows_with) == 1, f'标记序列应恰在一行出现一次(无跨行/重复):\n{format_screen(screen)}'
    row = rows_with[0]
    assert row.endswith('zq'), f'提示符行应以 zq 结尾: {row!r}'
    assert row.count('zq') == 1, f'zq 在提示符行出现多次(多回显): {row!r}'
    assert screen['cursor'][0] == len(row), \
        f'光标应紧随行尾(光标列==行尾列+1): cursor={screen["cursor"]} 行长={len(row)}'
    return row


def test_s1_per_key_single_echo(console_session):
    """S1/AC1 逐键单回显:'z'、'q' 逐键注入,提示符行恰显示一次。"""
    s = console_session
    _type_and_wait(s, 'z', 'z')
    screen = _type_and_wait(s, 'q', 'zq')
    _assert_single_echo(screen)


def test_s2_backspace_deletes_single_char(console_session):
    """S2/AC2 一次退格恰删一字符:'zq'+BS → 行尾恰为 'z' 且 zq 不再现。

    2026-12-03 强化（用户报障「回格之后无法正常显示」）：除行尾终态外，
    断言**全屏终态逐行等于基线画面**（被删字符不得残留在任何行/单元格）
    并覆盖第二轮退格-重打循环——只看行尾会漏掉残渣/串行类渲染异常。
    残渣检查用画面基线比对而非按字符全屏扫：提示符路径/横幅本身可能
    含被测字符（本机路径 'skills' 就含 'k'），按字符扫会误报。
    """
    s = console_session
    screen_z = _type_and_wait(s, 'z', 'z')
    rows_z = [r.rstrip() for r in screen_z['rows']]
    _type_and_wait(s, 'q', 'zq')
    s.type_keys('\b')
    screen = s.wait_screen(
        lambda sc: cursor_row(sc).rstrip().endswith('z')
        and 'zq' not in cursor_row(sc)
        and sc['cursor'][0] == len(cursor_row(sc).rstrip()),
        timeout=8,
        message='一次退格应恰删一字符(行尾应为 z);'
                '当前缺陷为一次退格删除两个字符→整行清空(契约 §3 退格微实验载体)')
    assert [r.rstrip() for r in screen['rows']] == rows_z, \
        f'退格后全屏终态应与「打 z 之后」的画面一致(q 不得在任何行残留):\n{format_screen(screen)}'
    # 第二轮:再退格清空、重打、再退格——重复收敛。
    s.type_keys('\b')
    screen_empty = s.wait_screen(
        lambda sc: (lambda r: r.endswith('>') or not r)(cursor_row(sc).rstrip()),
        timeout=8, message='第二次退格应清空输入行')
    rows_empty = [r.rstrip() for r in screen_empty['rows']]
    _type_and_wait(s, 'k', 'k')
    s.type_keys('\b')
    screen = s.wait_screen(
        lambda sc: (lambda r: r.endswith('>') or not r)(cursor_row(sc).rstrip()),
        timeout=8, message='退格清空重打后的行')
    assert [r.rstrip() for r in screen['rows']] == rows_empty, \
        f'退格后全屏终态应与「清空后」的画面一致(k 不得在任何行残留):\n{format_screen(screen)}'


def test_s3_console_geometry_mismatch_resync(console_session):
    """S3/AC3+AC5 子控制台 90x24 ≠ pty 120x30:缩窗后 pty 应同步,随后渲染正确。"""
    s = console_session
    s.resize_console(90, 24)
    screen = s.screen()
    assert (screen['width'], screen['height']) == (90, 24), \
        f'子控制台几何应变为 90x24:\n{format_screen(screen)}'
    client = Client('127.0.0.1', s.control, timeout=5)
    last_status = {}
    try:
        def pty_synced():
            last_status.clear()
            last_status.update(client.call('status'))
            return last_status.get('pty_cols') == 90 and last_status.get('pty_rows') == 24

        try:
            wait_until(pty_synced, timeout=15, interval=0.25)
        except AssertionError:
            raise AssertionError(
                f'bridge status 未同步 pty 尺寸 90x24;末次 status 字段={sorted(last_status)}'
                f'(契约 §1.6 status pty_cols/pty_rows、§2.3 connect 尺寸上报未实现)')
    finally:
        client.close()
    _type_and_wait(s, 'z', 'z')
    screen = _type_and_wait(s, 'q', 'zq')
    _assert_single_echo(screen)


def test_s4_enter_submits_and_prompt_returns(console_session):
    """S4 回车提交与提示符返回:'echo zq'+CR → 输出行恰为 zq、下方有新提示符。"""
    s = console_session
    _type_and_wait(s, 'echo zq', 'echo zq')
    s.type_keys('\r')

    def submitted(screen):
        """输出行与输出后的新提示符均已渲染(避免读到输出与提示符之间的瞬态)。"""
        rows = [r.rstrip() for r in screen['rows']]
        for i, r in enumerate(rows):
            if r == 'zq' and any(rows[j].endswith('>') for j in range(i + 1, len(rows))):
                return True
        return False

    screen = s.wait_screen(submitted, timeout=15, stable=2,
                           message='回车后应出现命令输出行 zq 且其下方渲染出新提示符')
    rows = [r.rstrip() for r in screen['rows']]
    out_index = next(i for i, r in enumerate(rows) if r == 'zq')
    assert any('echo zq' in r for r in rows), f'提交行应与所键一致(echo zq):\n{format_screen(screen)}'
    assert any(rows[j].endswith('>') for j in range(out_index + 1, len(rows))), \
        f'输出行下方应有新提示符:\n{format_screen(screen)}'


def test_s5_driver_sanity_and_cleanup():
    """S5 驱动 sanity:读屏形状完整、type_keys 往返生效、进程级清理零残留。

    控制台环境不可用(无控制台/附着失败)与 S1-S4 同语义 skip(评审 F4);
    桥启动失败按 F2 语义 fail(附诊断)。临时日志目录为尽力清理:
    OpenConsole/ConPTY 句柄迟释与 rmtree 有竞态,残留仅提示不断言(评审 F5)。"""
    session = ConsoleSession()
    try:
        session.start()
    except ConsoleUnavailableError as exc:
        session.close()
        pytest.skip(f'真实控制台不可用: {exc}')
    try:
        screen = session.screen()
        assert len(screen['rows']) == screen['height'], '读屏行数应等于窗口高'
        assert all(len(r) <= screen['width'] for r in screen['rows']), \
            '每行逻辑长度不应超过窗口宽(宽字符占两格)'
        x, y = screen['cursor']
        assert 0 <= x < screen['width'] and 0 <= y < screen['height'], '光标应落在屏幕内'
        screen = _type_and_wait(session, 'k', 'k')
        assert screen['cursor'][0] == len(cursor_row(screen).rstrip()), '注入按键应生效(往返)'
    finally:
        session.close()
    assert session.child is not None and session.child.poll() is not None, 'connect 子进程未被清理'
    assert session.bridge is not None and session.bridge.poll() is not None, 'bridge 进程未被清理'
    assert session.console_restored, '控制台附着未恢复'
    if session.log_dir is not None:
        # 尽力清理(F5):句柄迟释竞态下允许残留,但让残留路径可见。
        print(f'[console-session] 临时日志目录未及清理(尽力清理): {session.log_dir}')
