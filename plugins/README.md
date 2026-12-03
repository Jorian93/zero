# plugins/ — 插件包

插件 = 可整体引入的扩展包：一个目录聚合该扩展专属的 Agent、Skill（及可选的
hooks / scripts），由系统的动态发现机制**零配置接入**，无需注册或改代码。

## 目录结构

```text
plugins/
├── README.md            # 本说明
└── {plugin-name}/       # 一个插件一个目录（kebab-case 命名）
    ├── README.md        # 插件说明（用途、参数、示例）
    ├── agents/          # 该插件的 Agent 定义（*.md，frontmatter 同主规范）
    └── skills/          # 该插件的 Skill 定义（*.yaml，schema 同主规范）
```

## 发现规则（自动，无需注册）

- **Agent**：`zagents.discover_agents()` 扫描 `plugins/{name}/agents/`，
  validate_run 的 queue、validate_skill 的 owners 直接可用插件 Agent id。
- **Skill**：`validate_skill.py` 扫描 `plugins/{name}/skills/`，契约校验同样生效。
- 插件 Skill 引用的脚本仍须走 `skills/index.json` 白名单（相对仓库根的路径）。

## 内置示例插件

`plugins/hello/`：最小可运行示例（1 个 Agent + 1 个 Skill），
用于演示插件结构与发现链路：

```sh
# 验证插件被发现（应看到 11 个 Skill、agents 含 hello-greeter）
python scripts/lib/validate_skill.py
```

## 安装第三方插件

把插件目录放入 `plugins/` 即完成安装；卸载即删除该目录。
安装器（`install.py --force` 重装）**完整保留 plugins/ 目录**。

## 变更记录

- 1.2.0（2026-11-21）：plugins 机制随目录结构重构引入。
