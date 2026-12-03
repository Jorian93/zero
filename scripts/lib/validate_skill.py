# -*- coding: utf-8 -*-
"""
Skill YAML 契约校验：必填字段 / id 一致性 / owner 合法性 / 引用脚本存在性。

步骤中 script 允许为 None（表示该步由 Agent 智能完成），非空则必须真实存在。

用法：
    python scripts/lib/validate_skill.py                     # 校验 skills/ 全部
    python scripts/lib/validate_skill.py --skill-file skills/batch-search.yaml
"""
import sys
import os
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zcommon  # noqa: E402
import zyaml  # noqa: E402
import zagents  # noqa: E402  Agent 动态注册发现（自定义 Agent 支持的关键）

# 已注册 Agent id：以 agents/ 目录动态发现为准（含 agents/custom/ 自定义）；
# BUILTIN_AGENTS 仅作兜底，避免硬编码阻断自定义 Agent 的 owner 声明。
KNOWN_AGENTS = zagents.BUILTIN_AGENTS
# Skill 必填字段
REQUIRED_FIELDS = ['id', 'version', 'description', 'owners', 'trigger', 'params', 'steps',
                   'successCriteria', 'failurePolicy']
# 仓库根（scripts/lib 的上两级）
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))


def validate_file(path, known_agents):
    """校验单个 Skill 文件，返回 (是否通过, 错误列表)。

    :param known_agents: 动态发现的 Agent id 列表（owners 校验依据）
    """
    name = os.path.splitext(os.path.basename(path))[0]
    errs = []
    skill = None
    try:
        skill = zyaml.load_file(path)
    except Exception as e:  # noqa: BLE001
        errs.append('解析异常: {}'.format(e))
    if isinstance(skill, dict):
        for fld in REQUIRED_FIELDS:
            if skill.get(fld) is None:
                errs.append('缺少必填字段: {}'.format(fld))
        if skill.get('id') and skill['id'] != name:
            errs.append('id({}) 与文件名({}) 不一致'.format(skill['id'], name))
        owners = skill.get('owners')
        if isinstance(owners, list):
            for o in owners:
                if o not in known_agents:
                    errs.append('未知 owner: {}（以 agents/ 与 agents/custom/ 目录动态发现为准）'.format(o))
        steps = skill.get('steps')
        if isinstance(steps, list):
            for i, st in enumerate(steps, 1):
                if not isinstance(st, dict) or not st.get('name'):
                    errs.append('步骤 #{} 缺少 name'.format(i))
                    continue
                sp = st.get('script')
                if sp:
                    full = os.path.join(REPO_ROOT, str(sp))
                    if not os.path.isfile(full):
                        errs.append('步骤 #{} 引用脚本不存在: {}'.format(i, sp))
    elif not errs:
        errs.append('文件为空或无法解析')
    return (len(errs) == 0), errs


def main():
    """命令行入口：收集文件 → 逐个校验 → 汇总输出。"""
    ap = argparse.ArgumentParser(description='Zero Skill YAML 契约校验')
    ap.add_argument('--skill-file', default='', help='校验单个文件（为空则校验整个目录）')
    ap.add_argument('--skill-dir', default=os.path.join(REPO_ROOT, 'skills'), help='skill 目录（默认：仓库 skills/）')
    ap.add_argument('--agent-dir', default='', help='Agent 定义目录（默认：仓库 agents/，含 custom/ 自动发现）')
    ap.add_argument('--run-dir', default='', help='Run 工作区（写日志）')
    args = ap.parse_args()

    zcommon.init_log('validate-skill', args.run_dir)
    # 动态发现 Agent 注册表（owners 校验依据；自定义 Agent 无需改代码即可被识别）
    agent_ids, agent_src = zagents.discover_agents(args.agent_dir or None)
    zcommon.zlog('Agent 注册发现: {} 个（来源 {}）'.format(len(agent_ids), agent_src), 'DEBUG', args.run_dir)
    try:
        if args.skill_file:
            if not os.path.isfile(args.skill_file):
                zcommon.zresult(False, error='文件不存在: {}'.format(args.skill_file), exit_code=2)
            files = [os.path.abspath(args.skill_file)]
        else:
            if not os.path.isdir(args.skill_dir):
                zcommon.zresult(False, error='目录不存在: {}'.format(args.skill_dir), exit_code=2)
            # 收集待校验文件：skills 根目录 + skills/custom/（自定义 Skill 约定目录）
            # + 各插件 plugins/{name}/skills/（插件技能零配置接入）
            files = sorted(os.path.join(args.skill_dir, f)
                           for f in os.listdir(args.skill_dir) if f.endswith('.yaml'))
            custom_dir = os.path.join(args.skill_dir, 'custom')
            if os.path.isdir(custom_dir):
                files += sorted(os.path.join(custom_dir, f)
                                for f in os.listdir(custom_dir) if f.endswith('.yaml'))
            plugins_dir = os.path.join(REPO_ROOT, 'plugins')
            if os.path.isdir(plugins_dir):
                for pname in sorted(os.listdir(plugins_dir)):
                    psub = os.path.join(plugins_dir, pname, 'skills')
                    if os.path.isdir(psub):
                        files += sorted(os.path.join(psub, f)
                                        for f in os.listdir(psub) if f.endswith('.yaml'))
        if not files:
            zcommon.zlog('未找到任何 .yaml 文件: {}'.format(args.skill_dir), 'WARN', args.run_dir)
            zcommon.zresult(False, error='未找到任何 .yaml 文件', exit_code=1)

        zcommon.zlog('开始校验 {} 个 Skill 文件'.format(len(files)), 'INFO', args.run_dir)
        results = []
        failed = 0
        for f in files:
            name = os.path.splitext(os.path.basename(f))[0]
            ok, errs = validate_file(f, agent_ids)
            if ok:
                zcommon.zlog('[{}] 校验通过'.format(name), 'INFO', args.run_dir)
            else:
                failed += 1
                for e in errs:
                    zcommon.zlog('[{}] {}'.format(name, e), 'ERROR', args.run_dir)
            results.append({'file': name, 'ok': ok, 'errors': errs})

        all_ok = failed == 0
        zcommon.zlog('Skill 校验完成: 共 {} 个，失败 {} 个'.format(len(files), failed),
                     'INFO' if all_ok else 'ERROR', args.run_dir)
        zcommon.zresult(all_ok,
                        data={'total': len(files), 'failed': failed, 'files': results},
                        error='' if all_ok else '{} 个 Skill 校验失败'.format(failed),
                        exit_code=0 if all_ok else 1)
    except Exception as e:  # noqa: BLE001
        zcommon.zlog('Skill 校验异常: {}'.format(e), 'ERROR', args.run_dir)
        zcommon.zresult(False, error=str(e), exit_code=1)


if __name__ == '__main__':
    main()
