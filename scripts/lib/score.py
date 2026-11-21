# -*- coding: utf-8 -*-
"""
100 分制质量评分汇总计算（六维度加权 + 门禁判定）。

权重 profile 的单一事实源（与 spec/quality-scoring.md 保持一致）：
- dev      : 开发类（FEATURE/BUGFIX/REFACTOR/TEST/DOCS）
- ops      : 运维类（OPS_GIT/OPS_DEPLOY）
- research : 调研类（RESEARCH/GENERAL）

门禁：>=85 PASS；70-84 CONDITIONAL（修复一次后复审）；<70 FAIL（触发 REWORK）。
一票否决（--veto 或维度 JSON 顶层 "veto": true）直接 FAIL。

用法：
    python scripts/lib/score.py --dimensions-json dims.json --profile dev
"""
import sys
import os
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zcommon  # noqa: E402

# 权重 profile 表（枚举：dev=开发类 / ops=运维类 / research=调研类）
PROFILES = {
    'dev':      {'completeness': 25, 'correctness': 25, 'quality': 15, 'testing': 15, 'convention': 10, 'docs': 10},
    'ops':      {'completeness': 30, 'correctness': 30, 'quality': 10, 'testing': 10, 'convention': 15, 'docs': 5},
    'research': {'completeness': 30, 'correctness': 25, 'quality': 10, 'testing': 10, 'convention': 10, 'docs': 15},
}
DIM_NAMES = ['completeness', 'correctness', 'quality', 'testing', 'convention', 'docs']
THRESHOLDS = {'pass': 85, 'conditional': 70}


def calculate(dims, profile, veto=False):
    """评分计算核心（供本脚本与 quality_report 导入共用）。

    :param dims: 维度字典 {name: {score, max, evidence[]}}，可含顶层 veto 布尔
    :param profile: dev / ops / research
    :param veto: 显式一票否决
    :return: dict(total, result, dimensions, vetoTriggered, warnings)
    """
    weights = PROFILES[profile]
    result = {}
    total = 0.0
    warnings = []
    for name in DIM_NAMES:
        weight = weights[name]
        d = dims.get(name)
        if not isinstance(d, dict):
            # 缺失维度按 0 分计并告警
            warnings.append('缺少维度 {}，按 0 分计'.format(name))
            score = 0.0
            evidence = []
        else:
            score = float(d.get('score', 0))
            evidence = list(d.get('evidence') or [])
            if 'max' in d and int(d.get('max', weight)) != weight:
                warnings.append('维度 {} 的 max({}) 与 profile 权重({}) 不一致，以 profile 为准'
                                .format(name, d.get('max'), weight))
            # 越界钳制：score 必须在 [0, weight] 区间
            if score < 0:
                score = 0.0
            if score > weight:
                warnings.append('维度 {} 得分 {} 超出上限 {}，已钳制'.format(name, score, weight))
                score = float(weight)
        total += score
        result[name] = {'score': score, 'max': weight, 'evidence': evidence}
    total = round(total, 1)

    # 门禁判定（含一票否决）
    veto_triggered = bool(veto) or bool(dims.get('veto'))
    verdict = 'FAIL'
    if not veto_triggered:
        if total >= THRESHOLDS['pass']:
            verdict = 'PASS'
        elif total >= THRESHOLDS['conditional']:
            verdict = 'CONDITIONAL'
    return {'total': total, 'result': verdict, 'dimensions': result,
            'vetoTriggered': veto_triggered, 'warnings': warnings}


def main():
    """命令行入口：读取维度 JSON → 计算 → 末行 JSON 输出。"""
    ap = argparse.ArgumentParser(description='Zero 100 分制评分汇总计算')
    ap.add_argument('--dimensions-json', required=True, help='维度得分 JSON 文件路径')
    ap.add_argument('--profile', default='dev', choices=list(PROFILES), help='权重 profile')
    ap.add_argument('--veto', action='store_true', help='一票否决（直接 FAIL）')
    ap.add_argument('--run-dir', default='', help='Run 工作区（写日志）')
    args = ap.parse_args()

    zcommon.init_log('score', args.run_dir)
    try:
        if not os.path.isfile(args.dimensions_json):
            zcommon.zlog('维度文件不存在: {}'.format(args.dimensions_json), 'ERROR', args.run_dir)
            zcommon.zresult(False, error='维度文件不存在: {}'.format(args.dimensions_json), exit_code=2)
        zcommon.zlog('开始评分汇总: profile={}, dims={}'.format(args.profile, args.dimensions_json),
                     'INFO', args.run_dir)
        dims = zcommon.load_json(args.dimensions_json)
        r = calculate(dims, args.profile, args.veto)
        for w in r['warnings']:
            zcommon.zlog(w, 'WARN', args.run_dir)
        if r['vetoTriggered']:
            zcommon.zlog('一票否决触发，结果直接 FAIL（总分 {}）'.format(r['total']), 'ERROR', args.run_dir)
        else:
            zcommon.zlog('评分完成: total={}, result={}'.format(r['total'], r['result']), 'INFO', args.run_dir)
        zcommon.zresult(True, data=dict(r, profile=args.profile, thresholds=THRESHOLDS), exit_code=0)
    except Exception as e:  # noqa: BLE001
        zcommon.zlog('评分汇总失败: {}'.format(e), 'ERROR', args.run_dir)
        zcommon.zresult(False, error=str(e), exit_code=1)


if __name__ == '__main__':
    main()
