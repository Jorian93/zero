# -*- coding: utf-8 -*-
"""
将 batch_search 的 JSON 结果汇总为证据化 Markdown 摘要。

供任务分析员快速引用：每查询的命中统计、Top 文件、样例证据（文件:行 + 片段）。

用法：
    python scripts/search/summarize.py \
        --input-json ".zero/runs/demo/logs/batch-search.json" \
        --out-md ".zero/runs/demo/01-analysis-evidence.md"
"""
import sys
import os
import argparse

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')))
import zcommon  # noqa: E402


def build_markdown(payload, max_evidence):
    """根据批量搜索结果构建 Markdown 摘要文本。"""
    import datetime
    queries = payload.get('queries') or []
    total_hits = sum(q.get('totalHits', 0) for q in queries)
    lines = ['# 批量搜索证据摘要', '',
             '- 生成时间: {}'.format(datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S')),
             '- 总命中: {}'.format(total_hits),
             '- 查询数: {}'.format(len(queries)), '']
    for q in queries:
        lines.append('## 查询: {}（总命中 {}）'.format(q.get('query'), q.get('totalHits', 0)))
        lines.append('')
        # 各范围命中统计表
        lines.append('| 范围 | 命中 | 扫描文件 | 截断 |')
        lines.append('|---|---|---|---|')
        for scope, sc in (q.get('scopes') or {}).items():
            lines.append('| {} | {} | {} | {} |'.format(
                scope, sc.get('total', 0), sc.get('scanned', 0), sc.get('truncated', False)))
        lines.append('')
        # Top 文件清单
        if q.get('topFiles'):
            lines.append('**Top 文件:**')
            for tf in q['topFiles']:
                lines.append('- `{}`（{} 处）'.format(tf['file'], tf['count']))
            lines.append('')
        # 样例证据（文件:行 + 片段）
        lines.append('**样例证据:**')
        shown = 0
        for sc in (q.get('scopes') or {}).values():
            for h in sc.get('hits') or []:
                if shown >= max_evidence:
                    break
                lines.append('- `{}:{}` — {}'.format(h['file'], h['line'], h['text']))
                shown += 1
            if shown >= max_evidence:
                break
        if shown == 0:
            lines.append('- （无命中）')
        lines.append('')
    return '\n'.join(lines) + '\n'


def main():
    """命令行入口：读取结果 JSON → 生成 Markdown → 输出。"""
    ap = argparse.ArgumentParser(description='批量搜索结果 → 证据化 Markdown 摘要')
    ap.add_argument('--input-json', required=True, help='batch_search 结果 JSON 路径')
    ap.add_argument('--out-md', required=True, help='输出 Markdown 路径')
    ap.add_argument('--max-evidence', type=int, default=8, help='每查询展示的样例证据条数')
    args = ap.parse_args()

    zcommon.init_log('summarize')
    try:
        if not os.path.isfile(args.input_json):
            zcommon.zresult(False, error='输入文件不存在: {}'.format(args.input_json), exit_code=2)
        zcommon.zlog('开始汇总搜索摘要: {}'.format(args.input_json), 'INFO')
        payload = zcommon.load_json(args.input_json)
        # 确保输出目录存在
        out_dir = os.path.dirname(os.path.abspath(args.out_md))
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        zcommon.write_text(args.out_md, build_markdown(payload, args.max_evidence))
        total = sum(q.get('totalHits', 0) for q in payload.get('queries') or [])
        zcommon.zlog('摘要已生成: {}（总命中 {}）'.format(args.out_md, total), 'INFO')
        zcommon.zresult(True, data={'outFile': args.out_md,
                                    'queries': len(payload.get('queries') or []),
                                    'totalHits': total}, exit_code=0)
    except Exception as e:  # noqa: BLE001
        zcommon.zlog('摘要生成失败: {}'.format(e), 'ERROR')
        zcommon.zresult(False, error=str(e), exit_code=1)


if __name__ == '__main__':
    main()
