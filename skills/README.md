# skills/ — Skill 能力定义

Skill = Agent 的可复用能力：声明「何时用、需要什么参数、按哪些步骤调用哪些脚本、成功标准是什么」。
Skill 本身不含实现逻辑，现实操作全部委托给 `scripts/` 下的脚本执行。

## 文件清单（v1.0.0 已交付）

```text
skills/
├── task-classification.yaml   # 任务分类与复杂度评估（Zero 专用）
├── batch-search.yaml          # 批量并行搜索：任务识别与资料收集提速
├── context-collect.yaml       # 上下文与依赖收集（分析员 / 通用）
├── task-decomposition.yaml    # 小目标分解与计划编排（规划员）
├── code-implement.yaml        # 代码实现通用流程（执行员）
├── test-generation.yaml       # 测试用例生成与执行（测试员）
├── quality-review.yaml        # 质量评审与打分（质量员 / Zero）
├── git-ops.yaml               # Git 操作流程（Git 操作员）
├── deploy-ops.yaml            # 构建与部署流程（部署操作员）
├── knowledge-capture.yaml     # 知识沉淀流程（知识库更新员）
└── index.json                 # Skill 注册表：id / version / owners / entry / updated
```

## Schema 概要（完整契约见 `spec/skill-script.md`）

| 字段 | 说明 |
|---|---|
| `id` / `version` | 唯一标识 + 语义化版本 |
| `description` | 一句话能力描述 |
| `owners` | 可使用该技能的 Agent id 列表 |
| `trigger` | 触发时机描述 |
| `params` | 参数名 → type / required / default / description |
| `steps[]` | name → script（可空，空表示由 Agent 智能完成）→ args / note |
| `successCriteria` | 成功判据（可核查） |
| `failurePolicy` | 失败处置：`abort` / `retry(n)` / `fallback(说明)` |

## 约定

- 一个 Skill 只解决一类问题；步骤不超过 7 步，超过应拆分为多个 Skill。
- Skill 只允许调用 `skills/index.json` 注册过的脚本（白名单制），不允许内联任意命令。
- **自定义 Skill**：置于 `skills/custom/{id}.yaml`（重部署不被覆盖；`validate_skill.py`
  会同时扫描根目录与 custom/；owner 可为动态发现的自定义 Agent id）。
- **插件 Skill**：`plugins/{name}/skills/*.yaml` 同样被 `validate_skill.py` 自动扫描校验，
  零配置接入（见 plugins/README.md）。
- 新增 / 修改 Skill 必须先通过 `scripts/lib/validate_skill.py` 校验，再更新 `index.json`：

```sh
python scripts/lib/validate_skill.py --skill-dir skill
```

## 变更记录

- 1.2.0（2026-11-21）：目录重命名 agent→agents、skill→skills；新增插件 Skill 发现
  （plugins/*/skills/）；安装器改为仓库根 install.py（生成 .zero 运行时）。
- 1.0.0（2026-11-21）：初始版本，10 个 Skill + 注册表交付。
