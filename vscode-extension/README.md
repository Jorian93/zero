# Zero — 多 Agent 任务系统（VS Code / Cursor 扩展）

Zero 多 Agent 系统的图形交互入口：**一键安装 `.zero` 运行时、常见 LLM API 设置、任务运行面板、IDE 自动识别接线**。

## 功能

| 功能 | 说明 |
|---|---|
| 对话视图 | 侧边栏聊天入口：LLM 驱动多 Agent 循环，多轮对话、运行中排队输入、⏹ 中止 |
| **会话列表与恢复** | 顶部 📂 下拉列出全部历史对话（标题+状态）；**选择任意会话即恢复其上下文继续执行**；输入「继续」恢复最近未完成会话；对话逐条落盘 `messages.json`，重启不丢失 |
| **核心步骤展示** | 助手思考过程与命令结果默认**折叠为一行摘要卡片**（▸ 点击展开全文），只看核心步骤不刷屏 |
| **命令授权卡片** | 命令执行授权以**内联卡片**呈现在对话区（✅ 允许 / 🕘 总是允许 / ⏭️ 跳过 / 🛑 中止），不再依赖易错过的弹窗；无对话视图时回落模态 |
| 一键安装/更新 | 把 Zero 框架（agents/skills/scripts/hooks/plugins/knowledge/spec）安装到当前工作区 `.zero/`；默认使用**扩展内置离线快照**，可切换 GitHub（git → zip → 本地源三级兜底） |
| LLM API 设置 | 16 家供应商预设（DeepSeek★默认 / Moonshot / 通义千问 / 智谱 / 硅基流动 / 豆包 / 腾讯混元 / 百度千帆 / 零一万物 / MiniMax / Gemini / OpenAI / xAI / OpenRouter / Ollama 免 Key / 自定义）；API Key 存 SecretStorage 加密区 |
| 任务运行面板 | 侧边栏新建任务、恢复未完成 Run、查看运行记录 |
| IDE 自动识别 | 自动写入 copilot-instructions.md / 聊天模式 / .clinerules（带标记管理区块，幂等） |
| 用户可修改配置 | 安装源/分支/代理/模式、运行轮次、命令白名单、质量阈值等（设置面板或 VS Code 设置页） |

## 安装

```powershell
code --install-extension zero-0.1.0.vsix     # 或在编辑器中：扩展面板 → ⋯ → 从 VSIX 安装
```

## 使用

1. 打开你的项目 → 左侧 Activity Bar 出现 **Zero** 图标
2. 点 **⚡ 安装 / 更新到当前工作区**（首次会从 GitHub 拉取，网络不稳自动走代理/zip）
3. **🔑 设置 API Key** → **🧪 测试 LLM 连接**
4. **⚙️ 打开设置面板** 调整服务商/模型/阈值等
5. **🚀 新建 Zero 任务** 输入任务描述 → 内置运行器用你的 LLM 驱动任务循环

## LLM 设置说明

**只需两步：选供应商 → 粘贴 API Key**。端点、模型列表（含默认模型）、推荐参数（temperature/maxTokens）全部自动带出；
设置面板里「🔑 获取 Key」直接打开对应控制台，「🧪 测试连接」当场验证。参数填 `-1` 表示跟随供应商预设，填具体值则覆盖。

| 供应商 | 端点预设 | 默认模型（可选模型） |
|---|---|---|
| DeepSeek ⭐默认 | api.deepseek.com/v1 | deepseek-chat（deepseek-reasoner） |
| Moonshot / Kimi | api.moonshot.cn/v1 | moonshot-v1-32k（kimi-k2-0905-preview, v1-8k/128k） |
| 通义千问（百炼） | dashscope.aliyuncs.com/compatible-mode/v1 | qwen-plus（qwen-max, turbo, long, qwen3-coder-plus） |
| 智谱 GLM | open.bigmodel.cn/api/paas/v4 | glm-4-flash 免费（glm-4.5, 4.5-air, 4-plus） |
| 硅基流动 | api.siliconflow.cn/v1 | DeepSeek-V3（Qwen2.5-72B/7B, DeepSeek-R1） |
| 豆包（方舟） | ark.cn-beijing.volces.com/api/v3 | doubao-seed-1-6（1-5-pro/lite） |
| 腾讯混元 | api.hunyuan.cloud.tencent.com/v1 | hunyuan-turbos-latest（pro/standard/lite） |
| 百度千帆 | qianfan.baidubce.com/v2 | ernie-4.5-turbo-128k（turbo-32k, speed-128k） |
| 零一万物 | api.lingyiwanwu.com/v1 | yi-lightning（yi-large, medium） |
| MiniMax | api.minimaxi.com/v1 | MiniMax-M1（Text-01, abab6.5s） |
| Google Gemini | generativelanguage.googleapis.com/v1beta/openai | gemini-2.5-flash（2.5-pro, 2.0-flash） |
| OpenAI | api.openai.com/v1 | gpt-4o-mini（gpt-4o, 4.1-mini, 4.1, o4-mini） |
| xAI Grok | api.x.ai/v1 | grok-3-mini（grok-3, grok-4） |
| OpenRouter | openrouter.ai/api/v1 | openai/gpt-4o-mini（deepseek, qwen, claude 聚合） |
| Ollama（本地） | 127.0.0.1:11434/v1 | qwen2.5:7b（免 Key） |
| 自定义 | 任意 OpenAI 兼容端点 | 自填 |

> 端点与模型名可能随供应商迭代变化（如豆包需以方舟控制台开通的接入点名为准）；如遇失效，选「自定义」手填，或在设置面板覆盖任意字段。
> API Key 存于 VS Code SecretStorage（操作系统级加密），不会出现在配置文件或日志中。

## 任务运行器（lite 模式）

内置运行器以你配置的 LLM 驱动一个轻量协调循环：

- 模型可输出 `[CMD] <命令>`（白名单前缀 + 逐条审批）、`[WRITE] <相对路径>` + 代码围栏（写入文件）、`[DONE] <总结>`
- 所有交互写入 `.zero/runs/{runId}/transcript.md`，状态由 run.json 跟踪，支持断点续跑
- 白名单外命令强制逐条确认；`--` 危险操作（push/删分支/发布）不在白名单内
- 完整多 Agent 协议仍建议配合 Copilot/Cline 使用（安装器已自动接线）

## 与 Copilot / Cline 的关系

扩展安装时会自动接线 IDE（copilot-instructions.md / 聊天模式 / .clinerules），
让 Copilot/Cline 直接识别 Zero——扩展本身则提供**独立于 Copilot 的入口**（用自己的 LLM API）。
