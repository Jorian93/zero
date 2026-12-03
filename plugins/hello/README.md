# hello — 最小示例插件

演示插件结构与发现链路：1 个 Agent（hello-greeter）+ 1 个 Skill（hello-greet）。
放入 `plugins/` 即被自动发现，无需任何注册。

## 验证

```sh
python scripts/lib/validate_skill.py
# 预期：total 含本插件的 hello-greet；agents 发现 hello-greeter
```
