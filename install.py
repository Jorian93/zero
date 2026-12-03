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
import re
import json
import time
import shutil
import zipfile
import datetime
import tempfile
import argparse
import subprocess
import urllib.request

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


# —— 网络源获取（克隆重试 / 代理兜底 / zip 归档兜底）——
# 本地代理探测端口（常见：Clash 7890/7897，V2Ray 10809，SS 1080，Privoxy 8118）
PROXY_PORTS = (7890, 7897, 10809, 1080, 8118)


def detect_local_proxy():
    """探测本机常见代理端口；命中返回 http://127.0.0.1:{port}，未命中返回 None。"""
    import socket
    for port in PROXY_PORTS:
        try:
            with socket.create_connection(('127.0.0.1', port), timeout=0.4):
                return 'http://127.0.0.1:{}'.format(port)
        except OSError:
            continue
    return None


def git_clone_source(source, branch, proxy, run_dir=''):
    """git 克隆源仓库到临时目录（3 次重试 + 退避 + 可选代理）。

    返回 (克隆目录 or None, 最后错误)；失败时自行清理本次临时目录。
    """
    clone_dir = tempfile.mkdtemp(prefix='zero-src-')
    last_err = ''
    for attempt in (1, 2, 3):
        cmd = ['git']
        if proxy:
            cmd += ['-c', 'http.proxy={}'.format(proxy), '-c', 'https.proxy={}'.format(proxy)]
        cmd += ['clone', '--depth', '1', '--branch', branch, source, clone_dir]
        r = subprocess.run(cmd, capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        if r.returncode == 0:
            return clone_dir, None
        last_err = (r.stderr or '').strip()[:300]
        zlog('克隆失败（第 {} 次）: {}'.format(attempt, last_err), 'WARN', run_dir)
        if attempt < 3:
            time.sleep(2 * attempt)  # 退避 2s / 4s
    shutil.rmtree(clone_dir, ignore_errors=True)
    return None, last_err


def download_zip_source(source, branch, proxy, run_dir=''):
    """zip 归档兜底：直接下载仓库归档并解压为源根（无需 git）。

    仅支持 GitHub HTTPS 源（解析 owner/repo 拼 archive URL，可选走代理）。
    返回 (zip 父目录, 源根目录 or None, 错误)；源根为解压出的唯一顶层目录。
    """
    m = re.match(r'^https?://github\.com/([^/\s]+)/([^/\s]+?)(?:\.git)?/?$', source)
    if not m:
        return None, None, '非 GitHub HTTPS 源，跳过 zip 兜底: {}'.format(source)
    owner, repo = m.group(1), m.group(2)
    url = 'https://github.com/{}/{}/archive/refs/heads/{}.zip'.format(owner, repo, branch)
    zlog('尝试 zip 归档兜底下载: {}'.format(url), 'INFO', run_dir)
    try:
        if proxy:
            opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({'http': proxy, 'https': proxy}))
        else:
            opener = urllib.request.build_opener()
        req = urllib.request.Request(url, headers={'User-Agent': 'zero-installer'})
        data = opener.open(req, timeout=90).read()
        zip_dir = tempfile.mkdtemp(prefix='zero-zip-')
        zip_path = os.path.join(zip_dir, 'src.zip')
        with open(zip_path, 'wb') as f:
            f.write(data)
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(zip_dir)
        # 归档内应为唯一顶层目录（GitHub 命名 {repo}-{branch}；忽略 macOS 噪声目录）
        candidates = [d for d in os.listdir(zip_dir)
                      if os.path.isdir(os.path.join(zip_dir, d)) and not d.startswith('__')]
        root = os.path.join(zip_dir, candidates[0]) if len(candidates) == 1 else zip_dir
        return zip_dir, root, None
    except Exception as e:  # noqa: BLE001
        return None, None, str(e)[:300]


# —— IDE 自动识别接线（Copilot / Cline）——
# 管理区块标记：幂等写入（已存在则原位替换）、卸载时按标记清理
IDE_BLOCK_BEGIN = '<!-- zero:begin (Zero 安装器管理区块，勿手改；重装会原位替换) -->'
IDE_BLOCK_END = '<!-- zero:end -->'


def _zero_block(zroot):
    """生成注入 IDE 指令文件的 Zero 协议区块（zroot = 框架根：local 为 .zero，link 为绝对路径）。"""
    return '\n'.join([
        IDE_BLOCK_BEGIN,
        '# Zero 多 Agent 协作系统',
        '',
        '本项目已安装 Zero（运行时位于 `' + zroot + '/`）。当用户消息以 `[ZERO]` 开头、',
        '或明确要求使用 Zero / 多 Agent 流程时，按以下协议工作（普通小改动无需启用）：',
        '',
        '1. 读取 `' + zroot + '/agents/zero.md` 作为协调协议：任务分类 → 动态装配 Agent 队列 → 串行调度 → 100 分制质量门禁 → 知识沉淀。',
        '2. 运行态写入 `.zero/runs/{runId}/`，按 `' + zroot + '/spec/protocol.md` 维护 run.json（支持断点续跑）。',
        '3. 扮演队列中的 Agent：读取 `' + zroot + '/agents/` 下对应角色定义（含 `agents/custom/` 与 `plugins/*/agents/` 自定义 Agent）；技能编排依据 `' + zroot + '/skills/*.yaml`。',
        '4. 现实操作一律调用 `' + zroot + '/scripts/` 下的 Python 脚本（stdout 末行 JSON 为结果）：分析阶段先跑 `scripts/search/batch_search.py` 批量搜索；评分必须真实执行 `scripts/lib/score.py`，禁止口头打分。',
        '5. 安全约束：不修改端口/默认配置；push/删分支/发布须经用户确认；若 `.zero/runs/` 存在未完成 Run，先询问是否续跑。',
        '',
        '完整引导词：`' + zroot + '/spec/prompt/zero-bootstrap.md`',
        IDE_BLOCK_END,
    ])


def _chatmode_text(zroot):
    """生成 Copilot 自定义聊天模式定义（VS Code 1.101+，聊天模式下拉选 Zero / +Zero 进入）。"""
    return '\n'.join([
        '---',
        "description: 'Zero：多 Agent 协调模式（任务分类 → 动态 Agent 队列 → 100 分制质量门禁 → 知识沉淀）'",
        '---',
        '你是 Zero 协调器。读取 ' + zroot + '/agents/zero.md 并严格按其协议接管当前任务：',
        '',
        '- 分类与队列：评估分类（FEATURE/BUGFIX/REFACTOR/TEST/DOCS/OPS_GIT/OPS_DEPLOY/RESEARCH/GENERAL）与复杂度（S/M/L/XL），公布 Agent 队列与各阶段产出；',
        '- 调度：读取 ' + zroot + '/agents/{角色}.md 扮演角色（含 agents/custom/ 与 plugins/*/agents/ 自定义 Agent），按 ' + zroot + '/skills/{技能}.yaml 编排步骤；',
        '- 工具：经终端运行 ' + zroot + '/scripts/ 下的 Python 脚本（命名参数、末行 JSON 结果、退出码）；',
        '- 运行态：.zero/runs/{runId}/（按 ' + zroot + '/spec/protocol.md 维护 run.json）；',
        '- 质量门禁：真实执行 scripts/lib/score.py 打分（≥85 通过 / 70–84 修复复审 / <70 重工）；',
        '- 安全：不修改端口/默认配置；push/删分支/发布等危险操作先向用户确认。',
        '',
        '完整协议：' + zroot + '/spec/prompt/zero-bootstrap.md',
    ])


def _merge_block(path, block):
    """把管理区块合并进 Markdown 文件：已有标记区块则原位替换，否则追加。

    返回 created | replaced | appended。
    """
    if not os.path.isfile(path):
        os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
        with open(path, 'w', encoding='utf-8', newline='') as f:
            f.write(block + '\n')
        return 'created'
    with open(path, 'r', encoding='utf-8-sig') as f:
        text = f.read()
    b = text.find(IDE_BLOCK_BEGIN)
    e = text.find(IDE_BLOCK_END)
    if b != -1 and e > b:
        text = text[:b] + block + text[e + len(IDE_BLOCK_END):]
        action = 'replaced'
    else:
        text = text.rstrip('\n') + '\n\n' + block + '\n'
        action = 'appended'
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)
    return action


def _remove_block(path):
    """按标记从文件中移除 Zero 区块；移除后文件为空则删除文件。

    返回 removed-file | cleaned | untouched | absent。
    """
    if not os.path.isfile(path):
        return 'absent'
    with open(path, 'r', encoding='utf-8-sig') as f:
        text = f.read()
    b = text.find(IDE_BLOCK_BEGIN)
    e = text.find(IDE_BLOCK_END)
    if b == -1 or e == -1 or e < b:
        return 'untouched'
    text = (text[:b] + text[e + len(IDE_BLOCK_END):]).strip()
    if not text:
        os.remove(path)
        return 'removed-file'
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text + '\n')
    return 'cleaned'


def wire_ide(target, zroot, run_dir=''):
    """把 Zero 协议接入目标项目的 Copilot / Cline（幂等，可 --no-ide 跳过）。

    - Copilot：合并进 .github/copilot-instructions.md（每次会话自动加载）
    - Cline：.clinerules/ 目录存在则写 .clinerules/zero.md，否则合并进 .clinerules 文件
    - Copilot 聊天模式：写 .github/chatmodes/zero.chatmode.md（+Zero 一键进入）
    返回各接入点动作摘要 dict。
    """
    summary = {}
    block = _zero_block(zroot)
    summary['copilot'] = _merge_block(os.path.join(target, '.github', 'copilot-instructions.md'), block)
    cline_dir = os.path.join(target, '.clinerules')
    if os.path.isdir(cline_dir):
        with open(os.path.join(cline_dir, 'zero.md'), 'w', encoding='utf-8', newline='') as f:
            f.write(block + '\n')
        summary['cline'] = 'dir:.clinerules/zero.md'
    else:
        summary['cline'] = _merge_block(cline_dir, block)
    chatmode_dir = os.path.join(target, '.github', 'chatmodes')
    os.makedirs(chatmode_dir, exist_ok=True)
    with open(os.path.join(chatmode_dir, 'zero.chatmode.md'), 'w', encoding='utf-8', newline='') as f:
        f.write(_chatmode_text(zroot) + '\n')
    summary['chatmode'] = '.github/chatmodes/zero.chatmode.md'
    zlog('IDE 接线完成: Copilot={} Cline={} 聊天模式=zero.chatmode.md'.format(
        summary['copilot'], summary['cline']), 'INFO', run_dir)
    return summary


def unwire_ide(target):
    """卸载时清理 IDE 接线：按标记移除区块 / 删除 Zero 专属文件（其他内容不动）。"""
    summary = {}
    summary['copilot'] = _remove_block(os.path.join(target, '.github', 'copilot-instructions.md'))
    cline_md = os.path.join(target, '.clinerules', 'zero.md')
    if os.path.isfile(cline_md):
        os.remove(cline_md)
        summary['cline'] = 'removed:.clinerules/zero.md'
    else:
        summary['cline'] = _remove_block(os.path.join(target, '.clinerules'))
    chatmode = os.path.join(target, '.github', 'chatmodes', 'zero.chatmode.md')
    if os.path.isfile(chatmode):
        os.remove(chatmode)
        summary['chatmode'] = 'removed'
    else:
        summary['chatmode'] = 'absent'
    return summary


def main():
    """命令行入口：参数校验 → 安装/链接/卸载 → 自检 → 输出结果与下一步指引。"""
    ap = argparse.ArgumentParser(description='Zero 系统安装工具（生成项目 .zero 运行时）')
    ap.add_argument('--target', default='', help='目标目录（默认：当前目录）')
    ap.add_argument('--source', default='',
                    help='Zero 源：git 仓库 URL（网络安装）或本地仓库路径；默认 install.py 所在目录')
    ap.add_argument('--branch', default='main', help='源仓库分支（默认 main）')
    ap.add_argument('--proxy', default='',
                    help='网络代理，如 http://127.0.0.1:7890；auto=启动时探测本地代理；'
                         '默认留空时：直连失败会自动探测本地代理兜底重试')
    ap.add_argument('--mode', default='local', choices=['local', 'link'],
                    help='local=完整安装 .zero（默认）；link=零拷贝引用本仓库')
    ap.add_argument('--force', action='store_true',
                    help='覆盖已存在安装（保留自定义资产）；--uninstall 的确认开关')
    ap.add_argument('--skip-gitignore', action='store_true', help='不修改目标 .gitignore')
    ap.add_argument('--no-ide', action='store_true',
                    help='不接入 IDE 自动识别（默认写入 copilot-instructions.md / .clinerules / 聊天模式）')
    ap.add_argument('--uninstall', action='store_true', help='卸载（删除 .zero 与引导词，需 --force）')
    ap.add_argument('--run-dir', default='', help='Run 工作区（写日志）')
    args = ap.parse_args()

    # —— 源解析：默认本目录；--source 支持 git URL（网络安装）或本地仓库路径 ——
    # 网络获取链：git 克隆（3 次重试）→ 直连失败时自动探测本地代理再试 → zip 归档兜底（无需 git）
    global HERE
    temp_src_dirs = []   # 网络源临时目录（finally 统一清理）
    if args.source:
        if '://' in args.source or args.source.startswith('git@'):
            proxy = args.proxy
            if proxy == 'auto':
                proxy = detect_local_proxy()
                zlog('代理探测: {}'.format(proxy or '未发现本地代理'), 'INFO', args.run_dir)
            src_root, err = git_clone_source(args.source, args.branch, proxy, args.run_dir)
            if src_root is None and not proxy:
                # 未指定代理且直连失败：自动探测本地代理后重试一轮
                detected = detect_local_proxy()
                if detected:
                    zlog('直连失败，改用本地代理重试: {}'.format(detected), 'INFO', args.run_dir)
                    src_root, err = git_clone_source(args.source, args.branch, detected, args.run_dir)
                    if src_root:
                        proxy = detected
            if src_root is not None:
                temp_src_dirs.append(src_root)
                HERE = src_root
            else:
                # zip 归档兜底（无需 git；沿用可用代理）
                zip_dir, zip_root, zerr = download_zip_source(args.source, args.branch, proxy, args.run_dir)
                if zip_root:
                    temp_src_dirs.append(zip_dir)
                    HERE = zip_root
                    zlog('zip 归档兜底成功，源根: {}'.format(zip_root), 'INFO', args.run_dir)
                else:
                    zlog('zip 兜底失败: {}'.format(zerr), 'ERROR', args.run_dir)
                    zresult(False, error='获取源仓库失败（git: {} | zip: {}）'.format(err, zerr), exit_code=3)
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
            ide = unwire_ide(target)  # 清理 IDE 接线（按标记移除，不动用户自有内容）
            zlog('IDE 接线清理: {}'.format(ide), 'INFO', args.run_dir)
            if not removed:
                zlog('未发现可卸载内容: {}'.format(target), 'WARN', args.run_dir)
                zresult(False, error='未发现可卸载内容（.zero / zero-bootstrap.md 均不存在）',
                                exit_code=1)
            zlog('已卸载: {}'.format(', '.join(removed)), 'INFO', args.run_dir)
            zresult(True, data={'uninstalled': removed, 'target': target, 'ide': ide,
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
            # IDE 自动识别接线（Copilot / Cline / 聊天模式；--no-ide 可跳过）
            ide = {} if args.no_ide else wire_ide(target, '.zero', args.run_dir)
            next_steps = [
                'Copilot Chat 已自动识别：直接对话即可（消息加 [ZERO] 前缀更稳），或在聊天模式下拉选 Zero（+Zero）',
                'Cline 已自动识别：协议已写入 .clinerules，直接描述任务即可',
                '手动引导（备用）：粘贴 {} 的内容并附上任务描述'.format(info['topBootstrap']),
                '快速自测: python "{}" --queries "test" --workspace-root "{}"'.format(
                    os.path.join(info['zeroDir'], 'scripts', 'search', 'batch_search.py'), target),
                '自定义扩展放 .zero/agents/custom、.zero/skills/custom、.zero/plugins（重装保留）',
            ]
            zresult(ok,
                            data={'mode': 'local', 'target': target,
                                  'zeroDir': info['zeroDir'], 'copiedFiles': info['copiedFiles'],
                                  'patchedFiles': info['patchedFiles'], 'preserved': info['preserved'],
                                  'runsDir': runs_dir, 'gitignore': gi_note, 'ide': ide,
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
            # IDE 自动识别接线（link 模式：指令引用 Zero 主仓库绝对路径）
            ide = {} if args.no_ide else wire_ide(target, HERE, args.run_dir)
            zlog('link 模式完成: 引导词={}'.format(bootstrap), 'INFO', args.run_dir)
            next_steps = [
                'Copilot / Cline 已自动识别（协议引用主仓库绝对路径），直接描述任务即可',
                '备用引导：把 {} 的内容粘贴到 Copilot Chat / Cline'.format(bootstrap),
                '批量搜索示例: python "{}" --queries "test" --workspace-root "{}"'.format(
                    os.path.join(HERE, 'scripts', 'search', 'batch_search.py'), target),
                '知识库集中在本仓库沉淀，多项目共享',
            ]
            zresult(True, data={'mode': 'link', 'target': target, 'bootstrap': bootstrap,
                                        'runsDir': runs_dir, 'gitignore': gi_note, 'ide': ide,
                                        'zeroHome': HERE, 'nextSteps': next_steps}, exit_code=0)
    except Exception as e:  # noqa: BLE001
        zlog('安装失败: {}'.format(e), 'ERROR', args.run_dir)
        zresult(False, error=str(e), exit_code=1)
    finally:
        # 清理网络克隆/解压产生的临时源目录
        for d in temp_src_dirs:
            if d and os.path.isdir(d):
                shutil.rmtree(d, ignore_errors=True)


if __name__ == '__main__':
    main()
