# -*- coding: utf-8 -*-
"""
生成 05-quality-report.json 质量报告。

评分计算直接导入 lib/score.py 的 calculate()（单一事实源，不经过子进程）。
runId 解析优先级：run.json > --source-run > RunDir 目录名。
报告结构见 spec/quality-scoring.md §6。

用法：
    python scripts/quality/quality_report.py --run-dir ".zero/runs/demo" \
        --dimensions-json dims.json --profile dev --summary "总评"
"""
import sys
import os
import argparse

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')))
import zcommon  # noqa: E402
from score import calculate, PROFILES  # noqa: E402


def main():
    """命令行入口：读维度 → 计算 → 组装报告 → 写出。"""
    ap = argparse.ArgumentParser(description='Zero 质量报告生成')
    ap.add_argument('--run-dir', required=True, help='Run 工作区（报告写入处）')
    ap.add_argument('--dimensions-json', required=True, help='维度得分 JSON 路径')
    ap.add_argument('--profile', default='dev', choices=list(PROFILES), help='权重 profile')
    ap.add_argument('--summary', default='', help='一句话总评')
    ap.add_argument('--fix-list-json', default='', help='修复清单 JSON（可选）')
    ap.add_argument('--veto', action='store_true', help='一票否决')
    ap.add_argument('--source-run', default='', help='runId 覆盖（无 run.json 时使用）')
    args = ap.parse_args()

    zcommon.init_log('quality-report', args.run_dir)
    try:
        # 输入校验
        if not os.path.isdir(args.run_dir):
            zcommon.zlog('RunDir 不存在: {}'.format(args.run_dir), 'ERROR', args.run_dir)
            zcommon.zresult(False, error='RunDir 不存在: {}'.format(args.run_dir), exit_code=2)
        if not os.path.isfile(args.dimensions_json):
            zcommon.zlog('维度文件不存在: {}'.format(args.dimensions_json), 'ERROR', args.run_dir)
            zcommon.zresult(False, error='维度文件不存在: {}'.format(args.dimensions_json), exit_code=2)

        # runId 解析：run.json > --source-run > RunDir 目录名
        run_id = args.source_run
        run_json = os.path.join(args.run_dir, 'run.json')
        if os.path.isfile(run_json):
            run = zcommon.load_json(run_json)
            run_id = run.get('runId') or run_id
        if not run_id:
            run_id = os.path.basename(os.path.normpath(args.run_dir))

        # 评分计算（直接调用 score.calculate，保证口径一致）
        zcommon.zlog('评分计算: profile={}, veto={}'.format(args.profile, args.veto), 'INFO', args.run_dir)
        dims = zcommon.load_json(args.dimensions_json)
        r = calculate(dims, args.profile, args.veto)
        for w in r['warnings']:
            zcommon.zlog(w, 'WARN', args.run_dir)

        # 修复清单（可选）
        fix_list = []
        if args.fix_list_json and os.path.isfile(args.fix_list_json):
            fix_list = zcommon.load_json(args.fix_list_json)

        # 组装并写出报告
        import datetime
        report = {
            'runId': run_id,
            'profile': args.profile,
            'total': r['total'],
            'result': r['result'],
            'dimensions': r['dimensions'],
            'vetoTriggered': r['vetoTriggered'],
            'fixList': fix_list,
            'summary': args.summary,
            'generatedAt': datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
        }
        report_path = os.path.join(args.run_dir, '05-quality-report.json')
        zcommon.write_json(report_path, report)
        zcommon.zlog('质量报告已生成: {} (total={}, result={})'
                     .format(report_path, r['total'], r['result']), 'INFO', args.run_dir)
        zcommon.zresult(True, data={'report': report_path, 'total': r['total'],
                                    'result': r['result'], 'runId': run_id}, exit_code=0)
    except Exception as e:  # noqa: BLE001
        zcommon.zlog('质量报告生成失败: {}'.format(e), 'ERROR', args.run_dir)
        zcommon.zresult(False, error=str(e), exit_code=1)


if __name__ == '__main__':
    main()
