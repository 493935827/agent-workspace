# DSH（DeepSeek Harness）侧修复镜像

- **性质**：不是唯一事实源，而是**本机 `%USERPROFILE%\.dsh\` 中经修复后文件的快照镜像**。DSH 侧修复不落在 agent-workspace 仓库内，只有靠本镜像才能随离线包到公司/内网机。
- **同步纪律**：本机 `~/.dsh` 中对应文件变更后，重拷到本目录再提交；两侧漂移以本机 `~/.dsh` 为准。
- **不含密钥**：`settings.yaml.example` / `cordis.patch.yml.example` 只保留 `apiKeyEnv` 环境变量名，无真实 key，可直接分发。

## 文件清单

| 文件 | 对应本机路径 | 作用 |
| --- | --- | --- |
| `llm-router-proxy.cjs` | `~/.dsh/llm-router-proxy.cjs` | **LLM 容灾代理**（监听 127.0.0.1:8791），DSH 的 innostar `baseURL` 指向它 |
| `run-llm-router-proxy.cmd` | `~/.dsh/run-llm-router-proxy.cmd` | 代理启动包装（看门狗 `DshLlmFailoverProxy` 每 5 分钟健康检查自启） |
| `dsh-web-restart.ps1` | `~/.dsh/dsh-web-restart.ps1` | Web 重启脚本（必须从 DSH 进程树外跑，否则自杀） |
| `run-web-restart.cmd` | `~/.dsh/run-web-restart.cmd` | 重启脚本的独立控制台入口 |
| `settings.yaml.example` | `~/.dsh/settings.yaml` | 历史模型配置模板（本机当前无 `~/.dsh/settings.yaml`；模型路由/重试配置现位于 `profiles/web/cordis.patch.yml` 的 `llm-pi-ai` 行） |
| `cordis.patch.yml.example` | `~/.dsh/cordis.patch.yml` | 全局插件配置快照：MCP 注册（rea / craft-anything / chrome-devtools）、会话标题钉 deepseek、agent-teams 唯一配置源（含 agent-squad profiles 与全局 review executionPrompt） |

## 部署到新机（替换 `~/.dsh` 同名文件）

1. 先装 DSH 本体（`packages/dsh-offline-*.7z`），确认 `%LOCALAPPDATA%\dsh-offline` 就绪。
2. 拷 `llm-router-proxy.cjs`、`run-llm-router-proxy.cmd`、`dsh-web-restart.ps1`、`run-web-restart.cmd` 到 `~/.dsh\`（原样，路径不需改）。
3. 拷 `cordis.patch.yml.example` → `~/.dsh\cordis.patch.yml`，**按新机实际路径改** `cordis.patch.yml` 里的绝对路径（rea / craft-anything / chrome-devtools 三处 `command`/`args`）；模型路由/重试配置按目标 profile 的 `cordis.patch.yml`（`llm-pi-ai` 行）同步，`settings.yaml.example` 仅作历史参考。
4. 设环境变量 `INNOSTAR_API_KEY`（门户取，勿入库）。
5. 启动代理：`wscript.exe //B //Nologo run-llm-router-proxy.cmd`，`curl http://127.0.0.1:8791/health` 应返回 `ok`。
6. 起 web，确认 `/health` 正常、小请求能 200。

## 关键修复背景（2026-12-08）

详见对话归档 `progress/progress.md` 与工作区 `llm-router/` 说明。三处核心：

1. **"GLM 说几句话就停"**：网关 SSE 把 finish 行与 `data: [DONE]` 用裸 `\n` 粘连，OpenAI SDK 按空行切事件时会拼成一条 `JSON.parse` 崩。修复把 `consumeSegment` 改为**事件级组装**（SSE-SPLIT，按空行切事件、补事件终止空行）。
2. **retry storm**：代理内轮询 5 分钟预算之上，DSH 默认再叠 5 次整包重发（1.1MB），最坏 6×5min 打满网关。`settings.yaml` 把 `maxRetries` 收到 1，恢复职责交给能切模型的代理层。
3. **max_tokens 钳制**：代理把 `max_tokens > 131072` 钳到 131072，避免网关预检 `prompt+max_tokens` 超窗误判 400。

## 注意

- 代理源码的**权威副本在本机 `~/.dsh/llm-router-proxy.cjs`**（不是工作区 `D:\Innostar-ic\Agent\Chat\llm-router\failover-proxy.cjs`）：工作区版本会被 `dsh-subprocess-local` 的文件事件守护重启，二者编辑后须 `Copy-Item` 同步，SHA-256 应一致。
- 改完代理 `.cjs` 必须重启才生效；`settings.yaml` **不是热重载**（只有 `cordis.patch.yml` 是 live）。
