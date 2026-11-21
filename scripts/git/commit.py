# -*- coding: utf-8 -*-
"""
Git 提交：暂存指定文件（或 --all 全部）并提交；本脚本绝不执行 push。

用法：
    python scripts/git/commit.py --repo . --message "[demo] g1: 初始化" --files README.md
    python scripts/git/commit.py --repo . --message "[demo] 全部改动" --all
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
    """命令行入口：暂存 → 提交 → 回执短哈希。"""
    ap = argparse.ArgumentParser(description='Zero Git 提交')
    ap.add_argument('--repo', default='', help='仓库路径（默认当前目录）')
    ap.add_argument('--message', required=True, help='提交信息，建议格式 [runId] goal: 摘要')
    ap.add_argument('--files', default='', help='指定文件，逗号分隔（与 --all 至少其一）')
    ap.add_argument('--all', action='store_true', help='暂存全部改动（git add -A）')
    ap.add_argument('--run-dir', default='', help='Run 工作区（写日志）')
    args = ap.parse_args()

    zcommon.init_log('git-commit', args.run_dir)
    try:
        # 环境与参数校验：files 与 --all 至少其一（禁止无目标提交）
        if not shutil.which('git'):
            zcommon.zresult(False, error='环境中未找到 git', exit_code=3)
        repo = args.repo or os.getcwd()
        file_list = [x.strip() for x in str(args.files).split(',') if x.strip()]
        if not file_list and not args.all:
            zcommon.zresult(False, error='需要 --files 或 --all 之一（禁止无目标提交）', exit_code=2)

        # 暂存（显式文件优先；--all 兜底）
        if file_list:
            zcommon.zlog('暂存 {} 个文件'.format(len(file_list)), 'INFO', args.run_dir)
            out, code = run_git(repo, ['add', '--'] + file_list)
        else:
            zcommon.zlog('暂存全部改动（--all）', 'INFO', args.run_dir)
            out, code = run_git(repo, ['add', '-A'])
        if code != 0:
            zcommon.zlog('git add 失败: {}'.format(' | '.join(out)), 'ERROR', args.run_dir)
            zcommon.zresult(False, error='\n'.join(out), exit_code=1)

        # 提交（绝不 push：推送须经用户确认由人工或后续流程完成）
        out, code = run_git(repo, ['commit', '-m', args.message])
        if code != 0:
            zcommon.zlog('git commit 失败: {}'.format(' | '.join(out)), 'ERROR', args.run_dir)
            zcommon.zresult(False, error='\n'.join(out), exit_code=1)

        # 读取短哈希回执
        h, _ = run_git(repo, ['rev-parse', '--short', 'HEAD'])
        zcommon.zlog('提交成功: {}'.format(''.join(h)), 'INFO', args.run_dir)
        zcommon.zresult(True, data={'commit': ''.join(h), 'message': args.message,
                                    'files': file_list}, exit_code=0)
    except Exception as e:  # noqa: BLE001
        zcommon.zlog('提交操作异常: {}'.format(e), 'ERROR', args.run_dir)
        zcommon.zresult(False, error=str(e), exit_code=1)


if __name__ == '__main__':
    main()
