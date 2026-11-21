# agent/ — Agent 角色定义

每个 Agent 一个 Markdown 文件（全小写命名），由 Zero 协调器在装配队列时按需读取。
定义 = YAML frontmatter（机器可读）+ 正文（角色、职责、流程、输出规范、边界）。

## 文件清单（v1.0.0 已交付）

| 文件 | 角色 | 说明 |
|---|---|---|
| `zero.md` | Zero 协调器 | 任务分类、队列规划、调度、质量门禁、重工循环、收尾 |
| `analyst.md` | 任务分析员 | 需求澄清、批量搜索、上下文与风险识别 |
| `planner.md` | 任务规划员 | 小目标分解、步骤排序、验收标准制定 |
| `executor.md` | 执行员 | 按计划逐步实现目标，记录执行日志 |
| `tester.md` | 测试员 | 测试用例设计、执行与测试报告 |
| `quality.md` | 质量员 | 依据 rubric 打分（100 分制）、给证据与修复建议 |
| `general.md` | 通用 Agent | 兜底处理通用 / 调研类子任务 |
| `git-operator.md` | Git 操作员 | 分支 / 提交 / 合并 / 标签 / 冲突处理 |
| `deploy-operator.md` | 部署操作员 | 构建 / 打包 / 发布 / 健康检查 |
| `knowledge-updater.md` | 知识库更新员 | 任务完成后提炼模式 / 决策 / 复盘并更新索引 |

## frontmatter 必填字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string | 唯一标识，如 `analyst` |
| `name` | string | 中文名，如 `任务分析员` |
| `role` | string | 角色代码（与文件名一致） |
| `version` | string | 语义化版本，如 `1.0.0` |
| `skills` | string[] | 绑定的 Skill id 列表（对应 `skill/` 下定义） |
| `outputs` | string[] | 产出工件（相对 Run 工作区，如 `01-analysis.md`） |

## 约定

- 正文按固定小节组织：`# 角色` / `# 职责` / `# 工作流程` / `# 输出规范` / `# 边界（禁止事项）`。
- Agent 之间不直接对话，一律通过 Run 工作区交接文件传递上下文（见 `spec/protocol.md`）。
- Agent 定义变更须升版本号，并在文件末尾「变更记录」登记。
- 职责细则见 `spec/agents.md` §4。

## 变更记录

- 1.0.0（2026-11-21）：初始版本，10 个 Agent 定义全部交付。
