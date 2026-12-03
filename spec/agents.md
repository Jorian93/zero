# Agent 清单与动态装配

## 1. 装配机制

Zero 在 CLASSIFIED 阶段确定（分类, 复杂度）后：

1. 选择队列模板（§3）→ 2. 按复杂度裁剪（S 合并分析+规划；XL 插阶段评审）→ 3. 绑定各 Agent 的 Skill
→ 4. 写入 `run.json` 的 `queue` 字段 → 逐个串行调度。
5. 队列中的 Agent **以 agents/ 目录动态发现为准**（内置 + `agents/custom/` 自定义，
   由 `scripts/lib/zagents.py` 解析 frontmatter id 注册）——新增自定义 Agent 无需改代码。

Agent 间不直接通信：上游产出工件 + frontmatter，下游读取后开工（见 `protocol.md`）。

## 2. Agent 总表

| # | Agent | 定义文件 | 核心职责 | 关键产出 | 绑定 Skill |
|---|---|---|---|---|---|
| 0 | Zero 协调器 | `agents/zero.md` | 分类、队列规划、调度、门禁、重工、收尾 | run.json、final-report.md | task-classification、quality-review |
| 1 | 任务分析员 | `agents/analyst.md` | 需求澄清、批量搜索、上下文/风险识别 | 01-analysis.md | batch-search、context-collect |
| 2 | 任务规划员 | `agents/planner.md` | 小目标分解、步骤与验收标准 | 02-plan.md | task-decomposition |
| 3 | 执行员 | `agents/executor.md` | 按步实现、记录执行日志 | 03-execution/step-NN.md | code-implement |
| 4 | 测试员 | `agents/tester.md` | 用例设计/执行/报告 | 04-test-report.md、test-cases.json | test-generation |
| 5 | 质量员 | `agents/quality.md` | 六维度打分、证据、修复建议 | 05-quality-report.json | quality-review |
| 6 | 通用 Agent | `agents/general.md` | 通用/调研类子任务兜底 | 03-execution/general.md | batch-search、context-collect |
| 7 | Git 操作员 | `agents/git-operator.md` | 分支/提交/标签/冲突 | 03-execution/git-ops.md | git-ops |
| 8 | 部署操作员 | `agents/deploy-operator.md` | 构建/发布/健康检查 | 03-execution/deploy.md | deploy-ops |
| 9 | 知识库更新员 | `agents/knowledge-updater.md` | 提炼模式/决策/复盘、更新索引 | knowledge/ 新条目、06-knowledge.md | knowledge-capture |

## 3. 队列模板

见 `architecture.md` §6 的 9 类默认队列。裁剪规则：

- **S 级**：analyst 与 planner 合并为 analyst 兼任规划（02-plan.md 仍必须产出）。
- **M/L 级**：标准队列。
- **XL 级**：按里程碑拆为多个子 Run（run.json 记录 parentRun 字段），每个子 Run 独立评分归档。
- 分类不明：先走 RESEARCH 队列，证据充分后再重分类。

## 4. 职责细则（摘）

各 Agent 完整定义以 `agents/*.md` 为准（角色/职责/工作流程/输出规范/边界五节），此处仅列关键边界：

- **Zero**：不写业务代码；不篡改评分；未确认不执行危险操作；串行调度。
- **Analyst**：不设计方案不写码；证据必须真实（文件:行）；澄清请求最多一次。
- **Planner**：3–9 个 SMART 目标；每步有 acceptance；不扩范围。
- **Executor**：一次一步；遵循项目规范；脚本经白名单；失败即 BLOCKED 上报；不虚报完成。
- **Tester**：正常/边界/异常三类；真实执行；不修业务代码让测试通过。
- **Quality**：证据化打分；total/result 必须来自 score.py；独立性不受干扰。
- **General**：只读调研；事实与推断分开标注。
- **Git Operator**：危险操作需确认；不提交计划外文件与运行态。
- **Deploy Operator**：只读探测；不改端口配置；发布需确认；失败重试≤2。
- **Knowledge Updater**：可复用+有证据+不重复才入库；必须带 sourceRun。

## 5. Agent 定义文件规范

frontmatter：`id / name / role / version / skills[] / outputs[]`；
正文固定五节：`# 角色` `# 职责` `# 工作流程` `# 输出规范` `# 边界（禁止事项）`；
文件末尾附 `## 变更记录`。变更须升版本并登记。
