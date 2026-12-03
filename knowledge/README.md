# knowledge/ — 本地知识库

任务完成后由**知识库更新员**（`agents/knowledge-updater.md`）提炼沉淀，供后续任务的
批量搜索与上下文收集检索复用，让系统越用越聪明。

## 目录结构

```text
knowledge/
├── patterns/    # 可复用解法模式（何时用、怎么做、示例、反例）
├── decisions/   # 架构/技术决策记录（背景、决策、理由、影响）
├── tasks/       # 任务复盘（目标、队列、评分、踩坑、改进点）
└── index.json   # 索引：{ version, entries: [ { id, type, title, tags, path, sourceRun, createdAt, updated } ] }
```

## 条目 frontmatter 约定（由 add_entry.py 自动生成）

| 字段 | 说明 |
|---|---|
| `id` | `pattern-` / `decision-` / `task-` 前缀 + 时间戳短码 |
| `title` | 一句话标题（YAML 单引号安全转义） |
| `tags` | 检索标签数组（项目名、技术栈、任务分类） |
| `sourceRun` | 来源 Run 的 runId（硬性要求，可追溯） |
| `createdAt` | ISO8601 时间 |

## 更新规则

- 仅知识库更新员（或经 Zero 确认的等价流程）可写入；其他 Agent 只读。
- 入库判据：可复用 + 有证据（来自本次 Run）+ 不与现有条目重复（先查 index.json）。
- 通过 `scripts/knowledge/add_entry.py` 入库（自动更新索引）：

```sh
# entries.json: [ { "type": "pattern", "title": "...", "body": "...", "tags": ["a","b"] } ]
python scripts/knowledge/add_entry.py --entry-json entries.json --source-run <runId>

# 全量重建索引
python scripts/knowledge/update_index.py --knowledge-dir knowledge --rebuild
```

## 变更记录

- 1.0.0（2026-11-21）：初始版本（空库 + 索引结构就绪）。
