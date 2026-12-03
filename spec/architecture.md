# Zero 系统总体架构

版本 1.0.0（2026-11-21）｜ 关联：`agents.md` / `protocol.md` / `quality-scoring.md` / `skill-script.md` / `implementation-plan.md`

## 1. 系统定位与设计原则

Zero 是**外挂式多 Agent 任务增强系统**，宿主为 VS Code Copilot Chat：

1. **外挂无侵入**：不安装守护进程、不监听端口、不修改 VS Code / 项目默认配置。
2. **文件即接口**：以「文件为接口、终端为执行器」——Copilot 读取 `agents/`、`skills/` 完成角色装配，经集成终端运行 `scripts/` 脚本完成现实操作。
3. **动态装配**：Zero 按任务分类 × 复杂度选择队列模板；任务不同，Agent 队列不同。
4. **证据驱动**：每一步产出可核查工件，评分必须附证据（文件:行号 / 测试输出 / 日志路径）。
5. **安全优先**：脚本白名单制；危险操作二次确认；禁止修改端口等默认配置。
6. 一次任务 = 一个 Run，全部中间产物落盘 `.zero/runs/{runId}/`，可审计、可回放、可断点续跑。

## 2. 总体架构图

```text
┌────────────────────────── VS Code（宿主）──────────────────────────┐
│                     Copilot Chat ｜ 集成终端                        │
│   用户 ──bootstrap 引导词──▶ ┌─────────────────────────────┐       │
│                             │  Zero 协调器 (agents/zero.md) │       │
│                             │  分类▸复杂度▸队列装配▸调度     │       │
│                             │  ▸质量门禁▸重工循环▸收尾      │       │
│                             └──────┬──────────────┬────────┘       │
│                  读取角色/Skill     │              │ 执行脚本       │
│                       ▼            ▼              ▼                │
│                agents/ skills/   .zero/runs/{id}/  scripts/          │
│                （定义层）       （运行态·共享内存） （操作层）        │
│                       ▲              │ 沉淀                         │
│                       └── 检索 ◀── knowledge/（本地知识库）          │
└─────────────────────────────────────────────────────────────────────┘
```

## 3. 核心概念

| 概念 | 载体 | 说明 |
|---|---|---|
| Agent | `agents/*.md` | 角色 = 人格 + 职责 + 流程 + 边界；不含实现逻辑 |
| Skill | `skills/*.yaml` | 能力 = 触发条件 + 参数 + 步骤 + 成功判据 |
| Script | `scripts/**/*.py` | 现实操作 = 参数化脚本，末行 JSON 结果 + 退出码 |
| Run | `.zero/runs/{runId}/` | 一次任务执行的实例与全部工件 |
| Score | `05-quality-report.json` | 100 分制评分，质量门禁唯一依据 |
| Knowledge | `knowledge/**` | 模式 / 决策 / 复盘，反哺后续任务检索 |
| Hook | `hooks/{事件}/*.py` | 生命周期钩子：状态机事件点自动执行的守卫/扩展 |
| Plugin | `plugins/{name}/` | 插件包：聚合 agents/skills，零配置自动发现 |

**三层模型**：Agent（谁来做）→ Skill（做什么、怎么编排）→ Script（真正落地）。Agent 之间不直接对话，通过 Run 工作区交接文件传递上下文。

## 4. 目录结构

```text
zero/
├── install.py      # ⑦ 安装工具：python install.py --target <项目>（生成 .zero 完整运行时）
├── agents/         # ① 10 个 Agent 角色定义（zero + 9 任务 Agent；agents/custom/ 自定义）
├── skills/         # ② 10 个 Skill YAML + index.json 注册表（skills/custom/ 自定义）
├── scripts/        # ③ 15 个基础脚本：lib / search / quality / git / deploy / knowledge
├── hooks/          # ④ 生命周期钩子：pre-execute 等事件点的守卫/扩展脚本
├── plugins/        # ⑤ 插件包：plugins/{name}/agents|skills 零配置自动发现
├── knowledge/      # ⑥ patterns / decisions / tasks + index.json
├── spec/           # 规范 + prompt/zero-bootstrap.md 引导词
└── .zero/runs/     # 运行态（gitignore，自动生成）
```

## 5. 运行生命周期（状态机）

```text
RECEIVED → CLASSIFIED → PLANNING → EXECUTING → TESTING → QUALITY_GATE
   ├─(≥85)→ CLOSING → KNOWLEDGE → ARCHIVED
   ├─(70–84)→ FIX_LOOP（修复一次后复审，仅 1 轮）
   └─(<70)→ REWORK（修复建议并入计划回执行员；上限 S:1/M:2/L:2/XL:3，超限 ABORTED）
任何阶段致命错误 → ABORTED（保留现场，输出失败报告）
```

## 6. 任务分类 × 复杂度 → 动态队列

**分类**（9 类）：FEATURE / BUGFIX / REFACTOR / TEST / DOCS / OPS_GIT / OPS_DEPLOY / RESEARCH / GENERAL
**复杂度**：S（≤0.5h）/ M（≤2h）/ L（≤1d）/ XL（跨天多阶段）

| 分类 | 默认队列 |
|---|---|
| FEATURE | analyst → planner → executor → tester → quality → [git-operator] → knowledge-updater |
| BUGFIX | analyst → executor → tester → quality → [git-operator] → knowledge-updater |
| REFACTOR | analyst → planner → executor → tester → quality → git-operator → knowledge-updater |
| TEST | analyst → tester → quality → knowledge-updater |
| DOCS | analyst → executor → quality → knowledge-updater |
| OPS_GIT | git-operator → quality → knowledge-updater |
| OPS_DEPLOY | deploy-operator → quality → knowledge-updater |
| RESEARCH | analyst(批量搜索) → general → quality → knowledge-updater |
| GENERAL | general → quality → knowledge-updater |

动态调整：S 级合并分析+规划；XL 插入阶段评审；分类不明先走 RESEARCH；[git-operator] 由用户是否要求版本管理决定。

## 7. 批量搜索机制

- 入口：`skills/batch-search.yaml` → `scripts/search/batch_search.py`（线程池并行，Python 标准库实现）。
- 输入：`-Queries`（多查询词）× `-Scope code,docs,knowledge`；一次枚举文件多查询复用。
- 输出：结构化 JSON（每查询命中数、文件:行、片段、Top 文件）+ `summarize.py` 生成的证据化 Markdown。
- 检索默认含 knowledge/ 范围 → 「越用越聪明」闭环。

## 8. 质量评分系统（概览）

100 分制六维度加权（dev profile）：完成度25 / 正正确性25 / 代码质量15 / 测试验证15 / 规范安全10 / 文档知识10；
ops、research 类使用不同权重（见 `quality-scoring.md`）。门禁：≥85 PASS；70–84 CONDITIONAL；<70 FAIL。
评分由 `scripts/lib/score.py` 统一汇总（单一事实源），一票否决项直通 FAIL。

## 9. 知识沉淀机制

收尾阶段 KnowledgeUpdater 从 Run 工件提炼 patterns / decisions / tasks 复盘；
经 `scripts/knowledge/add_entry.py` 入库（自动 frontmatter + sourceRun 可追溯 + 索引联动）；
下一任务的批量搜索默认检索 knowledge → 增强闭环。

## 10. VS Code Copilot 外挂集成

引导词见 `spec/prompt/zero-bootstrap.md`（复制粘贴到 Copilot Chat 即可）。要点：

- Copilot 只是被引导的执行宿主；系统全部状态在文件里。
- 换会话可通过读取 `run.json` 断点续跑（cursor 恢复）。
- 终端执行脚本时遵守脚本契约（参数化、末行 JSON、退出码、日志）。

## 11. 安全与约束

- Skill 只能调用注册过的脚本（白名单制：`skills/index.json`）。
- 危险操作（force push / 删分支 / 发布 / 写环境变量）必须显式 `-Confirm` 或用户确认。
- 禁止修改项目端口 / 默认配置（含 VS Code 设置）；健康检查仅只读探测。
- 所有脚本四级日志（DEBUG/INFO/WARN/ERROR），失败必须落 ERROR 并附上下文。
- 知识库写入仅限知识库更新员流程；每条知识必须带 sourceRun。

## 12. 非目标（本期不做）

后台服务 / 端口监听 / Web UI；跨仓库分布式调度；自动联网搜索（依赖宿主工具）；多 Run 并行调度。

## 13. 安装与分发（install.py）

其他用户一条命令把 Zero 安装到自己的项目（生成 `.zero/` 完整运行时）：

```sh
python <Zero仓库>/install.py --target <项目路径>          # local：完整安装（默认）
python <Zero仓库>/install.py --target <项目路径> --mode link   # link：零拷贝引用仓库
python <Zero仓库>/install.py --target <项目路径> --force       # 重装（保留自定义资产）
python <Zero仓库>/install.py --target <项目路径> --uninstall --force   # 卸载
```

**网络安装（单文件自包含，无需先克隆）**：

```sh
curl -fsSL https://raw.githubusercontent.com/Jorian93/zero/main/install.py -o install.py
python install.py --target <项目> --source https://github.com/Jorian93/zero.git
```

网络不稳定时安装器自动兜底（克隆重试 → 本地代理探测 → zip 归档下载）；
也可显式 `--proxy http://127.0.0.1:7890` 或 `--proxy auto`。

**IDE 自动识别**：安装时自动接线 Copilot（`.github/copilot-instructions.md` 每会话自动加载 +
`.github/chatmodes/zero.chatmode.md` 聊天模式）与 Cline（`.clinerules` 每消息注入）；
带标记管理区块幂等写入（已有文件合并、重装替换、卸载清理），`--no-ide` 可关闭。

- local 模式生成 `{项目}/.zero/`（agents/skills/scripts/hooks/plugins/knowledge/spec + 引导词 + runs），
  自动改写引导词路径、安装后自检（编译 + Skill 契约校验含插件发现）；
- 重装保留：`agents/custom`、`skills/custom`、`hooks/custom`、`plugins`、`knowledge`、`skills/index.json`；
- 目标 `.gitignore` 仅追加 `.zero/runs/`、`.zero/logs/`（框架文件建议入库共享）。

