# -*- coding: utf-8 -*-
"""GUI 渲染类历史 bug 突变配方（HB-01..HB-08）— 批次 b-20261211-histbug-mutation 轨 T1。

契约：docs/batches/b-20261211-histbug-mutation/contract.md §2（seed 清单）§3（schema 与硬性
要求）§6（执行环境）。本模块只暴露 MUTANTS 列表（8 条 dict，schema 字段齐全，另加 notes）；
import 无副作用（仅纯字符串运算，不读写文件、不起进程、不连端口）。

行尾约定（重要）：主战场三个文件（scripts/serial_common.py、scripts/serial_gui_qt.py、
scripts/serial_gui_qt_prototype.py）的工作区字节均为 CRLF、UTF-8 无 BOM（交付前实测）。本
文件里 find/replace 片段以 \\n 书写便于阅读，构建 MUTANTS 时经 _crlf() 统一成 \\r\\n ——
MUTANTS 中的 find/replace 即与工作区字节直接 count/替换 的最终形态；runner 请勿再做行尾
归一化。find 在对应文件当前 HEAD 内容中均恰好出现 1 次（交付前逐条实测）。

施加语义（契约 §3）：apply = 把 find 替换为 replace（修复态→历史缺陷态）；restore = 写回
原字节并 sha256 复核。target_tests 为定向子集（HEAD 全绿；施加后 ≥1 红即 killed）。
"""


def _crlf(text):
    """把以 \\n 书写的片段统一成仓库 CRLF 行尾（纯字符串运算，无副作用）。"""
    return text.replace('\r\n', '\n').replace('\n', '\r\n')


MUTANTS = [
    # ------------------------------------------------------------------ HB-01
    # diff 出处：f364559 scripts/serial_common.py hunk @@ -118,6 +126,15 @@
    # （?25 活行帧识别块；其中 live_base/live_cursor 两行为 769e49c 在同一块内增补，
    # 连同一起摘除即回到「无帧识别」的修复前状态）。replace = 修复前语义：解析器
    # 只置位 positioning_seen，不追踪 ?25l..?25h 帧机——GUI 的纯打字块判定永不成立，
    # 每键整行重写帧全部走追加路径（历史缺陷：逐帧叠加、退格旧行残留）。
    dict(
        id='HB-01',
        title='G5：PSReadLine 活行帧逐帧叠加不收敛（应整行原地替换）',
        component='gui',
        fix_commit='f364559',
        symptom='PSReadLine 打字/退格时日志视图逐键把整行再打一遍、退格后旧行残留'
                '（用户报障「回格之后无法正常显示」）。',
        root_cause='AnsiLogParser 不识别 ?25l..?25h 成对包裹的活行帧，GUI 对每键整行重写'
                   '按普通追加渲染，无法收敛为单个输入行槽位。',
        files=[dict(
            path='scripts/serial_common.py',
            find=_crlf('''
                        self.positioning_seen = True
                        if self.sequence == "?25":
                            if char == "l":
                                self.live_open = True
                                self.live_chars = []
                                self.live_base = None
                                self.live_cursor = None
                            elif char == "h" and self.live_open:
                                self.live_open = False
                                if self.live_chars:
                                    self.line_frames.append(self._group_live())
                                    self.line_frame_bases.append(self.live_base)
                                    self.line_frame_cursors.append(self.live_cursor)
                                self.live_chars = []
                                self.live_base = None
                                self.live_cursor = None
                        elif self.live_open and char in "Hf":
                            position = self._cup_position()
                            if position:
                                if self.live_base is None:
                                    self.live_base = position
                                self.live_cursor = position
'''),
            replace=_crlf('''
                        self.positioning_seen = True
'''),
        )],
        target_tests=[
            'tests/test_ui_conpty_render.py::LiveFrameTests::test_frame_detected_with_styled_spans',
            'tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g5_typing_converges_to_single_line',
            'tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g5_backspace_converges_and_removes_old_line',
        ],
        known_cover='tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g5_typing_converges_to_single_line',
        notes='解析器侧单点突变：摘掉 f364559 引入的 ?25 帧识别块（含 769e49c 增补的基行/'
              '光标定位行），live_open 恒 False、line_frames 恒空，GUI 路由与降级分支全部'
              '失效，整行重写退化为追加式（= 用户报障形态）。解析器帧断言与 G5 GUI 断言'
              '双路红。',
    ),

    # ------------------------------------------------------------------ HB-02
    # diff 出处：ded3545 scripts/serial_gui_qt.py hunk @@ -1642,10 +1650,15 @@
    # （普通路径记录块）。replace = 该 diff 减侧原文（if plain or raw + 无条件定稿），
    # 即 f364559 提交时的形态：纯控制分片（raw 非空、plain 为空）也追加空 RX 记录并
    # 定稿输入行槽位——下一个文本分片只能另开新槽，长按连发显示成一串重复文本。
    dict(
        id='HB-02',
        title='长按/分包：未闭合帧提前定稿槽位 + 纯控制分片追加空 RX 记录',
        component='gui',
        fix_commit='ded3545',
        symptom='整行重写帧被传输切碎后，纯控制分片把输入行槽位定稿并追加空记录，下一个'
                '文本分片另开新槽，长按连发显示成一串重复文本。',
        root_cause='普通路径以「plain 或 raw」判记录：纯控制字节（定位/SGR 分片）不算行内容'
                   '却被当成新记录追加并定稿槽位；应只在有文本时定稿、HEX 呈现下才留 raw '
                   '审计。',
        files=[dict(
            path='scripts/serial_gui_qt.py',
            find=_crlf('''
        if plain or (raw and s['options']['display_mode'] == 'HEX'):
            # 普通路径的新记录（提示符/输出/错误）意味着当前输入行已结束：
            # 关闭活行槽位，下一次打字帧将开启新的输入行。纯控制字节
            # （plain 为空，如输出定位/SGR 分片）不是行内容——只在 HEX 呈现
            # 下留 raw 审计记录（raw 模式按字节显示），否则既不定稿槽位也不
            # 追加空记录：空记录会把输入行槽位挤离视图尾部，整行重写退化
            # 成逐段叠加。
            if plain:
                s['live_line_record'] = None
                # 新提示符/输出行意味着输入行结束：下一帧的 CUP 行号就是新
                # 输入行的基行，折行容量也重新推（终端宽度若变过会随之更新）。
                s['live_line_base_row'] = None
                s['live_line_capacity'] = None
            self.add_record(index, 'RX', plain, stamp, raw=raw, spans=grouped)
'''),
            replace=_crlf('''
        if plain or raw:
            # 普通路径的新记录（提示符/输出/错误）意味着当前输入行已结束：
            # 关闭活行槽位，下一次打字帧将开启新的输入行。
            s['live_line_record'] = None
            self.add_record(index, 'RX', plain, stamp, raw=raw, spans=grouped)
'''),
        ),
        # 第二条目（t7 增补，同文件累积施加）：live 路由块减侧原文还原——
        # 未闭合帧的悬挂文本经 pending_live_spans() 提前定稿输入行槽位。
        dict(
                path='scripts/serial_gui_qt.py',
                find=_crlf(r'''
            # 一块可含多个闭合帧（连击合并），终态取最后一帧。
            if frames:
                target = frames[-1]
                self.live_line_render(index, target, stamp, raw,
                                      cursors[-1] if cursors else None)
                plain = ''.join(value for value, _ in target)
                s['received'] += plain.count('\n')
                self.notify_alerts(s, s['alerts'].check(time.monotonic(), plain, received=bool(raw)))
            return
'''),
                replace=_crlf(r'''
            # 一块可含多个帧（连击合并），终态取最后一帧；帧被拆断的悬挂文本
            # 按已知最优状态渲染，下一块闭合后收敛。
            target = frames[-1] if frames else s['ansi'].pending_live_spans()
            plain = ''.join(value for value, _ in target)
            self.live_line_render(index, target, stamp, raw)
            s['received'] += plain.count('\n')
            self.notify_alerts(s, s['alerts'].check(time.monotonic(), plain, received=bool(raw)))
            return
'''),
            ),
        ],
        target_tests=[
            'tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g5_control_only_chunks_neither_append_nor_finalize',
            'tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g5_long_press_frames_converge_under_fragmentation',
            'tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g5_split_frame_converges_across_chunks',
        ],
        known_cover='tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g5_long_press_frames_converge_under_fragmentation',
        notes='records 块减侧原文还原（含 769e49c 在 if plain 内增补的基行/容量复位行一并'
              '消失，属 769e49c 之前的历史状态）。杀点：闭合帧分片（frames 非空、span 不匹配'
              '降级）与帧间 SGR/拆断 CSI 分片落到「plain or raw」即追加空记录并定稿槽位，'
              'rx 记录列表与槽位断言双红。t7 增补第二 files 条目（同文件累积施加，ded3545 '
              '第二 facets）：live 路由块减侧原文还原——未闭合帧的悬挂文本经 '
              'pending_live_spans() 提前定稿输入行槽位（live_line_render 4 参形态，769e49c '
              '增补的 cursor 参随减侧消失，cursor=None 语义等同修复前「无光标不折行」）；'
              '杀点为 test_g5_split_frame_converges_across_chunks（突变态下未闭合帧的文本'
              '提前占用输入行槽位、帧内分片产生记录）。',
    ),

    # ------------------------------------------------------------------ HB-03
    # diff 出处：769e49c scripts/serial_gui_qt.py hunk @@ -1749,7 +1758,94 @@
    # （live_line_render 折行拆分块）。replace = 修复前语义：无折行判定，整帧重写文本
    # 原样作为可见文本渲染（rendered≡text）——用户报障「输入超过显示范围时换行出现
    # 问题」的形态。
    dict(
        id='HB-03',
        title='输入行软换行：基行容量公式/折行点拆分/擦除量对账缺失',
        component='gui',
        fix_commit='769e49c',
        symptom='输入超过终端宽度后，输入行堆出成串作废的重绘中间态，越按越乱'
                '（用户报障「输入超过显示范围时换行出现问题」）。',
        root_cause='「收尾 CUP 折到基行下一行」的软换行意图未被消费，整行重写文本被原样当'
                   '可见文本；应按基行容量把帧文本拆成基行+续写行并对账每续写行的前缀'
                   '擦除量。',
        files=[dict(
            path='scripts/serial_gui_qt.py',
            find=_crlf(r'''
        wrap = self.live_line_wrap(index, text, cursor)
        if wrap:
            split, rest, _ = wrap
            rendered = split + '\n' + rest
            rendered_spans = self.cut_spans(spans, len(split))
        else:
            rendered, rendered_spans = text, list(spans)
'''),
            replace=_crlf(r'''
        rendered, rendered_spans = text, list(spans)
'''),
        )],
        target_tests=[
            'tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g6_wrapped_input_splits_at_the_screen_edge',
            'tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g6_backspace_back_into_the_base_row_undoes_the_wrap',
        ],
        known_cover='tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g6_wrapped_input_splits_at_the_screen_edge',
        notes='折行判定摘除后 live_line_wrap/cut_spans 不再被调用（保留定义无副作用），折行'
              '帧的整行文本进单个记录（无 \\n）——rx 列表与视图断言红。live_line_wrap 的'
              '纯函数单测（WrappedUnitTests）不红，属预期（未列入 target_tests）。',
    ),

    # ------------------------------------------------------------------ HB-04
    # diff 出处：9089186 scripts/serial_gui_qt.py hunk @@ -1849,7 +1849,14 @@
    # （直发键位表）。replace = 该 diff 减侧原文：键位表内联 '\x08'，无端点分发。
    dict(
        id='HB-04',
        title='直发退格未按端点分发（proc:// 会话应发 \\x7f 单删）',
        component='gui',
        fix_commit='9089186',
        symptom='proc://（ConPTY）会话里退格一次删掉整个词——用户报障「输入多个字符，'
                '按空格后会删除多个」。',
        root_cause='直发键位表把 Backspace 恒映射为 \\x08；ConPTY 输入侧把原始 \\x08 译为 '
                   'Ctrl+H=backward-kill-word，必须按会话端点发 \\x7f 才是单字符退格。',
        files=[dict(
            path='scripts/serial_gui_qt.py',
            find=_crlf(r'''
                        device = str((self.sessions[index].get('service') or {}).get('device') or '')
                        backspace = '\x7f' if device.startswith('proc://') else '\x08'
                        keys = {Qt.Key.Key_Return:'\r', Qt.Key.Key_Enter:'\r', Qt.Key.Key_Backspace: backspace,
'''),
            replace=_crlf(r'''
                        keys = {Qt.Key.Key_Return:'\r', Qt.Key.Key_Enter:'\r', Qt.Key.Key_Backspace:'\x08',
'''),
        )],
        target_tests=[
            'tests/test_ui_direct_arrows.py::DirectBackspaceEndpointTests',
        ],
        known_cover='tests/test_ui_direct_arrows.py::DirectBackspaceEndpointTests::test_backspace_is_del_byte_on_proc_sessions',
        notes='串口分支（维持 \\x08）的用例在突变下保持绿，正是该修复「只改 proc:// 分支」'
              '的边界钉住；proc:// 分支字节断言红。',
    ),

    # ------------------------------------------------------------------ HB-05
    # diff 出处：ca690e4 scripts/serial_gui_qt.py hunk @@ -1822,15 +1878,15 @@
    # （append_record 渲染样式块）。replace = 该 diff 减侧原文：fg/bg 直接用设备 ANSI
    # 色，渲染时不做对比度保底——亮黄/亮青/亮绿在浅色白底上整行隐形。
    dict(
        id='HB-05',
        title='ANSI 内容色浅色主题不可读（legible_foreground 按实际背景保底）',
        component='gui',
        fix_commit='ca690e4',
        symptom='浅色主题白底上亮黄/亮青/亮绿设备内容色整行隐形（用户报障「白底浅黄字'
                '看不清」），深色底上标准暗绿/暗红也仅 ~2.5:1。',
        root_cause='渲染时不按实际背景做对比度保底：设备 ANSI 调色板固定，亮色在白底对比度'
                   '只有 1.1~1.7:1；应在渲染点对每个 span 按 fg×bg 二分调整到 4.5:1。',
        files=[dict(
            path='scripts/serial_gui_qt.py',
            find=_crlf('''
                fg, bg, bold, dim, italic, underline, reverse, strike = style
                fg = QColor(fg or self.c['text_primary'])
                bg = QColor(bg or self.c['canvas_background'])
                if reverse:
                    fg, bg = bg, fg
                fg = legible_foreground(fg, bg)
                if dim:
                    fg.setAlphaF(.65)
                fmt.setForeground(fg)
                fmt.setBackground(bg)
'''),
            replace=_crlf('''
                fg, bg, bold, dim, italic, underline, reverse, strike = style
                fg = fg or self.c['text_primary']
                bg = bg or self.c['canvas_background']
                if reverse:
                    fg, bg = bg, fg
                color = QColor(fg)
                if dim:
                    color.setAlphaF(.65)
                fmt.setForeground(color)
                fmt.setBackground(QColor(bg))
'''),
        )],
        target_tests=[
            'tests/test_ui_ansi_legibility.py::AnsiRenderLegibilityTests::test_bright_yellow_body_is_readable_in_light_theme',
            'tests/test_ui_ansi_legibility.py::AnsiRenderLegibilityTests::test_dark_standard_green_is_readable_in_dark_theme',
        ],
        known_cover='tests/test_ui_ansi_legibility.py::AnsiRenderLegibilityTests::test_bright_yellow_body_is_readable_in_light_theme',
        notes='只回退渲染点调用（legible_foreground/_relative_luminance 函数保留定义，'
              '与修复前一致）；LegibleForegroundTests 是函数级单测、不红，属预期（未列入 '
              'target_tests）。真实 receive→append_record 路径的 fragment 颜色断言红。',
    ),

    # ------------------------------------------------------------------ HB-06
    # diff 出处：476f765 scripts/serial_gui_qt.py hunk @@ -1292,8 +1292,14 @@ 与
    # scripts/serial_gui_qt_prototype.py hunk @@ -671,8 +671,10 @@。replace = 两处
    # diff 减侧原文：直发键位表重新纳入 ←/→（ESC[D/C 直发设备）。
    dict(
        id='HB-06',
        title='直发 ←/→ 把 ESC[D/C 发给设备致回显输入行被擦（应仅本地移动光标）',
        component='gui',
        fix_commit='476f765',
        symptom='直发模式下按 ←/→ 把光标序列发给设备，shell 以退格式字节应答，把设备回显'
                '的输入行（预输入）从日志里擦掉。',
        root_cause='追加式日志无法渲染行内光标移动，直发键位表却包含 ←/→ 的 ESC[D/C 映射；'
                   '←/→ 应保持本地（只读光标），↑/↓ 历史召回照发。',
        files=[
            dict(
                path='scripts/serial_gui_qt.py',
                find=_crlf(r'''
                            Qt.Key.Key_Up:'\x1b[A', Qt.Key.Key_Down:'\x1b[B',
'''),
                replace=_crlf(r'''
                            Qt.Key.Key_Up:'\x1b[A', Qt.Key.Key_Down:'\x1b[B', Qt.Key.Key_Right:'\x1b[C', Qt.Key.Key_Left:'\x1b[D',
'''),
            ),
            dict(
                path='scripts/serial_gui_qt_prototype.py',
                find=_crlf(r'''
        keys = {Qt.Key.Key_Return: '\r', Qt.Key.Key_Enter: '\r',
                Qt.Key.Key_Backspace: '\x7f', Qt.Key.Key_Up: '\x1b[A',
                Qt.Key.Key_Down: '\x1b[B'}
'''),
                replace=_crlf(r'''
        keys = {Qt.Key.Key_Return: '\r', Qt.Key.Key_Enter: '\r',
                Qt.Key.Key_Backspace: '\x7f', Qt.Key.Key_Up: '\x1b[A',
                Qt.Key.Key_Down: '\x1b[B', Qt.Key.Key_Right: '\x1b[C',
                Qt.Key.Key_Left: '\x1b[D'}
'''),
            ),
        ],
        target_tests=[
            'tests/test_ui_direct_arrows.py::DirectArrowTests::test_left_right_are_never_transmitted',
            'tests/test_ui_direct_arrows.py::DirectArrowTests::test_typed_line_survives_arrow_keys',
        ],
        known_cover='tests/test_ui_direct_arrows.py::DirectArrowTests::test_left_right_are_never_transmitted',
        notes='两处键位表按 diff 减侧同时还原（修复提交本身即改两个文件）。杀点在 '
              'serial_gui_qt.py 的 Workbench.eventFilter 键位表（应用级过滤器先于 prototype '
              'LogView.keyPressEvent 生效）；prototype 侧无既有测试覆盖（476f765 只加了 '
              'Workbench 侧回归），属忠实还原、不计入杀点。',
    ),

    # ------------------------------------------------------------------ HB-07
    # diff 出处：998c023 scripts/serial_gui_qt_prototype.py hunk @@ -733,7 +786,7 @@
    # （menu = DragMenuBar()）。replace = 该 diff 减侧原文：QMenuBar 的
    # MinimumExpanding 铺宽把菜单右侧空白区的按下就地吞掉——标题栏拖拽死区。
    dict(
        id='HB-07',
        title='标题栏拖拽死区（QMenuBar 铺宽 + 标签行空白不可拖）',
        component='gui',
        fix_commit='998c023',
        symptom='菜单栏右侧空白区与会话标签行的空白处按住拖不动无边框窗口（拖拽死区），'
                '菜单项与标题条本身可拖。',
        root_cause='QMenuBar 水平铺宽超过可见菜单项，空白区 mousePressEvent 被 QMenuBar 就地'
                   '吞掉；标签行宿主也不是拖拽目标。应 DragMenuBar/DragStrip 把空白区按下'
                   '转交 begin_window_move。',
        files=[dict(
            path='scripts/serial_gui_qt_prototype.py',
            find=_crlf('''
        menu = DragMenuBar()
'''),
            replace=_crlf('''
        menu = QMenuBar()
'''),
        )],
        target_tests=[
            'tests/test_ui_titlebar_drag.py::TitleBarDragTests::test_hb07_menubar_blank_area_routes_press_to_window_move',
        ],
        known_cover='tests/test_ui_titlebar_drag.py::TitleBarDragTests::test_hb07_menubar_blank_area_routes_press_to_window_move',
        notes='缺陷可无头复现（修复时即用离屏 smoke_after_fix.py 验证四条按下路径）。'
              'T4 跑批 survivor（缺既有杀手）；t7 由 gap-tester 交付杀手回归：'
              'tests/test_ui_titlebar_drag.py 真键序注入 + spy begin_window_move 钉'
              '「空白区按下路由到拖拽」合同 + DragMenuBar 类型断言（离屏 laid==hint 不'
              '复现铺宽，扫描 actionAt None 空白点，见该文件 docstring）。'
              '998c023 的另两处改动（DragStrip 承载标签行、begin_window_move 最大化还原）'
              '未一并突变：标签行宿主还原需同时改 row() 签名与调用点两处，超出最小可逆'
              '配方，菜单栏死区已是用户主诉路径；标签行空白/菜单项两面由同文件另两条'
              '用例钉住（突变态仍绿，属边界钉住）。',
    ),

    # ------------------------------------------------------------------ HB-08
    # diff 出处：1ea8473 scripts/serial_gui_qt.py hunk @@ -1511,12 +1564,11 @@
    # （rerender 指纹跳过）与 find 防抖（该提交把扫描体抽为 find_now 并以
    # _find_timer.start() 合并触发；find/find_now hunk @@ -1857,6 +1914,15 @@）。
    # replace1 = 减侧原文：clear + 逐条 render_record 全量重画；replace2 = 修复前
    # 语义：find() 立即全文档重扫（旧代码扫描体内联于 find，此处直接调用 find_now
    # 等效复刻）。
    dict(
        id='HB-08',
        title='rerender 按渲染选项指纹跳过未变化会话 + find 防抖 200ms（性能回归）',
        component='gui',
        fix_commit='1ea8473',
        symptom='线速收流时切换会话标签每次冻结主线程 2.6s（带搜索关键字 10.7s、心跳最长'
                '15.8s 无响应），GUI 事件队列钉死、桥侧订阅队列溢出丢数据。',
        root_cause='rerender() 对所有会话无差别全量重画（逐记录 insertText，O(N) 且常数大）；'
                   '搜索框有内容时每条 RX 记录触发一次全文档重扫。应按渲染选项指纹跳过'
                   '未变化会话，重扫合并为 200ms 防抖。',
        files=[
            dict(
                path='scripts/serial_gui_qt.py',
                find=_crlf('''
            # 记录到达时实时渲染，视图始终与 records 同步；只有渲染选项变化
            # （或暂停积压）才让视图过期。满缓冲切换标签不再全量重画。
            if s.get('render_sync') == self.render_fingerprint(s):
                continue
            self.rebuild_view(i)
'''),
                replace=_crlf('''
            self.views[i].clear()
            s['display_line_start'] = True
            s['display_tag'] = None
            self.views[i].setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth if s['options']['wrap'] else QPlainTextEdit.LineWrapMode.NoWrap)
            for record in s['records']:
                self.render_record(i, record)
'''),
            ),
            dict(
                path='scripts/serial_gui_qt.py',
                find=_crlf('''
    def find(self):
        """调度一次搜索高亮重扫；防抖窗口内的多次触发合并为一次。"""
        if not self.ready:
            return super().find()
        if self.active < 0:
            return
        self._find_timer.start()
'''),
                replace=_crlf('''
    def find(self):
        if not self.ready:
            return super().find()
        if self.active < 0:
            return
        self.find_now()
'''),
            ),
        ],
        target_tests=[
            'tests/test_ui_rerender_find_perf.py::RerenderFindPerfTests::test_search_does_not_rescan_per_received_record',
            'tests/test_ui_rerender_find_perf.py::RerenderFindPerfTests::test_switch_with_full_buffer_stays_interactive',
        ],
        known_cover='tests/test_ui_rerender_find_perf.py::RerenderFindPerfTests::test_search_does_not_rescan_per_received_record',
        notes='确定性杀点：find 直扫用例（每条记录后 matches 即时到 6，断言 <6 红）；切换'
              '冻结用例为时延断言（减侧逐记录重画 5000 块 ≈ 0.6-3s/次，2 次切换远超 '
              '0.8s 阈值）。RENDER_OPTION_KEYS/FIND_MATCH_LIMIT 常量与 rebuild_view 单块'
              '排版保留（1ea8473 引入的无关面），只回退「跳过未变化会话」与「防抖」两个'
              '被报告的回归点。',
    ),
]

# ----------------------------------------------------------------------------
# DROPPED：无。HB-01..HB-08 全部可在无头环境施加并断言（QT_QPA_PLATFORM=offscreen）。
# HB-07 曾缺既有杀手（T4 跑批 survivor）；t7 已交付杀手回归 tests/test_ui_titlebar_drag.py
# 并回填该条 target_tests/known_cover（见下方 t7 增补自证记录）。
#
# 交付前自证记录（T1，契约 §6：临时施加 → target_tests 红 → 字节级恢复 → HEAD 绿 →
# git status --porcelain 复核；环境 QT_QPA_PLATFORM=offscreen，
# .venv\Scripts\python.exe，工作目录 skills/serial-debug）：
#   HB-01 红：LiveFrameTests::test_frame_detected_with_styled_spans（frames==[] 断言失败）
#        + G5 收敛两用例（rx 记录逐帧叠加）／HEAD 绿。
#   HB-02 红：test_g5_control_only_chunks…（空记录+槽位定稿）与
#        test_g5_long_press…（长按逐段叠加）／HEAD 绿。
#   HB-03 红：test_g6_wrapped…（折行记录无 \n）与 test_g6_backspace…／HEAD 绿。
#   HB-04 红：DirectBackspaceEndpointTests proc 分支（\x08≠\x7f）／HEAD 绿。
#   HB-05 红：AnsiRenderLegibilityTests 两用例（#ffff00 对比度 1.07<4.5）／HEAD 绿。
#   HB-06 红：DirectArrowTests 两用例（←/→ 到达设备）／HEAD 绿。
#   HB-07 突变后冒烟用例仍绿（预期 survivor，见 notes）／HEAD 绿。
#   HB-08 红：test_search_does_not_rescan…（matches==6 不小于 6）与
#        test_switch_with_full_buffer…（切换超 0.8s）／HEAD 绿。
#   全部突变施加/恢复后 git status --porcelain 与基线一致（产品码零漂移），
#   每条恢复均经 sha256 与原字节复核。逐条证据摘要见任务 t3 output。
#
# t7 增补自证记录（gap-tester，2026-12-11；同 §6 口径：临时施加→target 红→字节级
# 恢复→HEAD 绿→git status --porcelain 复核，环境 offscreen + .venv python）：
#   HB-02 第二条目红：test_g5_split_frame_converges_across_chunks（未闭合帧的文本
#        提前占用输入行槽位、帧内分片产生记录）；原两条 target（records 面）仍红
#        ／HEAD 全绿。
#   HB-07 红：test_hb07_menubar_blank_area_routes_press_to_window_move（类型回退
#        QMenuBar + 空白区按下 begin_window_move 零路由）／HEAD 绿。
#   施加/恢复后目标文件 sha256 复核一致，git status --porcelain 零漂移。
# ----------------------------------------------------------------------------
