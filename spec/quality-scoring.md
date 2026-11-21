# 质量评分系统（100 分制）

## 1. 原则

1. **证据驱动**：每项得分必须引用工件 / 日志 / 测试输出，无证据不得给分。
2. **独立性**：质量员独立评分，Zero 只采信 `05-quality-report.json`。
3. **口径统一**：total 与 result 由 `scripts/lib/score.py` 统一计算（权重单一事实源），禁止手填。

## 2. 维度定义（六维度）

| 维度 | 代号 | 考察点 |
|---|---|---|
| 完成度 | completeness | 计划目标全部达成、无 TODO/FIXME 残留、需求点逐条核对 |
| 正确性 | correctness | 编译/构建通过、行为符合验收口径、无回归、命令真实执行过 |
| 代码质量 | quality | 符合项目既有规范、命名与结构清晰、无重复、必要注释与日志 |
| 测试验证 | testing | 用例覆盖正常/边界/异常、全部真实执行、失败有用例记录 |
| 规范与安全 | convention | 目录/命名/文件位置正确、**未改端口与默认配置**、无危险操作残留 |
| 文档与知识 | docs | 注释充分、文档同步、知识沉淀条目合格 |

## 3. 权重 Profile

| profile | 完成度 | 正确性 | 代码质量 | 测试 | 规范安全 | 文档知识 | 适用分类 |
|---|---|---|---|---|---|---|---|
| dev | 25 | 25 | 15 | 15 | 10 | 10 | FEATURE / BUGFIX / REFACTOR / TEST / DOCS |
| ops | 30 | 30 | 10 | 10 | 15 | 5 | OPS_GIT / OPS_DEPLOY |
| research | 30 | 25 | 10 | 10 | 10 | 15 | RESEARCH / GENERAL |

## 4. 单维度打分指南

- **100% 档**：全部满足且有证据。
- **60–90% 档**：满足主体，存在不影响验收的小瑕疵（须列出）。
- **30–60% 档**：部分满足，存在影响使用的问题。
- **0–30% 档**：基本未满足或无证据。
- 完成度可按比例计算：达成目标数 ÷ 总目标数 × 权重；其余维度按检查单逐项评估。

## 5. 门禁阈值与处置

| 总分 | 结论 | 处置 |
|---|---|---|
| ≥85 | PASS | 进入收尾（CLOSING） |
| 70–84 | CONDITIONAL | 生成 fixList → 执行员修复 → 复审（FIX_LOOP 仅 1 轮） |
| <70 | FAIL | REWORK：建议并入 02-plan.md（版本+1）回执行员；超上限 ABORTED |

**一票否决项**（任一命中直接 FAIL，`vetoTriggered=true`）：

1. 编译/语法错误未解决；
2. 测试未执行却声称通过；
3. 触碰端口 / 默认配置；
4. 危险 git / 发布操作未经确认。

## 6. 评分报告格式（05-quality-report.json）

```json
{
  "runId": "20260121-143210-feature-login",
  "profile": "dev",
  "total": 87,
  "result": "PASS",
  "dimensions": {
    "completeness": { "score": 23, "max": 25, "evidence": ["02-plan.md#g1", "03-execution/step-01.md"] },
    "correctness":  { "score": 22, "max": 25, "evidence": ["logs/build-20260121.log"] },
    "quality":      { "score": 13, "max": 15, "evidence": ["03-execution/step-02.md"] },
    "testing":      { "score": 13, "max": 15, "evidence": ["04-test-report.md"] },
    "convention":   { "score": 9,  "max": 10, "evidence": [] },
    "docs":         { "score": 7,  "max": 10, "evidence": ["06-knowledge.md"] }
  },
  "vetoTriggered": false,
  "fixList": [ { "id": "F1", "severity": "minor", "item": "补充边界用例", "owner": "tester" } ],
  "summary": "一句话总评",
  "generatedAt": "2026-01-21T15:02:11"
}
```

## 7. 维度输入文件（dims.json，质量员编写）

```json
{
  "completeness": { "score": 23, "max": 25, "evidence": ["02-plan.md#g1"] },
  "correctness":  { "score": 22, "max": 25, "evidence": ["logs/build.log"] },
  "quality":      { "score": 13, "max": 15, "evidence": [] },
  "testing":      { "score": 13, "max": 15, "evidence": ["04-test-report.md"] },
  "convention":   { "score": 9,  "max": 10, "evidence": [] },
  "docs":         { "score": 7,  "max": 10, "evidence": [] }
}
```

## 8. 计算与报告脚本

```sh
# 仅计算（校验用）
python scripts/lib/score.py --dimensions-json dims.json --profile dev
# 生成完整报告（内部调用 score.py）
python scripts/quality/quality_report.py --run-dir .zero/runs/demo \
  --dimensions-json dims.json --profile dev --summary "总评" --fix-list-json fix.json
```

规则：缺失维度按 0 分计并 WARN；得分越界自动钳制到 [0, 权重]；max 与 profile 权重不一致时以 profile 为准并 WARN。
