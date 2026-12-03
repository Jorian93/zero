# scripts/ — 现实操作脚本层

Skill 的每一步最终落到这里的一个脚本执行。脚本语言为 **Python 3.8+**（零第三方依赖，
仅标准库），Windows / Linux 通用；文件命名 snake_case，命令行参数 kebab-case。

## 目录清单（v1.1.0 Python 版）

```text
scripts/
├── lib/                        # 公共库（被其他脚本导入使用）
│   ├── zcommon.py              # 统一日志 zlog（四级 DEBUG/INFO/WARN/ERROR）+ 结果输出 zresult
│   ├── zyaml.py                # 最小 YAML 子集解析器（零依赖，供 Skill 校验）
│   ├── zagents.py              # Agent 动态注册发现（扫描 agents/ 与 agents/custom/ 的 frontmatter id）
│   ├── score.py                # 100 分制评分汇总计算（六维度加权 + 门禁判定，单一事实源）
│   ├── validate_skill.py       # Skill YAML 契约校验（必填字段 / owner / 脚本存在性）
│   └── validate_run.py         # run.json 状态校验（字段 / 枚举 / 期望状态）
├── search/                     # 批量搜索
│   ├── batch_search.py         # 多查询并行检索 code/docs/knowledge（ThreadPoolExecutor）
│   └── summarize.py            # 检索结果 → 证据化 Markdown 摘要
├── quality/
│   └── quality_report.py       # 生成 05-quality-report.json（导入 score.calculate 计算）
├── git/                        # Git 辅助（危险操作带 --confirm）
│   ├── branch.py               # create / switch / delete / list
│   ├── commit.py               # 暂存并提交（绝不 push）
│   └── release.py              # tag / list（绝不 push）
├── deploy/                     # 构建与部署辅助
│   ├── build.py                # 执行构建命令（超时控制 + 输出采集）
│   └── healthcheck.py          # URL / 进程 / 端口只读探测（不修改任何配置）
└── knowledge/                  # 知识库读写
    ├── add_entry.py            # 条目入库（自动 frontmatter + sourceRun + 索引联动）
    └── update_index.py         # 索引维护（单条更新 / 全量重建）
```

## 脚本契约（必须遵守）

1. **参数化**：`argparse` + kebab-case 命名参数（如 `--dimensions-json`）；`--help` 可见完整说明。
2. **输出**：stdout **仅输出一行 JSON 结果**（`{"ok":bool,"data":..,"error":..,"logs":[]}`），
   便于机器解析；日志一律走 stderr。
3. **退出码**：`0` 成功；`1` 一般错误；`2` 参数错误；`3` 环境缺失（git/依赖不存在等）。
4. **日志**：导入 `lib/zcommon.py`，经 `zlog()` 写 stderr + `{RunDir}/logs/{脚本名}-{yyyyMMdd}.log`；
   级别 `DEBUG/INFO/WARN/ERROR`，失败必须落 ERROR 级日志并附上下文。
5. **安全**：禁止交互式输入；破坏性操作必须 `--confirm`；禁止修改项目端口 / 默认配置；
   对外部路径参数做存在性校验。
6. **编码**：文件读写一律 UTF-8（`encoding='utf-8'`，读取兼容 BOM）；控制台输出强制 UTF-8。

## 示例

```sh
# 批量搜索（并行）
python scripts/search/batch_search.py --queries "登录,JWT,token" `
  --scope code,docs,knowledge --workspace-root . --run-dir ".zero/runs/demo"

# 评分汇总
python scripts/lib/score.py --dimensions-json dims.json --profile dev

# Skill 契约校验（全部）
python scripts/lib/validate_skill.py
```

## 变更记录

- 1.2.0（2026-11-21）：目录重命名（agent→agents、skill→skills）；工程迁移脚本
  migrate.py 移除，由仓库根 `install.py` 安装工具替代（生成目标 .zero 运行时）。
- 1.1.0（2026-11-21）：脚本层整体由 PowerShell 迁移至 Python（根治 PS5 的 BOM / 参数绑定 /
  子进程句柄问题）；契约新增「stdout 纯 JSON、日志走 stderr」。
- 1.0.0（2026-11-21）：初始版本（PowerShell 实现）。
