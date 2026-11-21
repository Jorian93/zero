# -*- coding: utf-8 -*-
"""
Zero 工程迁移脚本：把 Zero 框架部署到本机其他项目进行实际测试。

模式：
- copy（默认）：完整拷贝 agent/skill/scripts/knowledge/spec/README 到 {target}/{dest-name}，
  形成独立实例；部署后自动校验（py_compile + validate_skill），
  并把拷贝件中引导词/README 的 Zero 根路径改写为部署后的绝对路径。
- link：零拷贝。目标项目仅生成 zero-bootstrap.md 引导词（指向 Zero 主仓库绝对路径）
  与 .zero/ 运行态目录；脚本经绝对路径调用主仓库，知识库全局共享、集中沉淀。

两种模式都会：
- 在目标项目创建 .zero/runs 运行态目录；
- 若目标为 git 仓库，确保 .zero/ 已被 .gitignore 忽略（--skip-gitignore 可跳过）。

用法：
    python d:\\workspace\\code\\zero\\scripts\\deploy\\migrate.py --target d:\\workspace\\code\\myapp
    python d:\\workspace\\code\\zero\\scripts\\deploy\\migrate.py --target d:\\workspace\\code\\myapp --mode link
    python d:\\workspace\\code\\zero\\scripts\\deploy\\migrate.py --target d:\\workspace\\code\\myapp --force
"""
import sys
import os
import json
import shutil
import argparse
import subprocess
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')))
import zcommon  # noqa: E402

# Zero 主仓库根（scripts/deploy 的上两级）
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
# 需要拷贝的框架目录与文件（运行态 .zero/、.git/、缓存一律不带）
COPY_DIRS = ['agent', 'skill', 'scripts', 'knowledge', 'spec']
COPY_FILES = ['README.md', '.gitattributes']
# 重部署（--force）时保留的自定义扩展（相对部署根）：
# 自定义 Agent（agent/custom/）、自定义 Skill（skill/custom/）、
# 已沉淀知识库（knowledge/）、Skill 注册表（skill/index.json，含自定义注册项）
PRESERVE_TREES = ['agent/custom', 'skill/custom', 'knowledge']
PRESERVE_FILES = ['skill/index.json']


def copy_ignore(directory, names):
    """copytree 过滤器：排除 .git/.zero/__pycache__/.vscode/.idea 目录与 *.pyc/*.log/.probe.txt 文件。"""
    ig = set()
    for n in names:
        if n in ('.git', '.zero', '__pycache__', '.vscode', '.idea'):
            ig.add(n)
        elif n.endswith('.pyc') or n.endswith('.log') or n == '.probe.txt':
            ig.add(n)
    return ig


def _snapshot_preserved(deploy_root, tmp_base):
    """把重部署需保留的自定义扩展移到临时目录暂存。

    返回 [(暂存路径, 相对路径)]；只移动存在的项，不存在的跳过。
    """
    saved = []
    for rel in PRESERVE_TREES:
        src = os.path.join(deploy_root, *rel.split('/'))
        if os.path.isdir(src):
            dst = os.path.join(tmp_base, *rel.split('/'))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst)
            saved.append((dst, rel))
    for rel in PRESERVE_FILES:
        src = os.path.join(deploy_root, *rel.split('/'))
        if os.path.isfile(src):
            dst = os.path.join(tmp_base, *rel.split('/'))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst)
            saved.append((dst, rel))
    return saved


def _restore_preserved(deploy_root, saved):
    """把暂存的自定义扩展恢复回部署根（覆盖同名的新拷贝件）；返回恢复的相对路径列表。"""
    restored = []
    for tmp_path, rel in saved:
        dst = os.path.join(deploy_root, *rel.split('/'))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.isdir(dst):
            shutil.rmtree(dst)
        elif os.path.isfile(dst):
            os.remove(dst)
        shutil.move(tmp_path, dst)
        restored.append(rel)
    return restored


def copy_framework(target_root, dest_name):
    """拷贝框架目录与文件到 {target}/{dest-name}。

    重部署（部署目录已存在，由 --force 把关）时：
    先把自定义扩展（agent/custom、skill/custom、knowledge、skill/index.json）
    暂存到临时目录，再清空重建并恢复——保证用户在目标项目里的自定义资产不丢失。

    返回 (部署根目录, 拷贝文件数, 已保留的扩展相对路径列表)。
    """
    deploy_root = os.path.join(target_root, dest_name)
    tmp_base = None
    saved = []
    if os.path.isdir(deploy_root):
        # 暂存自定义扩展 → 清空旧部署 → 稍后恢复
        tmp_base = tempfile.mkdtemp(prefix='zero-migrate-')
        saved = _snapshot_preserved(deploy_root, tmp_base)
        shutil.rmtree(deploy_root, ignore_errors=True)
    os.makedirs(deploy_root, exist_ok=True)
    for d in COPY_DIRS:
        src = os.path.join(REPO_ROOT, d)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(deploy_root, d), ignore=copy_ignore)
    for f in COPY_FILES:
        src = os.path.join(REPO_ROOT, f)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(deploy_root, f))
    restored = []
    if saved:
        restored = _restore_preserved(deploy_root, saved)
    if tmp_base and os.path.isdir(tmp_base):
        shutil.rmtree(tmp_base, ignore_errors=True)  # 清理临时目录（已 move 空）
    # 统计拷贝文件数（不含目录）
    count = 0
    for dirpath, _, files in os.walk(deploy_root):
        count += len(files)
    return deploy_root, count, restored


def patch_paths(deploy_root):
    """把部署件（引导词/README）中的 Zero 主仓库路径改写为部署后的绝对路径。

    返回被成功改写的文件相对路径列表（改写失败不阻断部署）。
    """
    patched = []
    for rel in ('spec/prompt/zero-bootstrap.md', 'README.md'):
        p = os.path.join(deploy_root, *rel.split('/'))
        if not os.path.isfile(p):
            continue
        try:
            with open(p, 'r', encoding='utf-8-sig') as f:
                text = f.read()
            if REPO_ROOT in text:
                text = text.replace(REPO_ROOT, deploy_root)
                with open(p, 'w', encoding='utf-8', newline='') as f:
                    f.write(text)
                patched.append(rel)
        except OSError:
            # 改写失败不阻断部署，仅不记录
            continue
    return patched


def ensure_runtime(target_root, skip_gitignore):
    """创建 .zero/runs 运行态目录；并按需把 .zero/ 写入目标 .gitignore。

    返回 (运行态目录, gitignore 处理说明)。
    """
    runs_dir = os.path.join(target_root, '.zero', 'runs')
    os.makedirs(runs_dir, exist_ok=True)
    gi_note = 'skipped(--skip-gitignore)'
    if not skip_gitignore:
        gi_path = os.path.join(target_root, '.gitignore')
        entry = '.zero/'
        if os.path.isfile(gi_path):
            # 已有 .gitignore：缺条目则追加
            with open(gi_path, 'r', encoding='utf-8-sig', errors='replace') as f:
                lines = [ln.strip() for ln in f.read().splitlines()]
            if entry not in lines:
                with open(gi_path, 'a', encoding='utf-8') as f:
                    f.write('\n# Zero 运行态（任务工件与日志）\n.zero/\n')
                gi_note = 'appended'
            else:
                gi_note = 'already-ignored'
        elif os.path.isdir(os.path.join(target_root, '.git')):
            # git 仓库但无 .gitignore：创建之
            with open(gi_path, 'w', encoding='utf-8') as f:
                f.write('# Zero 运行态（任务工件与日志）\n.zero/\n')
            gi_note = 'created'
        else:
            gi_note = 'not-a-git-repo'
    return runs_dir, gi_note


def verify_deployed(deploy_root):
    """部署后自检：全部 .py 编译检查 + Skill 契约校验（在部署目录内执行）。

    返回 {compileOk, compileErrors, skillCheck, skillSummary}。
    """
    compile_errors = []
    scripts_dir = os.path.join(deploy_root, 'scripts')
    for dirpath, _, files in os.walk(scripts_dir):
        if '__pycache__' in dirpath:
            continue
        for name in files:
            if name.endswith('.py'):
                p = os.path.join(dirpath, name)
                r = subprocess.run([sys.executable, '-m', 'py_compile', p],
                                   capture_output=True, text=True)
                if r.returncode != 0:
                    compile_errors.append('{}: {}'.format(name, (r.stderr or '').strip()[:200]))
    skill_ok, skill_summary = False, ''
    vs = os.path.join(scripts_dir, 'lib', 'validate_skill.py')
    if os.path.isfile(vs):
        r = subprocess.run([sys.executable, vs, '--skill-dir',
                            os.path.join(deploy_root, 'skill')],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        try:
            # 契约：stdout 末行为 JSON 结果
            payload = json.loads(r.stdout.strip().splitlines()[-1])
            skill_ok = bool(payload.get('ok'))
            data = payload.get('data') or {}
            skill_summary = 'total={}, failed={}'.format(data.get('total'), data.get('failed'))
        except Exception:  # noqa: BLE001
            skill_summary = '结果解析失败'
    return {'compileOk': not compile_errors, 'compileErrors': compile_errors,
            'skillCheck': skill_ok, 'skillSummary': skill_summary}


def write_link_bootstrap(target_root):
    """link 模式：把主仓库引导词复制为 {target}/zero-bootstrap.md；返回目标路径（缺失返回 None）。"""
    src = os.path.join(REPO_ROOT, 'spec', 'prompt', 'zero-bootstrap.md')
    if not os.path.isfile(src):
        return None
    dst = os.path.join(target_root, 'zero-bootstrap.md')
    shutil.copy2(src, dst)
    return dst


def main():
    """命令行入口：校验目标 → 按模式部署 → 自检 → 输出结果与下一步指引。"""
    ap = argparse.ArgumentParser(description='Zero 工程迁移脚本（部署到其他项目实测）')
    ap.add_argument('--target', required=True, help='目标项目根目录（必须已存在）')
    ap.add_argument('--mode', default='copy', choices=['copy', 'link'],
                    help='copy=完整拷贝独立实例（默认）；link=零拷贝引用主仓库')
    ap.add_argument('--dest-name', default='zero', help='copy 模式下框架在目标内的目录名（默认 zero）')
    ap.add_argument('--force', action='store_true',
                    help='目标已存在时允许覆盖（copy 的部署目录 / link 的引导词文件）')
    ap.add_argument('--skip-gitignore', action='store_true', help='不修改目标项目的 .gitignore')
    ap.add_argument('--run-dir', default='', help='Run 工作区（写日志）')
    args = ap.parse_args()

    zcommon.init_log('migrate', args.run_dir)
    try:
        target = os.path.abspath(args.target)
        # 参数校验：目标必须存在、是目录、且不能是 Zero 主仓库自身
        if not os.path.isdir(target):
            zcommon.zlog('目标目录不存在: {}'.format(target), 'ERROR', args.run_dir)
            zcommon.zresult(False, error='目标目录不存在: {}'.format(target), exit_code=2)
        if os.path.normcase(target) == os.path.normcase(REPO_ROOT):
            zcommon.zlog('目标不能是 Zero 主仓库自身', 'ERROR', args.run_dir)
            zcommon.zresult(False, error='目标不能是 Zero 主仓库自身', exit_code=2)
        zcommon.zlog('迁移开始: mode={}, target={}'.format(args.mode, target), 'INFO', args.run_dir)

        if args.mode == 'copy':
            # —— copy 模式：完整拷贝 + 路径改写 + 自检 ——
            deploy_root = os.path.join(target, args.dest_name)
            if os.path.exists(deploy_root) and not args.force:
                zcommon.zlog('部署目录已存在（需要 --force 覆盖）: {}'.format(deploy_root), 'ERROR', args.run_dir)
                zcommon.zresult(False, error='部署目录已存在: {}（需要 --force 覆盖）'.format(deploy_root), exit_code=2)
            deploy_root, count, preserved = copy_framework(target, args.dest_name)
            zcommon.zlog('框架已拷贝: {}（{} 个文件）'.format(deploy_root, count), 'INFO', args.run_dir)
            if preserved:
                zcommon.zlog('重部署已保留自定义扩展: {}'.format(', '.join(preserved)), 'INFO', args.run_dir)
            patched = patch_paths(deploy_root)
            runs_dir, gi_note = ensure_runtime(target, args.skip_gitignore)
            verify = verify_deployed(deploy_root)
            ok = verify['compileOk'] and verify['skillCheck']
            zcommon.zlog('部署自检: compileOk={}, skillCheck={} ({})'.format(
                verify['compileOk'], verify['skillCheck'], verify['skillSummary']),
                'INFO' if ok else 'ERROR', args.run_dir)
            bootstrap = os.path.join(deploy_root, 'spec', 'prompt', 'zero-bootstrap.md')
            next_steps = [
                '在 VS Code 打开目标项目，启动 Copilot Chat（Agent 模式）',
                '把 {} 的引导词粘贴到对话并附上任务描述'.format(bootstrap),
                '快速自测: python "{}" --queries "test" --workspace-root "{}"'.format(
                    os.path.join(deploy_root, 'scripts', 'search', 'batch_search.py'), target),
            ]
            zcommon.zresult(ok,
                            data={'mode': 'copy', 'target': target, 'deployPath': deploy_root,
                                  'copiedFiles': count, 'patchedFiles': patched,
                                  'preserved': preserved,
                                  'runsDir': runs_dir, 'gitignore': gi_note,
                                  'verify': verify, 'bootstrap': bootstrap,
                                  'nextSteps': next_steps},
                            error='' if ok else '部署完成但自检未全部通过',
                            exit_code=0 if ok else 1)
        else:
            # —— link 模式：引导词 + 运行态（脚本引用主仓库绝对路径）——
            bootstrap = os.path.join(target, 'zero-bootstrap.md')
            if os.path.isfile(bootstrap) and not args.force:
                zcommon.zlog('引导词已存在（需要 --force 覆盖）: {}'.format(bootstrap), 'ERROR', args.run_dir)
                zcommon.zresult(False, error='引导词已存在: {}（需要 --force 覆盖）'.format(bootstrap), exit_code=2)
            bootstrap = write_link_bootstrap(target)
            if bootstrap is None:
                zcommon.zlog('主仓库缺少 spec/prompt/zero-bootstrap.md', 'ERROR', args.run_dir)
                zcommon.zresult(False, error='主仓库缺少引导词文件', exit_code=3)
            runs_dir, gi_note = ensure_runtime(target, args.skip_gitignore)
            zcommon.zlog('link 模式完成: 引导词={}'.format(bootstrap), 'INFO', args.run_dir)
            next_steps = [
                '把 {} 的内容粘贴到 Copilot Chat 并附上任务描述（脚本直接引用主仓库绝对路径）'.format(bootstrap),
                '批量搜索示例: python "{}" --queries "test" --workspace-root "{}"'.format(
                    os.path.join(REPO_ROOT, 'scripts', 'search', 'batch_search.py'), target),
                '知识库集中在主仓库沉淀，多项目共享',
            ]
            zcommon.zresult(True, data={'mode': 'link', 'target': target, 'bootstrap': bootstrap,
                                        'runsDir': runs_dir, 'gitignore': gi_note,
                                        'zeroHome': REPO_ROOT, 'nextSteps': next_steps}, exit_code=0)
    except Exception as e:  # noqa: BLE001
        zcommon.zlog('迁移失败: {}'.format(e), 'ERROR', args.run_dir)
        zcommon.zresult(False, error=str(e), exit_code=1)


if __name__ == '__main__':
    main()
