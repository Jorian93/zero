# -*- coding: utf-8 -*-
"""
Zero 系统安装工具：把 Zero 多 Agent 框架安装到用户项目（或任意指定目录），
在目标处生成 .zero 目录，内含全部必要运行文件，供其他用户以一条命令安装使用。

模式：
- local（默认）：在 {target}\\.zero\\ 生成完整运行时（agents/skills/scripts/hooks/
  plugins/knowledge/spec + 引导词 + runs 运行态目录）。安装后自动自检
  （全部 .py 编译 + Skill 契约校验，含插件发现）。重装（--force）保留自定义资产：
  agents/custom、skills/custom、hooks/custom、plugins、knowledge、skills/index.json。
- link：零拷贝。目标仅生成 zero-bootstrap.md（指向本仓库绝对路径）与
  .zero/runs、.zero/logs 运行态目录；脚本直接引用本仓库，知识库集中沉淀。

卸载：--uninstall（需配合 --force 确认）删除 {target}\\.zero 与 zero-bootstrap.md；
.gitignore 中的运行态条目保留（无害）。

用法：
    python install.py                                   # 安装到当前目录
    python install.py --target d:\\path\\to\\project    # 安装到指定目录
    python install.py --target <项目> --mode link       # 零拷贝引用模式
    python install.py --target <项目> --force           # 覆盖重装（保留自定义资产）
    python install.py --target <项目> --uninstall --force   # 卸载

网络安装（单文件运行，无需先克隆仓库）：
    # Windows PowerShell
    Invoke-WebRequest https://raw.githubusercontent.com/<user>/zero/main/install.py -OutFile install.py
    python install.py --target <项目> --source https://github.com/<user>/zero.git
    # Linux / macOS
    curl -fsSL https://raw.githubusercontent.com/<user>/zero/main/install.py -o install.py
    python install.py --target <项目> --source https://github.com/<user>/zero.git
"""
import sys
import os
import json
import shutil
import datetime
import tempfile
import argparse
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))  # Zero 源根（默认 install.py 所在目录；--source 可覆盖）

# —— 安装器自带轻量日志与结果输出（契约与 scripts 一致：stderr 日志 + stdout 末行 JSON）——
# 独立实现（不导入 scripts/lib/zcommon），使本文件可单独下载到任意机器运行（网络安装场景）。
# 控制台编码保护：强制 UTF-8，避免中文乱码（Python >= 3.7）
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


def zlog(msg, level='INFO', run_dir=''):
    """安装器日志：[时间][级别][install] 消息 → stderr；提供 run_dir 时同步写 {run_dir}/logs/。"""
    line = '[{}] [{}] [install] {}'.format(
        datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S'), level, msg)
    print(line, file=sys.stderr, flush=True)
    try:
        if run_dir and os.path.isdir(run_dir):
            d = os.path.join(run_dir, 'logs')
            os.makedirs(d, exist_ok=True)
            fn = os.path.join(d, 'install-{}.log'.format(datetime.datetime.now().strftime('%Y%m%d')))
            with open(fn, 'a', encoding='utf-8') as f:
                f.write(line + '\n')
    except OSError:
        pass  # 日志写文件失败不阻断安装


def zresult(ok, data=None, error=None, exit_code=None):
    """安装器结果输出：stdout 末行 JSON（{ok, data, error, logs}）；exit_code 非 None 时退出。"""
    print(json.dumps({'ok': bool(ok), 'data': data, 'error': error, 'logs': []},
                     ensure_ascii=False, separators=(',', ':')), flush=True)
    if exit_code is not None:
        sys.exit(exit_code)

# .zero 内放置的运行时目录（.git/.zero/__pycache__ 等由 copy_ignore 排除）
RUNTIME_DIRS = ['agents', 'skills', 'scripts', 'hooks', 'plugins', 'knowledge', 'spec']
RUNTIME_FILES = ['README.md']
# 重装（--force）时保留的自定义资产（相对 .zero 根）：
# 自定义 Agent / 自定义 Skill / 自定义钩子 / 插件目录 / 已沉淀知识 / Skill 注册表
PRESERVE_TREES = ['agents/custom', 'skills/custom', 'hooks/custom', 'plugins', 'knowledge']
PRESERVE_FILES = ['skills/index.json']
# 写入目标 .gitignore 的运行态条目（框架文件建议入库共享，仅忽略运行态）
GITIGNORE_ENTRIES = ['.zero/runs/', '.zero/logs/']


def copy_ignore(directory, names):
    """copytree 过滤器：排除 .git/.zero/__pycache__/.vscode/.idea 与 *.pyc/*.log/.probe.txt。"""
    ig = set()
    for n in names:
        if n in ('.git', '.zero', '__pycache__', '.vscode', '.idea'):
            ig.add(n)
        elif n.endswith('.pyc') or n.endswith('.log') or n == '.probe.txt':
            ig.add(n)
    return ig


def _snapshot_preserved(zero_dir, tmp_base):
    """重装前把需保留的自定义资产移到临时目录暂存；返回 [(暂存路径, 相对路径)]。"""
    saved = []
    for rel in PRESERVE_TREES:
        src = os.path.join(zero_dir, *rel.split('/'))
        if os.path.isdir(src):
            dst = os.path.join(tmp_base, *rel.split('/'))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst)
            saved.append((dst, rel))
    for rel in PRESERVE_FILES:
        src = os.path.join(zero_dir, *rel.split('/'))
        if os.path.isfile(src):
            dst = os.path.join(tmp_base, *rel.split('/'))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst)
            saved.append((dst, rel))
    return saved


def _restore_preserved(zero_dir, saved):
    """把暂存的自定义资产恢复回 .zero（覆盖同名新拷贝）；返回恢复的相对路径列表。"""
    restored = []
    for tmp_path, rel in saved:
        dst = os.path.join(zero_dir, *rel.split('/'))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.isdir(dst):
            shutil.rmtree(dst)
        elif os.path.isfile(dst):
            os.remove(dst)
        shutil.move(tmp_path, dst)
        restored.append(rel)
    return restored


def patch_paths(zero_dir):
    """把安装件（引导词/README）中的仓库根路径改写为 .zero 绝对路径；返回改写文件列表。"""
    patched = []
    for rel in ('spec/prompt/zero-bootstrap.md', 'README.md'):
        p = os.path.join(zero_dir, *rel.split('/'))
        if not os.path.isfile(p):
            continue
        try:
            with open(p, 'r', encoding='utf-8-sig') as f:
                text = f.read()
            if HERE in text:
                text = text.replace(HERE, zero_dir)
                with open(p, 'w', encoding='utf-8', newline='') as f:
                    f.write(text)
                patched.append(rel)
        except OSError:
            continue  # 改写失败不阻断安装
    return patched


def ensure_runtime(target, skip_gitignore):
    """创建 .zero/runs 运行态目录；并按需把运行态条目写入目标 .gitignore。

    返回 (runs 目录, gitignore 处理说明)。
    """
    runs_dir = os.path.join(target, '.zero', 'runs')
    os.makedirs(runs_dir, exist_ok=True)
    gi_note = 'skipped(--skip-gitignore)'
    if not skip_gitignore:
        gi_path = os.path.join(target, '.gitignore')
        if os.path.isfile(gi_path):
            with open(gi_path, 'r', encoding='utf-8-sig', errors='replace') as f:
                lines = [ln.strip() for ln in f.read().splitlines()]
            missing = [e for e in GITIGNORE_ENTRIES if e not in lines]
            if missing:
                with open(gi_path, 'a', encoding='utf-8') as f:
                    f.write('\n# Zero 运行态（任务工件与日志）\n' + '\n'.join(missing) + '\n')
                gi_note = 'appended:' + ','.join(missing)
            else:
                gi_note = 'already-ignored'
        elif os.path.isdir(os.path.join(target, '.git')):
            with open(gi_path, 'w', encoding='utf-8') as f:
                f.write('# Zero 运行态（任务工件与日志）\n' + '\n'.join(GITIGNORE_ENTRIES) + '\n')
            gi_note = 'created'
        else:
            gi_note = 'not-a-git-repo'
    return runs_dir, gi_note


def install_local(target):
    """local 模式安装：生成 {target}/.zero 完整运行时。

    返回结果字典（zeroDir/copiedFiles/patchedFiles/preserved/bootstrap 等）。
    """
    zero_dir = os.path.join(target, '.zero')
    tmp_base = None
    saved = []
    if os.path.isdir(zero_dir):
        # 暂存自定义资产 → 清空旧安装 → 重建 → 恢复（由 --force 把关）
        tmp_base = tempfile.mkdtemp(prefix='zero-install-')
        saved = _snapshot_preserved(zero_dir, tmp_base)
        shutil.rmtree(zero_dir, ignore_errors=True)
    os.makedirs(zero_dir, exist_ok=True)
    for d in RUNTIME_DIRS:
        src = os.path.join(HERE, d)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(zero_dir, d), ignore=copy_ignore)
    for f in RUNTIME_FILES:
        src = os.path.join(HERE, f)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(zero_dir, f))
    restored = []
    if saved:
        restored = _restore_preserved(zero_dir, saved)
    if tmp_base and os.path.isdir(tmp_base):
        shutil.rmtree(tmp_base, ignore_errors=True)
    # 统计安装文件数（不含目录）
    count = 0
    for dirpath, _, files in os.walk(zero_dir):
        count += len(files)
    zlog('Zero 已安装到 {}（{} 个文件）'.format(zero_dir, count), 'INFO')
    if restored:
        zlog('重装保留自定义资产: {}'.format(', '.join(restored)), 'INFO')
    # 路径改写 + 引导词副本（便于发现）
    patched = patch_paths(zero_dir)
    bootstrap = os.path.join(zero_dir, 'spec', 'prompt', 'zero-bootstrap.md')
    top_bootstrap = os.path.join(target, 'zero-bootstrap.md')
    try:
        shutil.copy2(bootstrap, top_bootstrap)
    except OSError:
        top_bootstrap = bootstrap
    return {'zeroDir': zero_dir, 'copiedFiles': count, 'patchedFiles': patched,
            'preserved': restored, 'bootstrap': bootstrap, 'topBootstrap': top_bootstrap}


def verify_installed(zero_dir):
    """安装后自检：.zero/scripts 全部 .py 编译 + Skill 契约校验（含插件发现）。"""
    compile_errors = []
    scripts_dir = os.path.join(zero_dir, 'scripts')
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
                            os.path.join(zero_dir, 'skills')],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        try:
            payload = json.loads(r.stdout.strip().splitlines()[-1])
            skill_ok = bool(payload.get('ok'))
            data = payload.get('data') or {}
            skill_summary = 'total={}, failed={}'.format(data.get('total'), data.get('failed'))
        except Exception:  # noqa: BLE001
            skill_summary = '结果解析失败'
    return {'compileOk': not compile_errors, 'compileErrors': compile_errors,
            'skillCheck': skill_ok, 'skillSummary': skill_summary}


def uninstall(target):
    """卸载：删除 {target}/.zero 与 zero-bootstrap.md（须 --force 确认；.gitignore 条目保留）。"""
    removed = []
    zero_dir = os.path.join(target, '.zero')
    if os.path.isdir(zero_dir):
        shutil.rmtree(zero_dir)
        removed.append('.zero')
    bootstrap = os.path.join(target, 'zero-bootstrap.md')
    if os.path.isfile(bootstrap):
        os.remove(bootstrap)
        removed.append('zero-bootstrap.md')
    return removed


def main():
    """命令行入口：参数校验 → 安装/链接/卸载 → 自检 → 输出结果与下一步指引。"""
    ap = argparse.ArgumentParser(description='Zero 系统安装工具（生成项目 .zero 运行时）')
    ap.add_argument('--target', default='', help='目标目录（默认：当前目录）')
    ap.add_argument('--source', default='',
                    help='Zero 源：git 仓库 URL（网络安装）或本地仓库路径；默认 install.py 所在目录')
    ap.add_argument('--mode', default='local', choices=['local', 'link'],
                    help='local=完整安装 .zero（默认）；link=零拷贝引用本仓库')
    ap.add_argument('--force', action='store_true',
                    help='覆盖已存在安装（保留自定义资产）；--uninstall 的确认开关')
    ap.add_argument('--skip-gitignore', action='store_true', help='不修改目标 .gitignore')
    ap.add_argument('--uninstall', action='store_true', help='卸载（删除 .zero 与引导词，需 --force）')
    ap.add_argument('--run-dir', default='', help='Run 工作区（写日志）')
    args = ap.parse_args()

    # —— 源解析：默认本目录；--source 支持 git URL（网络安装）或本地仓库路径 ——
    global HERE
    clone_dir = None
    if args.source:
        if '://' in args.source or args.source.startswith('git@'):
            # 网络安装：git clone --depth 1 到临时目录作为源根
            if not shutil.which('git'):
                zresult(False, error='网络安装需要 git（环境中未找到）', exit_code=3)
            clone_dir = tempfile.mkdtemp(prefix='zero-src-')
            zlog('从网络克隆 Zero 源仓库: {}'.format(args.source), 'INFO', args.run_dir)
            r = subprocess.run(['git', 'clone', '--depth', '1', args.source, clone_dir],
                               capture_output=True, text=True, encoding='utf-8', errors='replace')
            if r.returncode != 0:
                zlog('克隆失败: {}'.format((r.stderr or '').strip()[:300]), 'ERROR', args.run_dir)
                zresult(False, error='克隆源仓库失败: {}'.format(args.source), exit_code=3)
            HERE = clone_dir
        elif os.path.isdir(args.source):
            # 本地源：直接指向给定仓库目录
            HERE = os.path.abspath(args.source)
        else:
            zresult(False, error='无效的 --source（须为 git URL 或存在的目录）: {}'.format(args.source), exit_code=2)
    elif not os.path.isdir(os.path.join(HERE, 'agents')):
        # 单文件下载运行且未指定源：本目录不是 Zero 仓库
        zresult(False, error='当前目录不是 Zero 仓库；网络安装请加 --source <git-url>', exit_code=3)

    try:
        target = os.path.abspath(args.target or os.getcwd())
        # 参数校验：目标必须存在、是目录、且不能是 Zero 仓库自身
        if not os.path.isdir(target):
            zlog('目标目录不存在: {}'.format(target), 'ERROR', args.run_dir)
            zresult(False, error='目标目录不存在: {}'.format(target), exit_code=2)
        if os.path.normcase(target) == os.path.normcase(HERE):
            zlog('目标不能是 Zero 仓库自身', 'ERROR', args.run_dir)
            zresult(False, error='目标不能是 Zero 仓库自身', exit_code=2)

        # —— 卸载分支（危险操作：必须 --force 显式确认）——
        if args.uninstall:
            if not args.force:
                zlog('卸载需要 --force 确认（将删除 {} 的 .zero 与引导词）'.format(target),
                             'ERROR', args.run_dir)
                zresult(False, error='卸载需要 --force 确认', exit_code=2)
            removed = uninstall(target)
            if not removed:
                zlog('未发现可卸载内容: {}'.format(target), 'WARN', args.run_dir)
                zresult(False, error='未发现可卸载内容（.zero / zero-bootstrap.md 均不存在）',
                                exit_code=1)
            zlog('已卸载: {}'.format(', '.join(removed)), 'INFO', args.run_dir)
            zresult(True, data={'uninstalled': removed, 'target': target,
                                        'note': '.gitignore 运行态条目已保留（无害，可手动清理）'},
                            exit_code=0)

        zlog('安装开始: mode={}, target={}'.format(args.mode, target), 'INFO', args.run_dir)

        if args.mode == 'local':
            # —— local 模式：生成 .zero 完整运行时 ——
            if os.path.isdir(os.path.join(target, '.zero')) and not args.force:
                zlog('目标已存在 .zero 目录（重装需 --force）', 'ERROR', args.run_dir)
                zresult(False, error='目标已存在 .zero 目录（重装需 --force，自定义资产会保留）',
                                exit_code=2)
            info = install_local(target)
            runs_dir, gi_note = ensure_runtime(target, args.skip_gitignore)
            verify = verify_installed(info['zeroDir'])
            ok = verify['compileOk'] and verify['skillCheck']
            zlog('安装自检: compileOk={}, skillCheck={} ({})'.format(
                verify['compileOk'], verify['skillCheck'], verify['skillSummary']),
                'INFO' if ok else 'ERROR', args.run_dir)
            next_steps = [
                '在 VS Code 打开目标项目，启动 Copilot Chat / Cline',
                '把 {} 的引导词粘贴到对话并附上任务描述'.format(info['topBootstrap']),
                '快速自测: python "{}" --queries "test" --workspace-root "{}"'.format(
                    os.path.join(info['zeroDir'], 'scripts', 'search', 'batch_search.py'), target),
                '自定义扩展放 .zero/agents/custom、.zero/skills/custom、.zero/plugins（重装保留）',
            ]
            zresult(ok,
                            data={'mode': 'local', 'target': target,
                                  'zeroDir': info['zeroDir'], 'copiedFiles': info['copiedFiles'],
                                  'patchedFiles': info['patchedFiles'], 'preserved': info['preserved'],
                                  'runsDir': runs_dir, 'gitignore': gi_note,
                                  'verify': verify, 'bootstrap': info['topBootstrap'],
                                  'nextSteps': next_steps},
                            error='' if ok else '安装完成但自检未全部通过',
                            exit_code=0 if ok else 1)
        else:
            # —— link 模式：引导词 + 运行态（脚本引用本仓库绝对路径）——
            bootstrap = os.path.join(target, 'zero-bootstrap.md')
            if os.path.isfile(bootstrap) and not args.force:
                zresult(False, error='引导词已存在: {}（--force 覆盖）'.format(bootstrap), exit_code=2)
            src = os.path.join(HERE, 'spec', 'prompt', 'zero-bootstrap.md')
            if not os.path.isfile(src):
                zresult(False, error='本仓库缺少引导词文件', exit_code=3)
            shutil.copy2(src, bootstrap)
            runs_dir, gi_note = ensure_runtime(target, args.skip_gitignore)
            zlog('link 模式完成: 引导词={}'.format(bootstrap), 'INFO', args.run_dir)
            next_steps = [
                '把 {} 的内容粘贴到 Copilot Chat / Cline 并附上任务描述'.format(bootstrap),
                '批量搜索示例: python "{}" --queries "test" --workspace-root "{}"'.format(
                    os.path.join(HERE, 'scripts', 'search', 'batch_search.py'), target),
                '知识库集中在本仓库沉淀，多项目共享',
            ]
            zresult(True, data={'mode': 'link', 'target': target, 'bootstrap': bootstrap,
                                        'runsDir': runs_dir, 'gitignore': gi_note,
                                        'zeroHome': HERE, 'nextSteps': next_steps}, exit_code=0)
    except Exception as e:  # noqa: BLE001
        zlog('安装失败: {}'.format(e), 'ERROR', args.run_dir)
        zresult(False, error=str(e), exit_code=1)
    finally:
        # 清理网络克隆的临时源目录
        if clone_dir and os.path.isdir(clone_dir):
            shutil.rmtree(clone_dir, ignore_errors=True)


if __name__ == '__main__':
    main()
