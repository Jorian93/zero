# 生命周期钩子（Hooks）

在 Zero 状态机的关键事件点自动执行的守卫/扩展脚本，用于插入项目专属的
校验、通知与统计逻辑，而不必改动 Zero 框架本身。

## 事件清单（v1）

| 事件目录 | 触发时机 | 典型用途 |
|---|---|---|
| `pre-execute/` | 进入 EXECUTING（执行员开工前） | 状态防线、环境检查 |
| `post-test/` | 测试报告产出后 | 通知、覆盖率统计 |
| `quality-gate/` | 进入评分前 | 证据完整性预检 |
| `knowledge-saved/` | 知识入库后 | 索引同步、外部推送 |
| `task-done/` | Run 归档时 | 收尾通知、指标上报 |

## 约定

1. 钩子脚本为 Python（`hooks/{事件}/{名称}.py`），**遵守脚本契约**：
   argparse 命名参数、stdout 末行 JSON（`{ok, data, error, logs}`）、退出码 0/1/2/3、
   zlog 四级日志（导入 `scripts/lib/zcommon.py`）。
2. Zero 在对应事件点**串行执行**该事件目录下全部钩子（按文件名排序）；
   任一钩子 `ok=false` 时 Zero 按失败策略处理（默认：记录 ERROR 并阻断该阶段推进，
   由 Zero 决策重试或中止）。
3. 自定义钩子建议放 `hooks/custom/{事件}/`（安装器重装时保留）。
4. 钩子必须幂等、只读优先，禁止交互式输入。

## 内置示例

- `pre-execute/guard.py`：执行前状态防线——校验 run.json 处于 EXECUTING：

```sh
python hooks/pre-execute/guard.py --run-json .zero/runs/<runId>/run.json
```

## 变更记录

- 1.2.0（2026-11-21）：hooks 机制随目录结构重构引入（agent→agents、skill→skills）。
