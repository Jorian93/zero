# -*- coding: utf-8 -*-
"""
Git 发布辅助：tag（创建附注标签）/ list（列标签）；绝不执行 push。

用法：
    python scripts/git/release.py --repo . --action tag --name v1.0.0 --note "首个版本"
"""
import sys
import os
import argparse
import shutil

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')))
import zcommon  # noqa: E402
from commit import run_git  # noqa: E402  复用统一 git 执行器


def main():
    """命令行入口：tag / list 分发执行。"""
    ap = argparse.ArgumentParser(description='Zero Git 发布辅助（tag/list，绝不 push）')
    ap.add_argument('--repo', default='', help='仓库路径（默认当前目录）')
    ap.add_argument('--action', default='list', choices=['tag', 'list'])
    ap.add_argument('--name', default='', help='标签名（tag 必填）')
    ap.add_argument('--note', default='', help='附注说明（默认取标签名）')
    ap.add_argument('--run-dir', default='', help='Run 工作区（写日志）')
    args = ap.parse_args()

    zcommon.init_log('git-release', args.run_dir)
    try:
        # 环境与参数校验
        if not shutil.which('git'):
            zcommon.zresult(False, error='环境中未找到 git', exit_code=3)
        repo = args.repo or os.getcwd()
        if args.action == 'tag' and not args.name:
            zcommon.zresult(False, error='action=tag 需要标签名 --name', exit_code=2)

        zcommon.zlog('执行发布辅助操作: {} {}'.format(args.action, args.name), 'INFO', args.run_dir)
        # 分发执行（附注标签；禁止 push：发布推送须经用户确认）
        if args.action == 'tag':
            out, code = run_git(repo, ['tag', '-a', args.name, '-m', args.note or args.name])
        else:
            out, code = run_git(repo, ['tag'])

        if code != 0:
            zcommon.zlog('git 操作失败(exit={}): {}'.format(code, ' | '.join(out)), 'ERROR', args.run_dir)
            zcommon.zresult(False, error='\n'.join(out), exit_code=1)
        zcommon.zlog('操作成功: {} {}'.format(args.action, args.name), 'INFO', args.run_dir)
        zcommon.zresult(True, data={'action': args.action, 'name': args.name, 'tags': out}, exit_code=0)
    except Exception as e:  # noqa: BLE001
        zcommon.zlog('发布辅助操作异常: {}'.format(e), 'ERROR', args.run_dir)
        zcommon.zresult(False, error=str(e), exit_code=1)


if __name__ == '__main__':
    main()
