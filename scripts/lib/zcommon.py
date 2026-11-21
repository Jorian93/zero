# -*- coding: utf-8 -*-
"""
Zero 系统公共库：统一日志（zlog）与脚本结果输出（zresult）。

被所有 scripts/ 下的脚本导入使用：
    import sys, os
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'lib')))
    import zcommon

契约（与 spec/skill-script.md 一致）：
- 日志行格式：[ISO8601] [级别] [脚本名] 消息；级别 DEBUG/INFO/WARN/ERROR。
- 日志输出到 stderr（控制台可见），stdout 仅保留末行 JSON 结果，便于机器解析。
- 同时追加写入 {RunDir}/logs/{脚本名}-{yyyyMMdd}.log。
- zresult：stdout 最后一行输出 {"ok":..,"data":..,"error":..,"logs":[..)}，
  并可按退出码结束进程（0 成功 / 1 一般错误 / 2 参数错误 / 3 环境缺失）。
"""
import sys
import os
import json
import datetime

# Windows 控制台编码保护：强制 UTF-8，避免中文乱码（Python >= 3.7）
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

# 模块级上下文：当前脚本名与日志目录（由 init_log 设置）
_SCRIPT_NAME = 'zero'
_LOG_DIR = None


def init_log(script_name, run_dir=''):
    """初始化日志上下文。

    :param script_name: 调用方脚本名（日志前缀与日志文件名）
    :param run_dir: Run 工作区路径；存在时创建 logs 子目录，返回其路径，否则返回 None
    """
    global _SCRIPT_NAME, _LOG_DIR
    _SCRIPT_NAME = script_name
    _LOG_DIR = None
    if run_dir and os.path.isdir(run_dir):
        _LOG_DIR = os.path.join(run_dir, 'logs')
        os.makedirs(_LOG_DIR, exist_ok=True)
    return _LOG_DIR


def _log_file_dir(run_dir):
    """解析本次写日志的目标目录：优先显式 run_dir，其次 init_log 缓存。"""
    d = _LOG_DIR
    if run_dir and os.path.isdir(run_dir):
        d = os.path.join(run_dir, 'logs')
        os.makedirs(d, exist_ok=True)
    return d


def zlog(msg, level='INFO', run_dir=''):
    """写一条日志：stderr（控制台）+ 日志文件。

    :param msg: 日志消息
    :param level: DEBUG / INFO / WARN / ERROR（ERROR 必须附上下文信息）
    :param run_dir: Run 工作区（可选；提供时即使未 init_log 也可写文件）
    """
    ts = datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S')
    line = '[{}] [{}] [{}] {}'.format(ts, level, _SCRIPT_NAME, msg)
    print(line, file=sys.stderr, flush=True)
    d = _log_file_dir(run_dir)
    if d:
        fn = os.path.join(d, '{}-{}.log'.format(_SCRIPT_NAME,
                                                datetime.datetime.now().strftime('%Y%m%d')))
        try:
            with open(fn, 'a', encoding='utf-8') as f:
                f.write(line + '\n')
        except OSError:
            # 日志写文件失败不阻断主流程（控制台仍可见）
            print('[WARN] 写日志文件失败', file=sys.stderr, flush=True)


def zresult(ok, data=None, error=None, logs=None, exit_code=None):
    """输出脚本契约要求的末行 JSON 结果，并可设置进程退出码。"""
    payload = {'ok': bool(ok), 'data': data, 'error': error, 'logs': logs or []}
    print(json.dumps(payload, ensure_ascii=False, separators=(',', ':')), flush=True)
    if exit_code is not None:
        sys.exit(exit_code)


def load_json(path):
    """读取 UTF-8 JSON 文件并返回解析对象（兼容 BOM）。"""
    with open(path, 'r', encoding='utf-8-sig') as f:
        return json.load(f)


def write_json(path, obj):
    """将对象以缩进 JSON 写入 UTF-8 文件。"""
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def read_text(path):
    """读取 UTF-8 文本（兼容 BOM）。"""
    with open(path, 'r', encoding='utf-8-sig') as f:
        return f.read()


def write_text(path, text):
    """写入 UTF-8 文本（统一 CRLF 换行，Windows 友好）。"""
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text.replace('\r\n', '\n').replace('\n', '\r\n'))
