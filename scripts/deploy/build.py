# -*- coding: utf-8 -*-
"""
构建执行器：运行构建命令（shell 包装），带超时控制与输出采集（尾部截取）。

用于部署操作员执行项目构建（如 "npm run build"、"dotnet build"）。
本脚本不修改任何端口/默认配置；仅在工作目录内执行给定命令。
参数命名为 --build-command 以避免与解释器自身的 -c/-command 语义混淆。

用法：
    python scripts/deploy/build.py --build-command "npm run build" --working-dir . --timeout-sec 300
"""
import sys
import os
import argparse
import subprocess

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')))
import zcommon  # noqa: E402


def main():
    """命令行入口：参数校验 → 执行（超时控制）→ 输出尾部与退出码。"""
    ap = argparse.ArgumentParser(description='Zero 构建执行器')
    ap.add_argument('--build-command', required=True, help='构建命令（应为项目既有脚本命令）')
    ap.add_argument('--working-dir', default='', help='工作目录（默认当前目录）')
    ap.add_argument('--timeout-sec', type=int, default=600, help='超时（秒）')
    ap.add_argument('--tail-lines', type=int, default=50, help='返回输出尾部行数')
    ap.add_argument('--run-dir', default='', help='Run 工作区（写日志）')
    args = ap.parse_args()

    zcommon.init_log('build', args.run_dir)
    import time
    sw = time.time()
    try:
        # 参数校验
        working_dir = args.working_dir or os.getcwd()
        if not os.path.isdir(working_dir):
            zcommon.zresult(False, error='工作目录不存在: {}'.format(working_dir), exit_code=2)
        zcommon.zlog('开始构建: {}（目录 {}，超时 {}s）'
                     .format(args.build_command, working_dir, args.timeout_sec), 'INFO', args.run_dir)

        # subprocess.run + capture_output：管道由 communicate() 正确收尾，无句柄泄漏/死锁
        try:
            p = subprocess.run(args.build_command, shell=True, cwd=working_dir,
                               capture_output=True, text=True, encoding='utf-8',
                               errors='replace', timeout=args.timeout_sec)
        except subprocess.TimeoutExpired:
            dur = int((time.time() - sw) * 1000)
            zcommon.zlog('构建超时（>{}s），进程已终止'.format(args.timeout_sec), 'ERROR', args.run_dir)
            zcommon.zresult(False, error='构建超时（>{}s）'.format(args.timeout_sec),
                            data={'durationMs': dur}, exit_code=1)
        dur = int((time.time() - sw) * 1000)

        # 输出尾部截取（stdout + stderr 合并，避免超长输出）
        all_lines = (p.stdout or '').splitlines() + (p.stderr or '').splitlines()
        tail = [x for x in all_lines if x.strip()][-args.tail_lines:]

        # 结果判定：退出码 0 为构建成功
        ok = (p.returncode == 0)
        if ok:
            zcommon.zlog('构建成功: 耗时 {}ms'.format(dur), 'INFO', args.run_dir)
        else:
            zcommon.zlog('构建失败: exitCode={}'.format(p.returncode), 'ERROR', args.run_dir)
        zcommon.zresult(ok,
                        data={'exitCode': p.returncode, 'durationMs': dur, 'outputTail': tail},
                        error='' if ok else '构建命令退出码 {}'.format(p.returncode),
                        exit_code=0 if ok else 1)
    except Exception as e:  # noqa: BLE001
        zcommon.zlog('构建执行异常: {}'.format(e), 'ERROR', args.run_dir)
        zcommon.zresult(False, error=str(e), exit_code=1)


if __name__ == '__main__':
    main()
