# Zero — 外挂式多 Agent 任务增强系统（VS Code Copilot）

Zero 是一个运行在 VS Code Copilot Chat 中的外挂式多 Agent 协作系统：以 **Zero 协调器** 为核心，按任务分类**动态规划 Agent 队列**（任务分析员、任务规划员、执行员、测试员、质量员、Git 操作员、部署操作员、知识库更新员、通用 Agent），将任务分解为可执行的小目标并逐步完成，以 **100 分制质量评分** 作为阶段门禁，任务完成后由知识库更新员把经验**沉淀到本地知识库**，形成越用越聪明的增强闭环。

## 设计原则

1. **外挂无侵入**：不安装服务、不监听端口、不修改 VS Code / 项目默认配置；一切通过「文件 + 终端脚本」驱动。
2. **文件即接口**：Agent 定义、Skill、交接工件、评分报告、知识条目全部是结构化文件，Copilot 可直接读写。
3. **动态装配**：Zero 按任务分类 × 复杂度选择队列模板；任务不同，Agent 队列不同。
4. **证据驱动**：每一步产出可核查的工件与日志，评分必须附证据（文件:行号 / 测试输出 / 日志路径）。
5. **安全优先**：危险操作（force push、删除、发布）必须二次确认；脚本禁止修改端口等默认配置。

## 目录结构

| 目录 | 用途 |
|---|---|
| `agents/` | Agent 角色定义（Markdown + frontmatter）：Zero 协调器 + 9 个任务 Agent |
| `agents/` | Agent 角色定义（Markdown + frontmatter）：Zero 协调器 + 9 个任务 Agent；`agents/custom/` 放自定义 |
| `skills/` | Skill 能力定义（YAML）：触发条件、参数、步骤、调用的脚本、成功判据；`skills/custom/` 放自定义 |
| `scripts/` | 现实操作脚本层（Python 3.8+）：批量搜索、评分计算、Git/部署辅助、知识库读写 |
| `hooks/` | 生命周期钩子：pre-execute 等状态机事件点自动执行的守卫/扩展脚本 |
| `plugins/` | 插件包：`plugins/{name}/agents|skills` 零配置自动发现（含示例 hello 插件） |
| `knowledge/` | 本地知识库：模式(patterns)、决策(decisions)、任务复盘(tasks)与索引 |
| `spec/` | 规范与方案：架构、Agent 清单、协议、评分细则、Skill/Script 契约、实施计划 |
| `install.py` | 安装工具：把 Zero 安装到其他项目，生成 `.zero/` 完整运行时 |
| `.zero/runs/` | 运行态（自动生成，不入库）：每次任务的工件、日志与状态，支持断点续跑 |

## 安装到你的项目

**方式一：网络安装（推荐，无需先克隆仓库）**

```powershell
# Windows（PowerShell）：下载单文件安装器，从 GitHub 拉取源安装
Invoke-WebRequest https://raw.githubusercontent.com/Jorian93/zero/main/install.py -OutFile install.py
python install.py --target d:\workspace\code\你的项目 --source https://github.com/Jorian93/zero.git
```

```sh
# Linux / macOS
curl -fsSL https://raw.githubusercontent.com/Jorian93/zero/main/install.py -o install.py
python install.py --target /path/to/project --source https://github.com/Jorian93/zero.git
```

**方式二：克隆后本地安装**

```sh
git clone https://github.com/Jorian93/zero.git
python zero/install.py --target <你的项目>          # 生成 {项目}/.zero 完整运行时 + 引导词
```

其他选项：`--mode link`（零拷贝引用仓库）/ `--force`（重装并保留自定义资产）/ `--uninstall --force`（卸载）/
`--proxy http://127.0.0.1:7890`（显式代理）/ `--branch <分支>`。
安装器为**自包含单文件**（自检含编译 + Skill 契约校验），下载后单独运行只需 git + python。

**网络不稳定（连接被重置）？** 安装器内置三级兜底：git 克隆自动重试 3 次 →
直连失败时自动探测本地代理（Clash 7890 / V2Ray 10809 等常见端口）重试 →
zip 归档直连下载（无需 git）。也可显式指定：`--proxy auto` 或 `--proxy http://127.0.0.1:7890`。

## IDE 自动识别（安装器自动接线，无需每次粘贴引导词）

安装时自动写入三个接入点（`--no-ide` 可关闭；卸载时按标记自动清理，不碰你的原有内容）：

| 接入点 | 文件 | 生效方式 |
|---|---|---|
| Copilot 仓库指令 | `.github/copilot-instructions.md` | **每次会话自动加载**（消息加 `[ZERO]` 前缀更稳） |
| Copilot 聊天模式 | `.github/chatmodes/zero.chatmode.md` | 聊天模式下拉选 **Zero**（`+Zero`，VS Code 1.101+） |
| Cline 常驻规则 | `.clinerules`（或 `.clinerules/zero.md`） | **每条消息自动注入** |

写入采用**带标记的管理区块**：目标已有这些文件时追加合并（原内容保留），重装原位替换不重复。
团队协作建议把 `.github/`、`.clinerules`、`.zero/` 一并提交——同事 clone 后即自动获得 Zero 能力。

## 快速开始（在 Copilot Chat / Cline 中引导 Zero）

1. 打开 VS Code Copilot Chat（Agent 模式效果最佳）。
2. 粘贴引导词（完整版见 `spec/prompt/zero-bootstrap.md`）：

   ```text
   你是 Zero 协调器。请读取 d:\workspace\code\zero\agents\zero.md 并按其协议接管以下任务：
   <在此粘贴你的任务描述>
   ```

3. Zero 将依次执行：任务分类 → 公布 Agent 队列 → 逐步执行并落盘工件 → 100 分制质量评分 → 知识沉淀与归档。

## 核心流程

```text
任务 → 分类(FEATURE/BUGFIX/REFACTOR/TEST/DOCS/OPS_GIT/OPS_DEPLOY/RESEARCH/GENERAL)
     → 复杂度(S/M/L/XL) → 动态装配 Agent 队列
     → 分析(批量并行搜索) → 规划(小目标分解) → 执行(Skill 调用 Script) → 测试
     → 质量门禁(≥85 通过 / 70–84 修复复审 / <70 重工) → Git/部署(可选) → 知识沉淀 → 归档
```

## 文档导航

- `spec/architecture.md` — 总体架构与运行机制
- `spec/agents.md` — Agent 清单、职责细则与队列模板
- `spec/protocol.md` — 运行工作区、状态机与交接协议
- `spec/quality-scoring.md` — 100 分制评分细则与门禁规则
- `spec/skill-script.md` — Skill 与 Script 契约及首批清单
- `spec/implementation-plan.md` — 分阶段实施计划与验收标准

## 版本

- v1.2.0（2026-11-21）：目录结构重构（agent→agents、skill→skills）；新增 hooks 生命周期钩子、
  plugins 插件机制（零配置发现）；新增安装工具 install.py（一条命令生成项目 .zero 运行时，
  支持 local/link/--force 保留自定义资产/--uninstall）。
- v1.1.0（2026-11-21）：脚本层由 PowerShell 迁移至 Python；自定义 Agent 动态注册。
- v1.0.0（2026-11-21）：首个完整版本——目录脚手架、10 个 Agent 定义、10 个 Skill、
  15 个基础脚本、六篇 spec 规范与 Copilot 引导词。
