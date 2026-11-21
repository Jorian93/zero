# -*- coding: utf-8 -*-
"""
Agent 动态注册发现：扫描 agent/ 与 agent/custom/ 下的 .md 定义文件，解析 frontmatter id。

设计动机：系统不维护硬编码 Agent 清单——新增自定义 Agent 只需放置定义文件，
validate_run / validate_skill 等校验脚本经本模块动态发现，无需改任何代码。

发现规则：
1. 扫描 {agent_dir}/*.md 与 {agent_dir}/custom/**/*.md（递归）；
2. 读取文件头 frontmatter 的 `id:` 行作为 Agent id；
3. 无 frontmatter id 时以文件名（去扩展名）为准；README 等说明文件自动排除；
4. agent 目录缺失或无有效结果时，回退到内置清单 BUILTIN_AGENTS。
"""
import os
import re

# 仓库根（scripts/lib 的上两级）
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))

# 内置 Agent 兜底清单（agent 目录缺失/为空时使用；正常情况以目录动态发现为准）
BUILTIN_AGENTS = ['zero', 'analyst', 'planner', 'executor', 'tester', 'quality',
                  'general', 'git-operator', 'deploy-operator', 'knowledge-updater']

# frontmatter `id: xxx` 匹配（只看文件头，避免误匹配正文）
_ID_RE = re.compile(r'^id:\s*([A-Za-z0-9_\-]+)\s*$', re.MULTILINE)


def _scan_ids(directory):
    """递归扫描目录下全部 .md 文件，提取 Agent id 列表。"""
    ids = []
    for dirpath, dirnames, files in os.walk(directory):
        # 剪枝：跳过噪声目录
        dirnames[:] = [d for d in dirnames if d not in ('.git', '__pycache__', '.zero')]
        for name in sorted(files):
            if not name.lower().endswith('.md'):
                continue
            path = os.path.join(dirpath, name)
            try:
                with open(path, 'r', encoding='utf-8-sig', errors='replace') as f:
                    head = f.read(4096)
            except OSError:
                continue  # 单文件读取失败不影响整体
            m = _ID_RE.search(head)
            agent_id = m.group(1) if m else os.path.splitext(name)[0]
            # 排除说明文件（README 等无 id 定义的 md）
            if agent_id.lower() not in ('readme',):
                ids.append(agent_id)
    return ids


def discover_agents(agent_dir=None):
    """发现已注册的 Agent id 列表。

    :param agent_dir: Agent 定义目录（默认：仓库 agent/，自动包含 custom/ 子目录）
    :return: (排序去重后的 id 列表, 来源说明)
    """
    d = agent_dir or os.path.join(REPO_ROOT, 'agent')
    if os.path.isdir(d):
        ids = _scan_ids(d)
        if ids:
            return sorted(set(ids)), 'dir:{}'.format(d)
    return sorted(BUILTIN_AGENTS), 'builtin-fallback'
