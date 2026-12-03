# 实施计划

## 1. 总体路线

| 阶段 | 内容 | 交付物 | 工期 | 验收标准 | 状态 |
|---|---|---|---|---|---|
| P0 脚手架 | 目录与规范文档 | 5 目录 + README + spec 六篇 | 0.5d | 结构齐全，说明清晰 | ✅ 完成 |
| P1 角色层 | Agent 定义 | zero + 9 个 Agent .md | 1d | frontmatter 齐全，边界明确 | ✅ 完成 |
| P2 协议层 | 运行协议 | protocol.md + 工件模板 + run.json 校验脚本 | 1d | 状态机/模板定稿，validate-run 可用 | ✅ 完成 |
| P3 脚本层 | 内置基础脚本 | lib×5 + search×2 + quality×1 + git×3 + deploy×2 + knowledge×2 | 2d | 语法零错误；示例运行输出合法 JSON | ✅ 完成 |
| P4 Skill 层 | 内置 Skill | 10 个 YAML + index.json | 1d | validate-skill 全部通过 | ✅ 完成 |
| P5 集成层 | Copilot 接入 | prompt/zero-bootstrap.md + 使用说明 | 1d | 引导词可直接粘贴使用 | ✅ 完成 |
| P6 试点调优 | 权重与阈值 | 调优记录 | 持续 | 3 类试点（BUGFIX-S / FEATURE-M / RESEARCH）≥85 分 | ⏳ 待试点 |

## 2. 里程碑

- **M1**（P0–P2）：设计基线冻结 ✅
- **M2**（P3–P4）：能力层可自测 ✅
- **M3**（P5）：Copilot 端到端可用 ✅
- **M4**（P6）：试点通过，进入常态使用 ⏳

## 3. 试点场景（P6 建议顺序）

1. **BUGFIX-S**：修复一个明确小缺陷 —— 验证精简队列（analyst→executor→tester→quality→knowledge）。
2. **FEATURE-M**：实现一个中等功能 —— 验证完整队列 + 批量搜索 + 评分门禁 + 重工流程。
3. **RESEARCH**：技术选型调研 —— 验证批量搜索提速、通用 Agent、research 权重 profile。

## 4. 风险与对策

| 风险 | 影响 | 对策 |
|---|---|---|
| Copilot 上下文长度受限 | 长任务丢上下文 | 工件落盘 + 按需读取 + run.json 断点续跑 |
| PS5 / PS7 环境差异 | 脚本兼容问题 | 统一 PS5 兼容写法（无三元/无 ??）；runspace 池并行 |
| 评分主观性 | 门禁不稳 | 证据强制 + score.py 统一汇总 + profile 权重 |
| 误操作（git/部署） | 破坏仓库/环境 | 白名单 + -Confirm + 高危用户确认 |
| 知识库膨胀 | 检索噪音 | 标签治理；后续可加 90 天未引用降权 |

## 5. 后续演进（非本期）

- 任务指标看板（.zero/metrics 聚合评分与耗时趋势）。
- 知识库语义检索（依赖宿主能力）。
- 多 Run 并行与优先级调度。
- Skill 生态：用户自定义 Skill 目录（skills/custom/）。

## 6. v1.0.0 交付清单（2026-11-21）

- 目录：agent / skill / scripts / knowledge / spec（+ spec/prompt）。
- agents/：README + 10 个定义（zero + 9 任务 Agent）。
- skills/：README + 10 个 YAML + index.json。
- scripts/：README + 15 个脚本（lib×5、search×2、quality×1、git×3、deploy×2、knowledge×2）。
- knowledge/：README + index.json + 三个子目录（patterns/decisions/tasks）。
- spec/：architecture / agents / protocol / quality-scoring / skill-script / implementation-plan + prompt/zero-bootstrap。
- 验证：全部 Python 脚本编译检查通过；validate-skill 全通过；关键脚本冒烟测试通过；git 仓库已初始化并首次提交。
