# -*- coding: utf-8 -*-
"""
健康检查：URL / 进程 / TCP 端口三种只读探测（不修改任何端口与配置）。

供部署操作员在构建/发布后验证服务可用性。三种探针可组合，全部通过才算健康。
参数名使用 --host-name（语义清晰，且与 -url/-process-name 风格一致）。

用法：
    python scripts/deploy/healthcheck.py --url "http://localhost:8080/health"
    python scripts/deploy/healthcheck.py --process-name python --host-name 127.0.0.1 --port 8080
"""
import sys
import os
import argparse
import subprocess
import urllib.request

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')))
import zcommon  # noqa: E402


def check_http(url, timeout_sec):
    """HTTP GET 探针：状态码 2xx/3xx 视为通过。"""
    import time
    sw = time.time()
    try:
        with urllib.request.urlopen(url, timeout=timeout_sec) as resp:
            status = getattr(resp, 'status', resp.getcode() or 0)
        ok = 200 <= status < 400
        return {'kind': 'http', 'target': url, 'ok': ok,
                'detail': 'status={}'.format(status), 'latencyMs': int((time.time() - sw) * 1000)}
    except Exception as e:  # noqa: BLE001
        return {'kind': 'http', 'target': url, 'ok': False,
                'detail': str(e), 'latencyMs': int((time.time() - sw) * 1000)}


def check_process(name):
    """进程探针：tasklist 只读查询，存在即通过。"""
    # 名称不带 .exe 时补全（Windows 映像名以 .exe 结尾）
    image = name if name.lower().endswith('.exe') else (name + '.exe')
    try:
        p = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq {}'.format(image)],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        found = image.lower() in (p.stdout or '').lower()
        return {'kind': 'process', 'target': name, 'ok': found,
                'detail': 'image={}'.format(image), 'latencyMs': 0}
    except Exception as e:  # noqa: BLE001
        return {'kind': 'process', 'target': name, 'ok': False, 'detail': str(e), 'latencyMs': 0}


def check_tcp(host, port, timeout_sec):
    """TCP 连接探针（只读探测，绝不修改端口配置）。"""
    import socket
    try:
        with socket.create_connection((host, port), timeout=timeout_sec):
            ok = True
            detail = 'connected=True'
    except Exception as e:  # noqa: BLE001
        ok = False
        detail = str(e)
    return {'kind': 'tcp', 'target': '{}:{}'.format(host, port), 'ok': ok, 'detail': detail, 'latencyMs': 0}


def main():
    """命令行入口：参数校验 → 执行探针 → 汇总判定。"""
    ap = argparse.ArgumentParser(description='Zero 健康检查（只读探测）')
    ap.add_argument('--url', default='', help='HTTP 探测地址（GET，2xx/3xx 视为通过）')
    ap.add_argument('--process-name', default='', help='进程探测（存在即通过）')
    ap.add_argument('--host-name', default='', help='TCP 探测主机（需与 --port 同时提供）')
    ap.add_argument('--port', type=int, default=0, help='TCP 探测端口（只读连接探测）')
    ap.add_argument('--timeout-sec', type=int, default=10, help='单项探测超时（秒）')
    ap.add_argument('--run-dir', default='', help='Run 工作区（写日志）')
    args = ap.parse_args()

    zcommon.init_log('healthcheck', args.run_dir)
    try:
        # 参数校验：至少一种探针；host 与 port 成对
        if not args.url and not args.process_name and not (args.host_name and args.port > 0):
            zcommon.zresult(False, error='至少提供 --url / --process-name / (--host-name + --port) 之一',
                            exit_code=2)
        if (args.host_name and args.port <= 0) or (args.port > 0 and not args.host_name):
            zcommon.zresult(False, error='--host-name 与 --port 必须同时提供', exit_code=2)

        zcommon.zlog('开始健康检查: url={}, process={}, tcp={}:{}'
                     .format(args.url, args.process_name, args.host_name, args.port), 'INFO', args.run_dir)
        checks = []
        if args.url:
            c = check_http(args.url, args.timeout_sec)
            checks.append(c)
            if not c['ok']:
                zcommon.zlog('HTTP 探测未通过: {}'.format(c['detail']), 'WARN', args.run_dir)
        if args.process_name:
            c = check_process(args.process_name)
            checks.append(c)
            if not c['ok']:
                zcommon.zlog('进程不存在: {}'.format(args.process_name), 'WARN', args.run_dir)
        if args.host_name and args.port > 0:
            c = check_tcp(args.host_name, args.port, args.timeout_sec)
            checks.append(c)
            if not c['ok']:
                zcommon.zlog('TCP 探测未通过: {}:{}'.format(args.host_name, args.port), 'WARN', args.run_dir)

        # 汇总：全部通过才算健康
        all_passed = all(c['ok'] for c in checks)
        zcommon.zlog('健康检查完成: allPassed={}'.format(all_passed),
                     'INFO' if all_passed else 'ERROR', args.run_dir)
        zcommon.zresult(all_passed, data={'checks': checks, 'allPassed': all_passed},
                        error='' if all_passed else '存在未通过的探针',
                        exit_code=0 if all_passed else 1)
    except Exception as e:  # noqa: BLE001
        zcommon.zlog('健康检查异常: {}'.format(e), 'ERROR', args.run_dir)
        zcommon.zresult(False, error=str(e), exit_code=1)


if __name__ == '__main__':
    main()
