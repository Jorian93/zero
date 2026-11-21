# -*- coding: utf-8 -*-
"""
Git 分支管理：create / switch / delete / list（危险操作 delete 必须带 --confirm）。

用法：
    python scripts/git/branch.py --repo . --action create --name feature/demo
"""
import sys
import os
import argparse
import shutil
import subprocess

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')))
import zcommon  # noqa: E402


def run_git(repo, git_args):
    """统一 git 执行器：返回 (输出行列表, 退出码)。"""
    p = subprocess.run(['git', '-C', repo] + git_args,
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = (p.stdout + p.stderr).strip().splitlines()
    return [x for x in out if x.strip()], p.returncode


def main():
    """命令行入口：参数校验 → 分发执行 → 输出结果。"""
    ap = argparse.ArgumentParser(description='Zero Git 分支管理')
    ap.add_argument('--repo', default='', help='仓库路径（默认当前目录）')
    ap.add_argument('--action', default='list', choices=['create', 'switch', 'delete', 'list'])
    ap.add_argument('--name', default='', help='分支名（create/switch/delete 必填）')
    ap.add_argument('--confirm', action='store_true', help='危险操作确认开关（delete 必须携带）')
    ap.add_argument('--run-dir', default='', help='Run 工作区（写日志）')
    args = ap.parse_args()

    zcommon.init_log('git-branch', args.run_dir)
    try:
        # 环境与参数校验
        if not shutil.which('git'):
            zcommon.zresult(False, error='环境中未找到 git', exit_code=3)
        repo = args.repo or os.getcwd()
        if args.action in ('create', 'switch', 'delete') and not args.name:
            zcommon.zresult(False, error='action={} 需要分支名 --name'.format(args.action), exit_code=2)
        # 危险操作保护：delete 必须显式 --confirm
        if args.action == 'delete' and not args.confirm:
            zcommon.zlog('拒绝删除分支 {}：未携带 --confirm'.format(args.name), 'ERROR', args.run_dir)
            zcommon.zresult(False, error='删除分支必须携带 --confirm（危险操作需用户确认）', exit_code=2)

        zcommon.zlog('执行分支操作: {}, name={}, repo={}'.format(args.action, args.name, repo),
                     'INFO', args.run_dir)
        # 分发执行
        if args.action == 'create':
            out, code = run_git(repo, ['checkout', '-b', args.name])
        elif args.action == 'switch':
            out, code = run_git(repo, ['checkout', args.name])
        elif args.action == 'delete':
            out, code = run_git(repo, ['branch', '-d', args.name])
        else:
            out, code = run_git(repo, ['branch', '--format=%(refname:short)'])

        if code != 0:
            zcommon.zlog('git 分支操作失败(exit={}): {}'.format(code, ' | '.join(out)), 'ERROR', args.run_dir)
            zcommon.zresult(False, error='\n'.join(out), data={'exitCode': code}, exit_code=1)
        zcommon.zlog('分支操作成功: {} {}'.format(args.action, args.name), 'INFO', args.run_dir)
        zcommon.zresult(True, data={'action': args.action, 'name': args.name, 'branches': out}, exit_code=0)
    except Exception as e:  # noqa: BLE001
        zcommon.zlog('分支操作异常: {}'.format(e), 'ERROR', args.run_dir)
        zcommon.zresult(False, error=str(e), exit_code=1)


if __name__ == '__main__':
    main()
