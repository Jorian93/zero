# 运行协议与交接规范

## 1. Run 工作区

路径：`.zero/runs/{yyyyMMdd-HHmmss}-{分类}-{slug}/`，如 `20260121-143210-feature-login`。

```text
run.json                 # 状态根文件（Zero 维护，断点续跑依据）
01-analysis.md           # 分析：任务复述/验收口径/证据(文件:行)/依赖风险/信息缺口
02-plan.md               # 计划：goals[] + steps[]（含验收标准与风险）
03-execution/            # 执行：step-NN.md / general.md / git-ops.md / deploy.md
04-test-report.md        # 测试报告
test-cases.json          # 用例数据
05-quality-report.json   # 质量评分报告
06-knowledge.md          # 知识沉淀清单
final-report.md          # Zero 最终报告
logs/                    # 脚本日志 + batch-search.json 等中间产物
```

## 2. run.json 结构

```json
{
  "runId": "20260121-143210-feature-login",
  "task": "原始任务描述",
  "classification": "FEATURE",
  "complexity": "M",
  "queue": ["analyst", "planner", "executor", "tester", "quality", "knowledge-updater"],
  "cursor": 3,
  "state": "EXECUTING",
  "reworkCount": 0,
  "fixLoopUsed": false,
  "parentRun": null,
  "scores": [ { "at": "2026-01-21T15:02:11", "total": 78, "result": "CONDITIONAL" } ],
  "artifacts": {
    "analysis": "01-analysis.md",
    "plan": "02-plan.md",
    "execution": "03-execution/",
    "test": "04-test-report.md",
    "quality": "05-quality-report.json",
    "knowledge": "06-knowledge.md"
  },
  "createdAt": "2026-01-21T14:32:10",
  "updatedAt": "2026-01-21T15:02:11"
}
```

字段校验由 `scripts/lib/validate_run.py` 完成（必填字段、枚举、queue 合法性、期望状态）。
queue 中的 Agent 以 `agents/` 目录**动态发现**为准（内置 + `agents/custom/` 自定义，见 `scripts/lib/zagents.py`）。

**状态枚举**：RECEIVED / CLASSIFIED / PLANNING / EXECUTING / TESTING / QUALITY_GATE / FIX_LOOP / REWORK / CLOSING / KNOWLEDGE / ARCHIVED / ABORTED
**分类枚举**：FEATURE / BUGFIX / REFACTOR / TEST / DOCS / OPS_GIT / OPS_DEPLOY / RESEARCH / GENERAL
**复杂度枚举**：S / M / L / XL

## 3. 状态机转移

| 当前状态 | 事件 | 下一状态 | 动作 |
|---|---|---|---|
| RECEIVED | 分类完成 | CLASSIFIED | 写 run.json（queue/cursor=0） |
| CLASSIFIED | 开始分析/规划 | PLANNING | 调度首个 Agent |
| PLANNING | 计划产出 | EXECUTING | cursor 前进 |
| EXECUTING | 步骤全部完成 | TESTING | 调度测试员 |
| TESTING | 测试报告产出 | QUALITY_GATE | 调度质量员 |
| QUALITY_GATE | score≥85 | CLOSING | 记录 scores[] |
| QUALITY_GATE | 70≤score<85 且未用过修复 | FIX_LOOP | fixList 交执行员修复 |
| FIX_LOOP | 修复完成 | QUALITY_GATE | 复审（仅此一轮） |
| QUALITY_GATE | score<70 且未超重工上限 | REWORK | 建议并入 02-plan.md（版本+1），回执行员 |
| QUALITY_GATE | score<70 且超上限 | ABORTED | 输出失败报告，保留现场 |
| CLOSING | 收尾完成 | KNOWLEDGE | 调度知识库更新员 |
| KNOWLEDGE | 沉淀完成 | ARCHIVED | 写 final-report.md，Run 关闭 |
| 任意 | 致命错误 | ABORTED | ERROR 日志 + 失败报告 |

## 3.1 钩子事件（Hooks）

Zero 在状态机事件点自动执行 `hooks/{事件}/` 下的钩子脚本（按文件名顺序串行），
任一钩子 `ok=false` 时阻断该阶段推进，由 Zero 决策重试或中止：

| 事件 | 触发时机 | 内置示例 |
|---|---|---|
| pre-execute | 进入 EXECUTING（执行员开工前） | guard.py（状态防线） |
| post-test | 测试报告产出后 | — |
| quality-gate | 进入评分前 | — |
| knowledge-saved | 知识入库后 | — |
| task-done | Run 归档时 | — |

钩子遵守脚本契约（argparse / 末行 JSON / 退出码 / zlog 日志）；自定义钩子放 `hooks/custom/{事件}/`。

## 4. 调度指令与回执（Copilot 对话中的结构化块）

```text
Zero 派单：[DISPATCH] run={runId} agent={agentId} input={上游工件} step={步骤id}
Agent 回执：[HANDOFF] run={runId} agent={agentId} output={产出工件} status=done|blocked reason={原因}
```

## 5. 交接工件 frontmatter

```yaml
---
runId: 20260121-143210-feature-login
stage: analysis        # analysis|plan|execution|test|quality|knowledge
agent: analyst
prev: null            # 上游工件
next: planner         # 下游角色或 end
classification: FEATURE
complexity: M
score: null           # 仅 05-quality-report.json 填写
---
```

## 6. 工件模板要点

- **01-analysis.md**：任务复述与验收口径 / 证据清单（文件:行 + 摘要）/ 相关模块与依赖 / 风险清单 / 信息缺口与假设。
- **02-plan.md**：`goals[](id, desc, acceptance)`、`steps[](id, goalId, owner, skills, scripts, acceptance, risk)`、里程碑说明；版本号与变更记录。
- **03-execution/step-NN.md**：stepId/goalId/验收标准 / 改动清单 / 命令与输出摘要（引日志路径）/ 自检结论 / 遗留问题。
- **04-test-report.md**：用例表 / 通过率 / 失败分析 / 覆盖说明。`test-cases.json`：`[{id, goalId, kind, input, expected, actual, status}]`。
- **05-quality-report.json**：见 `quality-scoring.md` §6。
- **06-knowledge.md**：入库条目清单（id/类型/标题/路径）或「无可沉淀理由」。

## 7. 错误处理与重工循环

- Agent 级失败：BLOCKED 回执 → Zero 决策：重试（≤2）/ 换路径（回规划员）/ 中止（ABORTED）。
- 质量门禁 FAIL：修复建议并入计划 → 回执行员；上限 S:1 / M:2 / L:2 / XL:3，每次 `reworkCount+1`。
- CONDITIONAL：FIX_LOOP 仅 1 轮，修复项复审通过即 PASS。
- 断点续跑：新会话读取 run.json，校验通过后从 `queue[cursor]` 恢复。

## 8. 日志规范

- 级别：DEBUG（排查）/ INFO（关键动作）/ WARN（可恢复异常）/ ERROR（失败，必须附上下文）。
- 所有脚本经 `lib/zcommon.py` 写 `{RunDir}/logs/{脚本名}-{yyyyMMdd}.log`；Agent 工件只引用日志路径。
- 时间一律 ISO8601 本地时区。
