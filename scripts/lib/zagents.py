# -*- coding: utf-8 -*-
"""
Agent 动态注册发现：扫描 agents/、agents/custom/ 与 plugins/*/agents/ 下的
.md 定义文件，解析 frontmatter id。

设计动机：系统不维护硬编码 Agent 清单——新增自定义 Agent 只需放置定义文件，
validate_run / validate_skill 等校验脚本经本模块动态发现，无需改任何代码。
插件（plugins/{name}/agents/）同样零配置接入。

发现规则：
1. 扫描 agents 根目录、agents/custom/、各插件 plugins/{name}/agents/（各扁平一层）；
2. 读取文件头 frontmatter 的 `id:` 行作为 Agent id；
3. 无 frontmatter id 时以文件名（去扩展名）为准；README 等说明文件自动排除；
4. 目录缺失或无有效结果时，回退到内置清单 BUILTIN_AGENTS。
"""
import os
import re

# 仓库根（scripts/lib 的上两级）
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))

# 内置 Agent 兜底清单（agents 目录缺失/为空时使用；正常情况以目录动态发现为准）
BUILTIN_AGENTS = ['zero', 'analyst', 'planner', 'executor', 'tester', 'quality',
                  'general', 'git-operator', 'deploy-operator', 'knowledge-updater']

# frontmatter `id: xxx` 匹配（只看文件头，避免误匹配正文）
_ID_RE = re.compile(r'^id:\s*([A-Za-z0-9_\-]+)\s*$', re.MULTILINE)


def _scan_flat(directory):
    """非递归扫描目录下 .md 文件，提取 Agent id 列表（README 说明文件自动排除）。"""
    ids = []
    if not os.path.isdir(directory):
        return ids
    for name in sorted(os.listdir(directory)):
        if not name.lower().endswith('.md') or name.lower() == 'readme.md':
            continue
        path = os.path.join(directory, name)
        if not os.path.isfile(path):
            continue
        try:
            with open(path, 'r', encoding='utf-8-sig', errors='replace') as f:
                head = f.read(4096)
        except OSError:
            continue  # 单文件读取失败不影响整体
        m = _ID_RE.search(head)
        agent_id = m.group(1) if m else os.path.splitext(name)[0]
        if agent_id:
            ids.append(agent_id)
    return ids


def _plugin_agent_dirs(base_root):
    """收集各插件的 agents 目录：plugins/{name}/agents（存在者，按名称排序）。"""
    out = []
    plugins_dir = os.path.join(base_root, 'plugins')
    if os.path.isdir(plugins_dir):
        for name in sorted(os.listdir(plugins_dir)):
            sub = os.path.join(plugins_dir, name, 'agents')
            if os.path.isdir(sub):
                out.append(sub)
    return out


def discover_agents(agent_dir=None):
    """发现已注册的 Agent id 列表。

    :param agent_dir: Agent 根目录（默认：仓库 agents/；其 custom/ 子目录与
                      plugins/*/agents/ 自动纳入发现范围）
    :return: (排序去重后的 id 列表, 来源说明)
    """
    d = agent_dir or os.path.join(REPO_ROOT, 'agents')
    base = REPO_ROOT if not agent_dir else os.path.dirname(os.path.abspath(agent_dir))
    ids = []
    if os.path.isdir(d):
        ids += _scan_flat(d)
        ids += _scan_flat(os.path.join(d, 'custom'))
        for pdir in _plugin_agent_dirs(base):
            ids += _scan_flat(pdir)
    if ids:
        return sorted(set(ids)), 'dir:{}'.format(d)
    return sorted(BUILTIN_AGENTS), 'builtin-fallback'
