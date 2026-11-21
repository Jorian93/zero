# -*- coding: utf-8 -*-
"""
知识条目入库：生成 frontmatter（含 sourceRun 可追溯）并写入 knowledge/{type}s/。

入库判据由知识库更新员把握；本脚本负责落盘格式与索引联动（导入 update_index.rebuild_index）。
条目 JSON 结构（对象或数组）：
    { "type": "pattern|decision|task", "title": "...", "body": "Markdown 正文", "tags": ["a","b"] }

用法：
    python scripts/knowledge/add_entry.py --entry-json entries.json --source-run 20260121-143210-feature-login
"""
import sys
import os
import argparse

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')))
import zcommon  # noqa: E402

# 本目录（供导入 update_index）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import update_index  # noqa: E402

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
# 合法条目类型（对应子目录 patterns / decisions / tasks）
VALID_TYPES = ('pattern', 'decision', 'task')


def yaml_quote(s):
    """YAML 单引号安全转义（' → ''，整体加单引号）。"""
    return "'" + str(s).replace("'", "''") + "'"


def main():
    """命令行入口：校验 → 逐条写入 → 索引联动。"""
    ap = argparse.ArgumentParser(description='Zero 知识条目入库')
    ap.add_argument('--entry-json', required=True, help='条目 JSON 文件路径（对象或数组）')
    ap.add_argument('--source-run', required=True, help='来源 runId（硬性要求，可追溯）')
    ap.add_argument('--knowledge-dir', default=os.path.join(REPO_ROOT, 'knowledge'), help='知识库目录')
    ap.add_argument('--run-dir', default='', help='Run 工作区（写日志）')
    args = ap.parse_args()

    zcommon.init_log('add-entry', args.run_dir)
    try:
        # 输入校验
        if not os.path.isfile(args.entry_json):
            zcommon.zlog('条目文件不存在: {}'.format(args.entry_json), 'ERROR', args.run_dir)
            zcommon.zresult(False, error='条目文件不存在: {}'.format(args.entry_json), exit_code=2)
        if not os.path.isdir(args.knowledge_dir):
            zcommon.zlog('知识库目录不存在: {}'.format(args.knowledge_dir), 'ERROR', args.run_dir)
            zcommon.zresult(False, error='知识库目录不存在: {}'.format(args.knowledge_dir), exit_code=2)

        # 条目归一化：单对象包装为数组
        parsed = zcommon.load_json(args.entry_json)
        entries = parsed if isinstance(parsed, list) else [parsed]
        zcommon.zlog('开始入库: {} 条, sourceRun={}'.format(len(entries), args.source_run), 'INFO', args.run_dir)

        import datetime
        stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
        created_at = datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S')
        added = []
        for seq, e in enumerate(entries, 1):
            # 字段校验：type 合法、title/body 非空
            if e.get('type') not in VALID_TYPES:
                zcommon.zlog('条目 type 非法（{}），跳过: {}'.format(e.get('type'), e.get('title')),
                             'ERROR', args.run_dir)
                continue
            if not e.get('title') or not e.get('body'):
                zcommon.zlog('条目缺少 title/body，跳过', 'ERROR', args.run_dir)
                continue
            # 目录与唯一 id：{type}-{时间戳}[-序号]
            type_dir = os.path.join(args.knowledge_dir, e['type'] + 's')
            os.makedirs(type_dir, exist_ok=True)
            entry_id = '{}-{}'.format(e['type'], stamp)
            if seq > 1:
                entry_id = '{}-{}'.format(entry_id, seq)
            tags = e.get('tags') or []
            tags_y = '[' + ', '.join(yaml_quote(t) for t in tags) + ']'
            # frontmatter（单引号转义，保证 YAML 安全）
            front = ['---',
                     'id: {}'.format(entry_id),
                     'title: {}'.format(yaml_quote(e['title'])),
                     'tags: {}'.format(tags_y),
                     'sourceRun: {}'.format(args.source_run),
                     'createdAt: {}'.format(created_at),
                     '---']
            file_path = os.path.join(type_dir, entry_id + '.md')
            zcommon.write_text(file_path, '\n'.join(front) + '\n\n' + e['body'] + '\n')
            zcommon.zlog('条目已写入: {}'.format(file_path), 'INFO', args.run_dir)
            added.append({'id': entry_id, 'type': e['type'], 'title': e['title'], 'path': file_path})

        if not added:
            zcommon.zresult(False, error='没有合法条目可入库', exit_code=1)

        # 索引联动（失败仅告警，不回滚条目）
        index_ok = False
        try:
            index, _ = update_index.rebuild_index(args.knowledge_dir)
            index_ok = True
        except Exception as ex:  # noqa: BLE001
            zcommon.zlog('索引更新失败（条目已保留，可稍后手动重建）: {}'.format(ex), 'WARN', args.run_dir)

        zcommon.zresult(True, data={'added': added, 'count': len(added),
                                    'indexUpdated': index_ok, 'sourceRun': args.source_run}, exit_code=0)
    except Exception as e:  # noqa: BLE001
        zcommon.zlog('入库失败: {}'.format(e), 'ERROR', args.run_dir)
        zcommon.zresult(False, error=str(e), exit_code=1)


if __name__ == '__main__':
    main()
