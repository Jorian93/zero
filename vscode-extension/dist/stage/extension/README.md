# Zero — 多 Agent 任务系统（VS Code / Cursor 扩展）

Zero 多 Agent 系统的图形交互入口：**一键安装 `.zero` 运行时、常见 LLM API 设置、任务运行面板、IDE 自动识别接线**。

## 功能

| 功能 | 说明 |
|---|---|
| 一键安装/更新 | 把 Zero 框架（agents/skills/scripts/hooks/plugins/knowledge/spec）安装到当前工作区 `.zero/`；网络三级兜底（git → zip → 本地源） |
| LLM API 设置 | DeepSeek / Moonshot / 通义千问 / 智谱 / Ollama / OpenAI / 自定义兼容端点；API Key 存 SecretStorage 加密区 |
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

| 服务商 | baseUrl 预设 | 模型预设 |
|---|---|---|
| deepseek | https://api.deepseek.com/v1 | deepseek-chat |
| moonshot | https://api.moonshot.cn/v1 | moonshot-v1-8k |
| qwen | https://dashscope.aliyuncs.com/compatible-mode/v1 | qwen-plus |
| zhipu | https://open.bigmodel.cn/api/paas/v4 | glm-4-flash |
| ollama | http://127.0.0.1:11434/v1 | qwen2.5:7b |
| openai | https://api.openai.com/v1 | gpt-4o-mini |
| custom | 自填 | 自填 |

API Key 存于 VS Code SecretStorage（操作系统级加密），不会出现在配置文件或日志中。

## 任务运行器（lite 模式）

内置运行器以你配置的 LLM 驱动一个轻量协调循环：

- 模型可输出 `[CMD] <命令>`（白名单前缀 + 逐条审批）、`[WRITE] <相对路径>` + 代码围栏（写入文件）、`[DONE] <总结>`
- 所有交互写入 `.zero/runs/{runId}/transcript.md`，状态由 run.json 跟踪，支持断点续跑
- 白名单外命令强制逐条确认；`--` 危险操作（push/删分支/发布）不在白名单内
- 完整多 Agent 协议仍建议配合 Copilot/Cline 使用（安装器已自动接线）

## 与 Copilot / Cline 的关系

扩展安装时会自动接线 IDE（copilot-instructions.md / 聊天模式 / .clinerules），
让 Copilot/Cline 直接识别 Zero——扩展本身则提供**独立于 Copilot 的入口**（用自己的 LLM API）。
