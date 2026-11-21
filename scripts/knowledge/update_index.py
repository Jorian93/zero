# -*- coding: utf-8 -*-
"""
知识库索引维护：单条更新（--entry）或全量重建（--rebuild），维护 knowledge/index.json。

索引结构：{ "version": 1, "entries": [ { id, type, title, tags, path, sourceRun, createdAt, updated } ] }
path 为相对 KnowledgeDir 的路径（便于迁移）。

用法：
    python scripts/knowledge/update_index.py --knowledge-dir knowledge --rebuild
"""
import sys
import os
import argparse

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')))
import zcommon  # noqa: E402

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))


def parse_frontmatter(path):
    """解析 md 文件头 frontmatter（--- 与 --- 之间的 key: value；tags: [..]）。"""
    result = {}
    in_fm = False
    with open(path, 'r', encoding='utf-8-sig') as f:
        for line in f:
            t = line.strip()
            if t == '---':
                if in_fm:
                    break
                in_fm = True
                continue
            if in_fm and ':' in t:
                head, _, tail = t.partition(':')
                head = head.strip()
                val = tail.strip()
                if head:
                    result[head] = val
    # tags 字符串 → 数组：['a', 'b']
    if 'tags' in result:
        v = result['tags'].strip()
        if v.startswith('[') and v.endswith(']'):
            inner = v[1:-1].strip()
            items = [x.strip().strip("'\"") for x in inner.split(',')] if inner else []
            result['tags'] = items
    return result


def entry_from_file(kdir, path, now):
    """由条目 md 文件构建索引项；无 id 条目返回 None。"""
    fm = parse_frontmatter(path)
    if not fm.get('id'):
        return None
    # 类型推断：子目录名去掉复数 s（patterns→pattern）
    sub = os.path.basename(os.path.dirname(os.path.abspath(path)))
    etype = sub[:-1] if sub.endswith('s') else sub
    full_kdir = os.path.abspath(kdir)
    rel = os.path.relpath(os.path.abspath(path), full_kdir)
    return {
        'id': str(fm['id']),
        'type': etype,
        'title': fm.get('title', ''),
        'tags': fm.get('tags') if isinstance(fm.get('tags'), list) else [],
        'path': rel,
        'sourceRun': fm.get('sourceRun', ''),
        'createdAt': fm.get('createdAt', now),
        'updated': now,
    }


def load_index(kdir):
    """载入现有索引；不存在则返回空结构。"""
    idx_path = os.path.join(kdir, 'index.json')
    if os.path.isfile(idx_path):
        try:
            data = zcommon.load_json(idx_path)
            if isinstance(data, dict) and isinstance(data.get('entries'), list):
                return data
        except Exception:  # noqa: BLE001
            pass
    return {'version': 1, 'entries': []}


def rebuild_index(kdir):
    """全量重建索引；返回 (索引对象, 处理条数)。供 add_entry 导入复用。"""
    now = _now()
    existing = {}
    md_files = []
    for sub in ('patterns', 'decisions', 'tasks'):
        d = os.path.join(kdir, sub)
        if os.path.isdir(d):
            md_files += [os.path.join(d, f) for f in os.listdir(d) if f.endswith('.md')]
    changed = 0
    for f in md_files:
        e = entry_from_file(kdir, f, now)
        if e:
            existing[e['id']] = e
            changed += 1
    index = {'version': 1, 'entries': [existing[k] for k in sorted(existing)]}
    zcommon.write_json(os.path.join(kdir, 'index.json'), index)
    return index, changed


def upsert_entry(kdir, entry_path):
    """单条更新索引；返回 (索引对象, 是否成功)。"""
    now = _now()
    e = entry_from_file(kdir, entry_path, now)
    if not e:
        return None, False
    index = load_index(kdir)
    entries = {x['id']: x for x in index['entries']}
    entries[e['id']] = e
    index['entries'] = [entries[k] for k in sorted(entries)]
    zcommon.write_json(os.path.join(kdir, 'index.json'), index)
    return index, True


def _now():
    """当前 ISO8601 本地时间字符串。"""
    import datetime
    return datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S')


def main():
    """命令行入口：--entry 单条更新 / --rebuild 全量重建。"""
    ap = argparse.ArgumentParser(description='Zero 知识库索引维护')
    ap.add_argument('--knowledge-dir', default=os.path.join(REPO_ROOT, 'knowledge'), help='知识库目录')
    ap.add_argument('--entry', default='', help='单条 md 路径（更新/新增该条索引）')
    ap.add_argument('--rebuild', action='store_true', help='全量重建（优先于 --entry）')
    args = ap.parse_args()

    zcommon.init_log('update-index')
    try:
        if not os.path.isdir(args.knowledge_dir):
            zcommon.zresult(False, error='知识库目录不存在: {}'.format(args.knowledge_dir), exit_code=2)
        if args.rebuild:
            zcommon.zlog('全量重建索引: {}'.format(args.knowledge_dir), 'INFO')
            index, changed = rebuild_index(args.knowledge_dir)
        elif args.entry:
            if not os.path.isfile(args.entry):
                zcommon.zresult(False, error='条目文件不存在: {}'.format(args.entry), exit_code=2)
            index, ok = upsert_entry(args.knowledge_dir, args.entry)
            if not ok:
                zcommon.zresult(False, error='条目缺少 id，无法索引', exit_code=1)
            changed = 1
        else:
            zcommon.zresult(False, error='需要 --entry 或 --rebuild 之一', exit_code=2)
            return
        total = len(index['entries'])
        zcommon.zlog('索引已更新: {}（{} 条，本次处理 {} 条）'
                     .format(os.path.join(args.knowledge_dir, 'index.json'), total, changed), 'INFO')
        zcommon.zresult(True, data={'total': total, 'processed': changed}, exit_code=0)
    except Exception as e:  # noqa: BLE001
        zcommon.zlog('索引更新失败: {}'.format(e), 'ERROR')
        zcommon.zresult(False, error=str(e), exit_code=1)


if __name__ == '__main__':
    main()
