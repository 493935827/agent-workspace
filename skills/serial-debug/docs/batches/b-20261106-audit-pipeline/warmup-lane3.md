# warmup-lane3:serial-debug 勘察

## 文档清单与定位

- **SKILL.md**(132行):技能入口总纲——"中间层独占物理口、人/Agent 共享"总则(SKILL.md:8-12)、七步工作流(菜单/桥/proc:///Conserver)与 Agent 接入、租约、退出码细则(SKILL.md:65-114)。
- **README.md**(78行,技能根):仓库级用户手册,5-66行中文使用说明(安装/启动/双用法连接/收发/Agent 独占与接管/FAQ),68-78行英文快速上手与协议、租约要点。
- **windows/README.md**(148行):Windows 中文菜单工具(serial_console.cmd)手册——串口/波特率自动检测、配置键、miniterm 终端、proc:// 进程桥、PowerShell 命令与排障。

引用关系:SKILL.md:119 单向链 windows/README.md;README.md 不引用另两份;windows/README.md:101 唯一回链 references/shared-bridge.md「Process Terminal Bridges」,呼应 SKILL.md:44。

## 引用密度最高段落

1. **SKILL.md:118-124**:References 段 7 行连发 7 个文档引用(references/ 六份 + windows/README.md),密度全技能之最。
2. **README.md:70**:英文上手段,单段 6 个文件引用(requirements.txt、.venv、serial_gui.cmd、serial_service_cli.py、serial_gui_qt.py、serial_control.py)。
3. **README.md:20**:解释器段,单段 5 处引用(serial_gui.cmd、.venv\Scripts\python.exe、serial_gui_qt.py、serial_console.ps1、serial_config.local.psd1)。
