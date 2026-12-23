"""工作台命令口协议与客户端：agent 通知 Qt 工作台打开对应的共享桥。

协议（v1）
---------
传输：仅监听 127.0.0.1 的 TCP 端口（默认 8893）。一连接一请求：

1. 客户端连接后发送一行 JSON（UTF-8，``\\n`` 结尾，≤ MAX_REQUEST_BYTES 字节）；
2. 服务端回一行 JSON 应答（末尾同样 ``\\n``），随后主动断开。

请求字段：

- ``v``：协议版本，恒为 1。
- ``action``：``ping`` 或 ``open_bridge``。
- ``request_id``：可选，原样回显在应答里。

``ping`` 动作无附加字段，应答形如
``{"ok": true, "protocol": 1, "sessions": <当前会话数>, ...}``。

``open_bridge`` 动作附加字段：

- ``endpoint``：必填。``COM10`` 这类串口端点，或 ``proc://powershell`` 这类
  proc 端点（预设名可以带路径）。
- ``control``：必填。目标共享桥的控制端口。
- ``tcp``：proc 端点在桥未运行、需要工作台代拉新桥时必填；仅接入运行中的桥时
  可省。
- ``baud``：串口端点建议传启动桥时用的波特率；缺省 115200。
- ``proc_cwd`` / ``proc_conpty``：proc 端点代拉新桥时的工作目录与终端模式
  （``auto``/``on``/``off``，缺省 ``auto`` 即 ConPTY）。

``open_bridge`` 的 ok 应答形如
``{"ok": true, "session": "<会话名>", "spawned": <是否代拉了新桥>, ...}``。
失败应答统一为 ``{"ok": false, "error": <错误码>, "message": <人读说明>}``，
错误码有 ``bad_request`` / ``unknown_action`` / ``bridge_unreachable`` /
``spawn_failed``。

信任模型与共享桥控制口一致：仅回环可达，本机任意进程都可以调用——包括让
工作台接入或拉起桥。不要把命令口暴露到回环之外。
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import sys

PROTOCOL_VERSION = 1
DEFAULT_COMMAND_PORT = 8893
MAX_REQUEST_BYTES = 8192
ENV_COMMAND_PORT = 'SERIAL_WORKBENCH_COMMAND_PORT'
CONPTY_MODES = ('auto', 'on', 'off')


class RequestError(ValueError):
    """请求不合法；code 是应答里的 error 码。"""

    def __init__(self, message, code='bad_request'):
        super().__init__(message)
        self.code = code


class ReplyError(RuntimeError):
    """传输层异常：连不上、应答损坏等（与业务性 ok:false 区分开）。"""


class WorkbenchUnavailable(ReplyError):
    """工作台命令口无响应（GUI 未启动或命令口未开启）。"""


def _port(value, name):
    try:
        port = int(value)
    except (TypeError, ValueError):
        raise RequestError(f'{name} 需为 1-65535 的整数') from None
    if not 0 < port < 65536:
        raise RequestError(f'{name} 需为 1-65535 的整数')
    return port


def _clean_proc_preset(endpoint):
    preset = endpoint[len('proc://'):].strip()
    if not preset:
        raise RequestError('proc:// 端点需带预设名（如 proc://powershell）')
    return preset


def validate_request(obj):
    """校验一条命令请求，返回规范化 dict；不合法时抛 RequestError。"""
    if not isinstance(obj, dict):
        raise RequestError('请求必须是 JSON 对象')
    if obj.get('v') != PROTOCOL_VERSION:
        raise RequestError(f'协议版本需为 {PROTOCOL_VERSION}')
    action = obj.get('action')
    if action not in ('ping', 'open_bridge'):
        raise RequestError(f'未知动作：{action!r}', code='unknown_action')
    request = dict(v=PROTOCOL_VERSION, action=action)
    rid = obj.get('request_id')
    if rid is not None:
        if not isinstance(rid, (str, int)):
            raise RequestError('request_id 需为字符串或整数')
        request['request_id'] = rid
    if action == 'ping':
        return request
    endpoint = obj.get('endpoint')
    if not isinstance(endpoint, str) or not endpoint.strip():
        raise RequestError('endpoint 必填（如 COM10 或 proc://powershell）')
    endpoint = endpoint.strip()
    if len(endpoint) > 64:
        raise RequestError('endpoint 长度需 ≤ 64')
    if any(ch.isspace() for ch in endpoint):
        raise RequestError('endpoint 不能包含空白')
    if endpoint.casefold().startswith('service:'):
        raise RequestError('endpoint 不能是 service: 会话名')
    request['endpoint'] = endpoint
    request['control'] = _port(obj.get('control'), 'control')
    if endpoint.casefold().startswith('proc://'):
        _clean_proc_preset(endpoint)
        tcp = obj.get('tcp')
        request['tcp'] = None if tcp is None else _port(tcp, 'tcp')
        for key in ('proc_cwd',):
            value = obj.get(key)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise RequestError(f'{key} 需为非空字符串')
            request[key] = value.strip() if isinstance(value, str) else None
        conpty = obj.get('proc_conpty')
        if conpty is not None and conpty not in CONPTY_MODES:
            raise RequestError(f'proc_conpty 需为 {"|".join(CONPTY_MODES)}')
        request['proc_conpty'] = conpty or 'auto'
    else:
        if '/' in endpoint:
            raise RequestError('串口端点不能包含 /（proc:// 端点除外）')
        tcp = obj.get('tcp')
        request['tcp'] = None if tcp is None else _port(tcp, 'tcp')
        baud = obj.get('baud')
        if baud is None:
            baud = 115200
        try:
            baud = int(baud)
        except (TypeError, ValueError):
            raise RequestError('baud 需为正整数') from None
        if baud <= 0:
            raise RequestError('baud 需为正整数')
        request['baud'] = baud
    return request


def send_request(port, request, timeout=30.0):
    """发送一条请求并等待应答，返回应答 dict。

    连接失败抛 WorkbenchUnavailable；应答损坏抛 ReplyError；业务性失败
    （ok:false）不抛异常，由调用方看应答内容。
    """
    try:
        sock = socket.create_connection(('127.0.0.1', int(port)), timeout=5.0)
    except OSError as exc:
        raise WorkbenchUnavailable(
            f'工作台命令口 127.0.0.1:{port} 无响应（GUI 未启动或命令口未开启）：{exc}'
        ) from exc
    try:
        sock.settimeout(timeout)
        payload = json.dumps(request, ensure_ascii=False).encode('utf-8') + b'\n'
        sock.sendall(payload)
        buf = b''
        while b'\n' not in buf:
            chunk = sock.recv(4096)
            if not chunk:
                break
            buf += chunk
            if len(buf) > 65536:
                raise ReplyError('工作台应答超过 64 KiB，协议异常')
    except socket.timeout as exc:
        raise ReplyError(f'等待工作台应答超时（{timeout:g} 秒）') from exc
    except OSError as exc:
        raise ReplyError(f'与工作台命令口通信失败：{exc}') from exc
    finally:
        try:
            sock.close()
        except OSError:
            pass
    line = buf.split(b'\n', 1)[0].decode('utf-8', errors='replace').strip()
    if not line:
        raise ReplyError('工作台在应答前关闭了连接')
    try:
        reply = json.loads(line)
    except json.JSONDecodeError as exc:
        raise ReplyError(f'工作台应答不是合法 JSON：{line[:120]!r}') from exc
    if not isinstance(reply, dict):
        raise ReplyError('工作台应答必须是 JSON 对象')
    return reply


def request_open_bridge(port, endpoint, control, tcp=None, baud=None,
                        proc_cwd=None, proc_conpty=None, request_id=None,
                        timeout=60.0):
    """构造并发送 open_bridge 请求，返回应答 dict。"""
    request = dict(v=PROTOCOL_VERSION, action='open_bridge', endpoint=endpoint,
                   control=int(control))
    if tcp is not None:
        request['tcp'] = int(tcp)
    if baud is not None:
        request['baud'] = int(baud)
    if proc_cwd:
        request['proc_cwd'] = proc_cwd
    if proc_conpty:
        request['proc_conpty'] = proc_conpty
    if request_id is not None:
        request['request_id'] = request_id
    return send_request(port, request, timeout=timeout)


def _resolve_port(explicit=None):
    if explicit:
        return int(explicit)
    env = os.environ.get(ENV_COMMAND_PORT, '').strip()
    if env:
        return int(env)
    return DEFAULT_COMMAND_PORT


def _print_reply(reply):
    print(json.dumps(reply, ensure_ascii=False))
    if not reply.get('ok'):
        print(f"工作台返回错误：{reply.get('message', reply.get('error', '未知错误'))}",
              file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='serial-debug Qt 工作台命令口客户端（让 GUI 打开对应的共享桥）',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=('示例：\n'
                '  python %(prog)s ping\n'
                '  python %(prog)s open-bridge --endpoint COM10 --control 8889 --baud 57600\n'
                '  python %(prog)s open-bridge --endpoint proc://powershell '
                '--control 8891 --tcp 8890\n'
                f'命令口端口缺省取环境变量 {ENV_COMMAND_PORT}，否则 {DEFAULT_COMMAND_PORT}。'),
    )
    parser.add_argument('--command-port', type=int, default=None,
                        help='工作台命令口端口（缺省见上）')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('ping', help='探测工作台命令口是否在线')
    opener = sub.add_parser('open-bridge', help='让工作台接入（必要时代拉 proc:// 桥）并打开会话')
    opener.add_argument('--endpoint', required=True,
                        help='串口端点（COM10）或 proc 端点（proc://powershell）')
    opener.add_argument('--control', type=int, required=True, help='共享桥控制端口')
    opener.add_argument('--tcp', type=int, default=None,
                        help='共享桥 TCP 端口（proc:// 端点需要代拉新桥时必填）')
    opener.add_argument('--baud', type=int, default=None,
                        help='串口端点波特率（缺省 115200）')
    opener.add_argument('--proc-cwd', default=None, help='代拉 proc:// 桥时的工作目录')
    opener.add_argument('--proc-conpty', choices=CONPTY_MODES, default=None,
                        help='代拉 proc:// 桥时的终端模式（缺省 auto=ConPTY）')
    opener.add_argument('--wait', type=float, default=60.0,
                        help='等待工作台应答的秒数（拉起新桥可能较慢）')
    args = parser.parse_args(argv)
    port = _resolve_port(args.command_port)
    if args.command == 'ping':
        request = dict(v=PROTOCOL_VERSION, action='ping')
        timeout = 10.0
    else:
        try:
            request = validate_request(dict(
                v=PROTOCOL_VERSION, action='open_bridge', endpoint=args.endpoint,
                control=args.control, tcp=args.tcp, baud=args.baud,
                proc_cwd=args.proc_cwd, proc_conpty=args.proc_conpty))
        except RequestError as exc:
            parser.error(str(exc))
        timeout = max(5.0, args.wait)
    try:
        reply = send_request(port, request, timeout=timeout)
    except WorkbenchUnavailable as exc:
        print(json.dumps({'ok': False, 'error': 'unreachable', 'message': str(exc)},
                         ensure_ascii=False))
        print(str(exc), file=sys.stderr)
        return 2
    except ReplyError as exc:
        print(json.dumps({'ok': False, 'error': 'protocol_error', 'message': str(exc)},
                         ensure_ascii=False))
        print(str(exc), file=sys.stderr)
        return 2
    _print_reply(reply)
    return 0 if reply.get('ok') else 1


if __name__ == '__main__':
    raise SystemExit(main())
