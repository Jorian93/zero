# Skill 与 Script 契约

## 1. 三层关系

```text
Agent（谁来做，角色定义）→ Skill（做什么、怎么编排，YAML 声明）→ Script（真正落地，Python 实现）
```

Skill 是声明式编排；Script 是命令式实现；两者一一映射经 `skills/index.json` 注册（白名单）。

## 2. Skill YAML Schema（完整示例：批量搜索）

```yaml
# 批量并行搜索：任务识别与资料收集提速
id: batch-search                      # 唯一标识（与文件名一致）
version: 1.0.0                        # 语义化版本
description: 并行批量检索代码库/文档/知识库，产出带证据的资料摘要
owners: [analyst, general, zero]      # 可用该技能的 Agent
trigger: 分析阶段需要任务识别与资料收集时
params:                               # 参数声明（块映射）
  queries:
    type: array
    required: true
    description: 检索词列表（3-8 条为宜）
  scope:
    type: string
    default: "code,docs,knowledge"
    description: 检索范围，逗号分隔
steps:                                # 步骤序列（每步映射）
  - name: 并行检索
    script: scripts/search/batch_search.py
    args: "--queries {queries} --scope {scope} --max-per-query {maxPerQuery} --run-dir {runDir}"
  - name: 汇总摘要
    script: scripts/search/summarize.py
    args: "--input-json {runDir}/logs/batch-search.json --out-md {runDir}/01-analysis-evidence.md"
successCriteria: 生成摘要文件且每条查询有命中统计与证据引用
failurePolicy: retry(1) 后 fallback(降级为逐条串行搜索)
```

## 3. 字段说明

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | ✓ | 与文件名（去扩展名）一致 |
| `version` | ✓ | 语义化版本；破坏性变更升主版本 |
| `description` | ✓ | 一句话能力描述 |
| `owners` | ✓ | 数组；元素必须是已注册 Agent id |
| `trigger` | ✓ | 触发时机 |
| `params` | ✓ | 参数映射（可含 type/required/default/description/enum） |
| `steps` | ✓ | 步骤数组；每步 name 必填；script 可为 null（由 Agent 智能完成） |
| `successCriteria` | ✓ | 可核查的成功判据 |
| `failurePolicy` | ✓ | `abort` / `retry(n)` / `fallback(说明)` |

**占位符**：args 中 `{参数名}` 引用 params；`{runDir}` / `{runId}` 由运行时注入。

## 4. Script 契约

1. **位置**：`scripts/{域}/{名称}.py`；域 = lib / search / quality / git / deploy / knowledge。
2. **参数**：`argparse` + kebab-case 命名参数 + `--help`；禁止交互式输入。
3. **输出**：stdout 末行 JSON：`{ "ok": bool, "data": {...}, "error": null|"...", "logs": [] }`。
4. **退出码**：0 成功 / 1 一般错误 / 2 参数错误 / 3 环境缺失。
5. **日志**：导入 `lib/zcommon.py`；`zlog()` 四级日志写 stderr + `{RunDir}/logs/`。
6. **校验**：`scripts/lib/validate_skill.py` 检查 Skill schema 与引用脚本存在性。
7. **安全**：危险操作 `-Confirm`；禁止修改端口/默认配置；路径参数存在性校验。

## 5. 注册与发现

`skills/index.json`：`[ { id, version, owners, entry(主脚本|null), updated } ]`。
Zero 装配时只允许引用注册过的 Skill；Skill 引用的脚本必须真实存在（校验强制）。

## 6. 首批清单（v1.0.0）

| Skill | 主脚本 | 用途 |
|---|---|---|
| task-classification | —（Zero 智能判定） | 分类与复杂度评估 |
| batch-search | search/batch_search.py + summarize.py | 并行批量搜索 |
| context-collect | search/batch_search.py | 上下文收集 |
| task-decomposition | —（规划员） | 小目标分解 |
| code-implement | —（执行员） | 实现流程 |
| test-generation | —（测试员） | 用例执行 |
| quality-review | lib/score.py + quality/quality_report.py | 评分与报告 |
| git-ops | git/branch.py + commit.py + release.py | 仓库操作 |
| deploy-ops | deploy/build.py + healthcheck.py | 构建与健康检查 |
| knowledge-capture | knowledge/add_entry.py + update_index.py | 知识沉淀 |

## 7. 版本与变更

- Skill 与 Script 均语义化版本；变更须在文件头注释「变更记录」登记。
- 脚本修改后必须重跑自测示例；Skill 修改后必须通过 validate_skill.py 并同步 index.json。
