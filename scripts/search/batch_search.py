# -*- coding: utf-8 -*-
"""
Zero 批量并行搜索：多查询并行检索 code/docs/knowledge，产出结构化 JSON 证据。

用于任务分析前期加速：一次执行多个查询，聚合去重，输出命中（文件:行 + 片段）。
并行方案：ThreadPoolExecutor（每查询一个任务，IO 密集场景线程池即可）。
排除目录：.git/node_modules/bin/obj/dist/build/.zero 等通用噪声目录。

用法：
    python scripts/search/batch_search.py --queries "登录,JWT,token" \
        --scope code,docs,knowledge --workspace-root . --run-dir ".zero/runs/demo"
"""
import sys
import os
import argparse
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')))
import zcommon  # noqa: E402

# 仓库根（scripts/search 的上两级）
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))

# 各范围检索的文件扩展名
CODE_EXT = {'.cs', '.ts', '.tsx', '.js', '.jsx', '.py', '.ps1', '.java', '.go', '.rs',
            '.cpp', '.cc', '.h', '.hpp', '.sql', '.vb', '.fs', '.php', '.rb', '.kt',
            '.swift', '.vue', '.svelte'}
DOC_EXT = {'.md', '.txt', '.rst', '.adoc'}
# 排除目录（通用噪声）：os.walk 剪枝，不进入这些目录
EXCLUDE_DIRS = {'.git', 'node_modules', 'bin', 'obj', 'dist', 'build', '.zero',
                '.vs', 'packages', 'target', 'venv', '.venv', '__pycache__', '.idea', '.vscode'}


def collect_files(root, exts):
    """枚举根目录下、指定扩展名、排除噪声目录的文件清单（walk 剪枝，不深入排除目录）。"""
    out = []
    if not root or not os.path.isdir(root):
        return out
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
        for name in filenames:
            if os.path.splitext(name)[1].lower() in exts:
                out.append(os.path.join(dirpath, name))
    return out


def search_files(files, query, max_hits, max_snippet):
    """在文件清单中做子串检索（等价 SimpleMatch），返回 (命中列表, 总数)。"""
    hits = []
    total = 0
    for path in files:
        try:
            with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                for lineno, line in enumerate(f, 1):
                    if query in line:
                        total += 1
                        if len(hits) < max_hits:
                            text = line.strip()
                            if len(text) > max_snippet:
                                text = text[:max_snippet] + '...'
                            hits.append({'file': os.path.abspath(path), 'line': lineno, 'text': text})
        except OSError:
            continue  # 单文件读取失败不影响整体
    return hits, total


def search_query(query, targets, max_per_query, max_snippet):
    """单个查询的工作体：对每个范围检索并汇总。"""
    scopes = {}
    for scope, files in targets.items():
        if not files:
            scopes[scope] = {'hits': [], 'total': 0, 'truncated': False, 'scanned': 0}
            continue
        hits, total = search_files(files, query, max_per_query, max_snippet)
        scopes[scope] = {'hits': hits, 'total': total,
                         'truncated': total >= max_per_query, 'scanned': len(files)}
    return {'query': query, 'scopes': scopes}


def main():
    """命令行入口：构建目标文件表 → 并行检索 → 聚合 → 落盘与输出。"""
    ap = argparse.ArgumentParser(description='Zero 批量并行搜索')
    ap.add_argument('--queries', required=True, help='查询词：逗号分隔（3-8 条为宜）')
    ap.add_argument('--scope', default='code,docs,knowledge', help='检索范围，逗号分隔')
    ap.add_argument('--workspace-root', default='', help='代码与文档根目录（默认当前目录）')
    ap.add_argument('--knowledge-dir', default='', help='知识库目录（默认仓库 knowledge/）')
    ap.add_argument('--max-per-query', type=int, default=20, help='每查询每范围命中上限')
    ap.add_argument('--max-snippet', type=int, default=200, help='片段截断长度（字符）')
    ap.add_argument('--run-dir', default='', help='Run 工作区（写日志与结果 JSON）')
    args = ap.parse_args()

    zcommon.init_log('batch-search', args.run_dir)
    import time
    sw = time.time()
    try:
        # 参数归一化
        q_list = [q.strip() for q in str(args.queries).split(',') if q.strip()]
        scopes = [s.strip().lower() for s in str(args.scope).split(',') if s.strip()]
        if not q_list:
            zcommon.zresult(False, error='查询词为空', exit_code=2)
        ws_root = args.workspace_root or os.getcwd()
        kdir = args.knowledge_dir or os.path.join(REPO_ROOT, 'knowledge')

        # 构建各范围目标文件表（一次枚举，多查询复用）
        targets = {}
        for s in scopes:
            if s == 'code':
                targets['code'] = collect_files(ws_root, CODE_EXT)
            elif s == 'docs':
                targets['docs'] = collect_files(ws_root, DOC_EXT)
            elif s == 'knowledge':
                targets['knowledge'] = collect_files(kdir, DOC_EXT | {'.json'})
            else:
                zcommon.zlog('未知 scope 已忽略: {}'.format(s), 'WARN', args.run_dir)
        files_scanned = sum(len(v) for v in targets.values())
        zcommon.zlog('开始批量搜索: {} 个查询, 范围={}, 目标文件 {} 个'
                     .format(len(q_list), ','.join(targets), files_scanned), 'INFO', args.run_dir)

        # 并行执行（线程池：每查询一个任务）
        with ThreadPoolExecutor(max_workers=min(8, max(1, len(q_list)))) as pool:
            results = list(pool.map(
                lambda q: search_query(q, targets, args.max_per_query, args.max_snippet), q_list))

        # 聚合：每查询总命中 + Top 文件（去重统计）
        grand_total = 0
        for r in results:
            total = 0
            file_count = {}
            for sc in r['scopes'].values():
                total += sc['total']
                for h in sc['hits']:
                    file_count[h['file']] = file_count.get(h['file'], 0) + 1
            r['totalHits'] = total
            r['topFiles'] = [{'file': k, 'count': v}
                             for k, v in sorted(file_count.items(), key=lambda x: -x[1])[:5]]
            grand_total += total
        dur_ms = int((time.time() - sw) * 1000)

        # 落盘完整结果（供 summarize 与审计使用）
        if args.run_dir and os.path.isdir(args.run_dir):
            out_json = os.path.join(args.run_dir, 'logs', 'batch-search.json')
            os.makedirs(os.path.dirname(out_json), exist_ok=True)
            zcommon.write_json(out_json, {'queries': results})
            zcommon.zlog('完整结果已写入: {}'.format(out_json), 'DEBUG', args.run_dir)

        zcommon.zlog('批量搜索完成: 总命中 {}, 耗时 {}ms'.format(grand_total, dur_ms), 'INFO', args.run_dir)
        zcommon.zresult(True, data={
            'queries': results,
            'stats': {'durationMs': dur_ms, 'queries': len(q_list), 'scopes': list(targets),
                      'filesScanned': files_scanned, 'totalHits': grand_total},
        }, exit_code=0)
    except Exception as e:  # noqa: BLE001
        zcommon.zlog('批量搜索失败: {}'.format(e), 'ERROR', args.run_dir)
        zcommon.zresult(False, error=str(e), exit_code=1)


if __name__ == '__main__':
    main()
