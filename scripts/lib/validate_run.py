# -*- coding: utf-8 -*-
"""
run.json 状态文件校验：字段完整性 / 枚举合法性 / 期望状态。

供各 Agent 的 Skill 在阶段开始前校验 Run 状态，防止越阶段执行。
状态枚举见 spec/protocol.md §2-3。

用法：
    python scripts/lib/validate_run.py --run-json .zero/runs/demo/run.json --expect-state EXECUTING
"""
import sys
import os
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zcommon  # noqa: E402
import zagents  # noqa: E402  Agent 动态注册发现（自定义 Agent 支持的关键）

# 枚举定义（与 spec/protocol.md 保持一致）
VALID_STATES = ['RECEIVED', 'CLASSIFIED', 'PLANNING', 'EXECUTING', 'TESTING', 'QUALITY_GATE',
                'FIX_LOOP', 'REWORK', 'CLOSING', 'KNOWLEDGE', 'ARCHIVED', 'ABORTED']
VALID_CLASSIFICATIONS = ['FEATURE', 'BUGFIX', 'REFACTOR', 'TEST', 'DOCS',
                         'OPS_GIT', 'OPS_DEPLOY', 'RESEARCH', 'GENERAL']
VALID_COMPLEXITY = ['S', 'M', 'L', 'XL']
REQUIRED_FIELDS = ['runId', 'task', 'classification', 'complexity', 'queue',
                   'cursor', 'state', 'reworkCount', 'scores', 'artifacts']
# Agent 注册表：以 agents/ 目录动态发现为准（含 agents/custom/ 自定义）；
# BUILTIN_AGENTS 仅作为目录缺失时的兜底，避免硬编码阻断自定义 Agent。
KNOWN_AGENTS = zagents.BUILTIN_AGENTS


def main():
    """命令行入口：读取 run.json → 逐项校验 → 输出结果。"""
    ap = argparse.ArgumentParser(description='Zero run.json 状态校验')
    ap.add_argument('--run-json', required=True, help='run.json 路径')
    ap.add_argument('--expect-state', default='', help='期望状态（可选；不匹配则报错）')
    ap.add_argument('--agent-dir', default='', help='Agent 定义目录（默认：仓库 agents/，含 custom/ 自动发现）')
    args = ap.parse_args()

    zcommon.init_log('validate-run')
    try:
        if not os.path.isfile(args.run_json):
            zcommon.zresult(False, error='run.json 不存在: {}'.format(args.run_json), exit_code=2)
        zcommon.zlog('校验 run.json: {}'.format(args.run_json), 'INFO')
        run = zcommon.load_json(args.run_json)
        errs = []
        # 动态发现 Agent 注册表（自定义 Agent 无需改代码即可被识别）
        agent_ids, agent_src = zagents.discover_agents(args.agent_dir or None)
        zcommon.zlog('Agent 注册发现: {} 个（来源 {}）'.format(len(agent_ids), agent_src), 'DEBUG')

        # 必填字段
        for f in REQUIRED_FIELDS:
            if f not in run:
                errs.append('缺少必填字段: {}'.format(f))
        # 枚举字段
        if run.get('state') and run['state'] not in VALID_STATES:
            errs.append('state 非法: {}'.format(run['state']))
        if run.get('classification') and run['classification'] not in VALID_CLASSIFICATIONS:
            errs.append('classification 非法: {}'.format(run['classification']))
        if run.get('complexity') and run['complexity'] not in VALID_COMPLEXITY:
            errs.append('complexity 非法: {}'.format(run['complexity']))
        # 队列与游标
        queue = run.get('queue')
        if queue is not None:
            if not isinstance(queue, list) or len(queue) == 0:
                errs.append('queue 不能为空数组')
            else:
                for a in queue:
                    if a not in agent_ids:
                        errs.append('queue 含未知 Agent: {}（以 agents/ 与 agents/custom/ 目录动态发现为准）'.format(a))
        if isinstance(run.get('cursor'), int) and run['cursor'] < 0:
            errs.append('cursor 不能为负数')
        # 期望状态
        if args.expect_state and run.get('state') != args.expect_state:
            errs.append('状态不匹配: 期望 {}，实际 {}'.format(args.expect_state, run.get('state')))

        if errs:
            for e in errs:
                zcommon.zlog(e, 'ERROR')
            zcommon.zresult(False, error='; '.join(errs),
                            data={'runId': run.get('runId')}, exit_code=1)
        zcommon.zlog('run.json 校验通过: runId={}, state={}'.format(run.get('runId'), run.get('state')), 'INFO')
        zcommon.zresult(True, data={'runId': run.get('runId'), 'state': run.get('state'),
                                    'queue': run.get('queue'), 'cursor': run.get('cursor')}, exit_code=0)
    except Exception as e:  # noqa: BLE001
        zcommon.zlog('run.json 校验异常: {}'.format(e), 'ERROR')
        zcommon.zresult(False, error=str(e), exit_code=1)


if __name__ == '__main__':
    main()
