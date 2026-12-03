# -*- coding: utf-8 -*-
"""
pre-execute 钩子示例：执行前状态防线。

Zero 在进入 EXECUTING（执行员开工前）按文件名顺序执行 hooks/pre-execute/ 下
全部钩子；本钩子校验 run.json 处于期望状态，防止越阶段执行。
遵守脚本契约：argparse / 末行 JSON / 退出码 / zlog 日志。

用法：
    python hooks/pre-execute/guard.py --run-json .zero/runs/<runId>/run.json
"""
import sys
import os
import argparse

# 导入公共库（hooks/pre-execute → 仓库根/scripts/lib）
sys.path.insert(0, os.path.abspath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '..', '..', 'scripts', 'lib')))
import zcommon  # noqa: E402


def main():
    """钩子入口：校验 run 状态，未处于期望状态则拦截（ok=false）。"""
    ap = argparse.ArgumentParser(description='pre-execute 钩子：执行前状态防线')
    ap.add_argument('--run-json', required=True, help='run.json 路径')
    ap.add_argument('--expect-state', default='EXECUTING', help='期望状态（默认 EXECUTING）')
    ap.add_argument('--run-dir', default='', help='Run 工作区（写日志）')
    args = ap.parse_args()

    zcommon.init_log('hook-guard', args.run_dir)
    try:
        if not os.path.isfile(args.run_json):
            zcommon.zlog('run.json 不存在: {}'.format(args.run_json), 'ERROR', args.run_dir)
            zcommon.zresult(False, error='run.json 不存在: {}'.format(args.run_json), exit_code=2)
        run = zcommon.load_json(args.run_json)
        state = run.get('state')
        if state != args.expect_state:
            zcommon.zlog('状态防线拦截: 期望 {}，实际 {}'.format(args.expect_state, state),
                         'ERROR', args.run_dir)
            zcommon.zresult(False,
                            error='状态不匹配: 期望 {}，实际 {}'.format(args.expect_state, state),
                            data={'runId': run.get('runId'), 'state': state},
                            exit_code=1)
        zcommon.zlog('钩子通过: runId={}, state={}'.format(run.get('runId'), state), 'INFO', args.run_dir)
        zcommon.zresult(True, data={'runId': run.get('runId'), 'state': state}, exit_code=0)
    except Exception as e:  # noqa: BLE001
        zcommon.zlog('钩子异常: {}'.format(e), 'ERROR', args.run_dir)
        zcommon.zresult(False, error=str(e), exit_code=1)


if __name__ == '__main__':
    main()
