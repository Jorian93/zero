# agents/ — Agent 角色定义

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
| `skills` | string[] | 绑定的 Skill id 列表（对应 `skills/` 下定义） |
| `outputs` | string[] | 产出工件（相对 Run 工作区，如 `01-analysis.md`） |

## 约定

- 正文按固定小节组织：`# 角色` / `# 职责` / `# 工作流程` / `# 输出规范` / `# 边界（禁止事项）`。
- Agent 之间不直接对话，一律通过 Run 工作区交接文件传递上下文（见 `spec/protocol.md`）。
- Agent 定义变更须升版本号，并在文件末尾「变更记录」登记。
- 职责细则见 `spec/agents.md` §4。

## 自定义 Agent（动态注册）

系统**不维护硬编码 Agent 清单**：`scripts/lib/zagents.py` 扫描 `agents/`（含
`agents/custom/`）下的 `.md` 定义文件，解析 frontmatter `id:` 动态发现可用 Agent。
`validate_run.py`（run.json 的 queue）与 `validate_skill.py`（owners）均按动态发现校验，
**新增自定义 Agent 无需改任何代码**。

### 新增步骤

1. 推荐（`migrate.py --force` 重部署不会被覆盖）：创建 `agents/custom/{id}.md`；
   放 `agents/` 根目录亦可，但重部署时会随内置一起被主仓库版本覆盖。
2. frontmatter 与内置 Agent 相同：`id / name / role / version / skills / outputs`。
3. 正文按五节结构：角色 / 职责 / 工作流程 / 输出规范 / 边界（禁止事项）。
4. Zero 装配队列时可直接引用自定义 id；Skill 的 `owners` 同样支持自定义 id。

### 最小示例（agents/custom/sql-reviewer.md）

```markdown
---
id: sql-reviewer
name: SQL 审查员
role: sql-reviewer
version: 1.0.0
skills: []
outputs: ["03-execution/sql-review.md"]
---
# 角色
专审 SQL 变更的正确性、索引影响与注入风险。
# 职责
1. 审查迁移脚本与查询语句；2. 输出问题清单与修复建议。
# 工作流程 / # 输出规范 / # 边界（禁止事项）
（按需补全）
```

### 验证

```sh
# Agent 是否被识别（DEBUG 日志输出发现数量与来源）
python scripts/lib/validate_run.py --run-json <run.json>   # queue 含自定义 id 应通过
python scripts/lib/validate_skill.py                       # owners 含自定义 id 应通过
```

## 变更记录

- 1.2.0（2026-11-21）：目录重命名 agent→agents；发现范围扩展至 agents/custom/ 与
  plugins/*/agents/（插件 Agent 零配置接入）。
- 1.1.0（2026-11-21）：新增自定义 Agent 动态注册机制（zagents.py 发现 agents/ 与 agents/custom/）。
- 1.0.0（2026-11-21）：初始版本，10 个 Agent 定义全部交付。

