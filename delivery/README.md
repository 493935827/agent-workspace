# 整机离线交付（agent-stack v2）

目标：用一个离线介质包 + 一条命令，把 Windows 新用户的 Agent 工作流装到可验证状态：workspace（含 41 个 workspace 技能与 `stack/` 快照）、`~/.dsh`（全局配置/代理脚本/profiles/预设/技能）、`~/.agents/skills`（workspace junction + pstack/独立技能）、DSH CLI/desktop、便携 Python 与 wheels，并通过 `agentctl machine verify` 的 G1~G6 验证门。

本文件描述当前机制；旧的 2026-11-06「四件套 + 6 步手工装机」已过期（旧包 0.1.5-rc.2 与真机 0.2.2-rc.5 不兼容），历史说明见 git 记录。

## 目录

| 路径 | 作用 |
| --- | --- |
| `delivery/agent-stack/bundle-full/` | 完整离线目录包（构建产物；`delivery/agent-stack/bundle-*` 已被 DENY，不入包内 workspace） |
| `delivery/agent-stack/README.md` | 包布局、构建、安装、干净用户验收、F8 偏差与限制 |
| `scripts/install-agent.ps1` | 一条命令离线安装器（`-Help` exit 0；verify-before-execute） |
| `delivery/agent-stack/clean-user-acceptance.ps1` | 临时本地用户端到端验收（随机密码与 API key 不落日志） |
| `delivery/agent-stack/probe-clean-user.ps1` | 干净用户直接探针（web/headless dump-config、插件、skills） |
| `agentctl/stack/offline.py` | `export_stack` / `verify_stack` / `import_stack`（由 core `machine install --offline` 调用） |
| `docs/batches/b-20261230-agentctl-workflow/experiments.md` | X1~X5 实验命令、数据、结论、AMENDMENT 建议 |
| `docs/evidence/agentctl-workflow/` | 原始实验与干净用户验收证据 |

## 新机装机（一条命令）

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install-agent.ps1 `
  -Offline -Bundle D:\App\agent-workspace\delivery\agent-stack\bundle-full `
  -Env company -Workspace D:\AgentWorkspace -Profile desktop
```

脚本流程：解 workspace → 解便携 Python → 用 stdlib 校验 `SHA256SUMS` → `pip install --no-index`（wheels）→ 安全解压 CLI zip / 桌面 `/S` → 启动或复用 8791 代理并写 Startup VBS → `machine install --offline --from <bundle> --env <env> --profile <profile> --json`。

安装前在目标用户环境设置 `INNOSTAR_API_KEY`（签名/密钥值不写入仓库或日志）；缺失时 G6 如实 SKIP。桌面安装器静默 `/S` 的结果以干净用户实跑证据为准（见 `docs/evidence/agentctl-workflow/clean-user/`）；未跑完前不宣称通过。

## 在线更新（已装机器）

本离线安装器不承担首次在线 bootstrap（git clone 与网络拉取）；已装机器用 core 在线入口：

```powershell
python -m agentctl --root D:\AgentWorkspace machine install --env company --profile desktop
```

在线/离线共用同一 manifest/plan/apply/verify 引擎；在线更新依赖 workspace 内的 `stack/` 快照与 git 远端。

## 校验与证据

- 介质完整性：`verify_stack(<bundle>)` 对 `SHA256SUMS` 做双向校验并验证 schema/DENY；
- 安装后：`python -m agentctl machine verify --json`（G1~G6）、`machine diff --json`（AC2）、`machine scan --secrets --json`（AC4）；
- 实验：X1 单入口 vs 两步、X2 vendoring vs 在线 fetch、X3 symlink/junction/copy、X4 代理启动、X5 core vs full，详见 `experiments.md`。

## 已知限制 / 待确认

1. **F8 布局偏差**：profile 的预构建 `node_modules` 放在 `plugins/profile-deps/<profile>/`（避免正常 `node_modules` 路径 DENY）；导入时作为 payload 部署，不进入 manifest 文件表；已纳入 payload 备份/回滚。便携 Python 放在 `installers/python`（DSH 不带 Python、干净用户无系统 Python）。
2. `install-agent.ps1` 只实现离线模式；在线 bootstrap 明确留给 core 在线入口。
3. DSH 桌面 `/S`、干净用户 G6、登录后代理自启需以临时用户实跑记录为准；当前文档不把未跑项写成 PASS。
4. 旧 `packages/` 四件套介质不在本仓库（已过期）；如仍需归档，请以新 `bundle-full` 重新生成并记录 SHA-256。
