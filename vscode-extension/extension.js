'use strict';
/**
 * Zero — 多 Agent 任务系统 VS Code 扩展（交互入口）
 * 职责：.zero 运行时安装/更新/校验、常见 LLM API 设置、任务运行面板、IDE 自动识别接线。
 * 纯 JavaScript、零 npm 依赖（仅用 node 内置模块 + vscode API）。
 */
const vscode = require('vscode');
const https = require('https');
const http = require('http');
const fs = require('fs');
const path = require('path');
const os = require('os');
const { exec } = require('child_process');

/**
 * 服务商预设注册表（均为 OpenAI 兼容 chat/completions 接口）。
 * 字段：label 显示名 / baseUrl 端点 / apiKeyUrl 取 Key 控制台 / models 可选模型（首个为默认）/
 *       temperature、maxTokens 推荐参数 / local=true 本地服务免 Key / note 备注。
 * 说明：端点与模型名可能随供应商迭代变化，如遇失效可用 provider=custom 自填；也可在设置面板覆盖任意字段。
 */
const PROVIDERS = {
    deepseek: {
        label: 'DeepSeek（深度求索）', baseUrl: 'https://api.deepseek.com/v1',
        apiKeyUrl: 'https://platform.deepseek.com/api_keys',
        models: ['deepseek-chat', 'deepseek-reasoner'], defaultModel: 'deepseek-chat',
        temperature: 0.2, maxTokens: 4096, note: '性价比高，reasoner 为推理模型'
    },
    moonshot: {
        label: 'Moonshot（Kimi）', baseUrl: 'https://api.moonshot.cn/v1',
        apiKeyUrl: 'https://platform.moonshot.cn/console/api-keys',
        models: ['kimi-k2-0905-preview', 'moonshot-v1-32k', 'moonshot-v1-8k', 'moonshot-v1-128k'], defaultModel: 'moonshot-v1-32k',
        temperature: 0.3, maxTokens: 4096
    },
    qwen: {
        label: '通义千问（阿里云百炼）', baseUrl: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
        apiKeyUrl: 'https://bailian.console.aliyun.com/',
        models: ['qwen-plus', 'qwen-max', 'qwen-turbo', 'qwen-long', 'qwen3-coder-plus'], defaultModel: 'qwen-plus',
        temperature: 0.2, maxTokens: 4096, note: 'DashScope OpenAI 兼容模式'
    },
    zhipu: {
        label: '智谱 GLM（BigModel）', baseUrl: 'https://open.bigmodel.cn/api/paas/v4',
        apiKeyUrl: 'https://open.bigmodel.cn/usercenter/proj-mgmt/apikeys',
        models: ['glm-4.5', 'glm-4.5-air', 'glm-4-plus', 'glm-4-flash', 'glm-4-air'], defaultModel: 'glm-4-flash',
        temperature: 0.2, maxTokens: 4096, note: 'glm-4-flash 为免费档'
    },
    siliconflow: {
        label: '硅基流动（聚合）', baseUrl: 'https://api.siliconflow.cn/v1',
        apiKeyUrl: 'https://cloud.siliconflow.cn/account/ak',
        models: ['deepseek-ai/DeepSeek-V3', 'Qwen/Qwen2.5-72B-Instruct', 'Qwen/Qwen2.5-7B-Instruct', 'deepseek-ai/DeepSeek-R1'], defaultModel: 'deepseek-ai/DeepSeek-V3',
        temperature: 0.2, maxTokens: 4096
    },
    doubao: {
        label: '豆包（火山方舟）', baseUrl: 'https://ark.cn-beijing.volces.com/api/v3',
        apiKeyUrl: 'https://console.volcengine.com/ark',
        models: ['doubao-seed-1-6-250615', 'doubao-1-5-pro-32k-250115', 'doubao-1-5-lite-32k-250115'], defaultModel: 'doubao-seed-1-6-250615',
        temperature: 0.2, maxTokens: 4096, note: '模型名以方舟控制台开通的推理接入点为准'
    },
    hunyuan: {
        label: '腾讯混元', baseUrl: 'https://api.hunyuan.cloud.tencent.com/v1',
        apiKeyUrl: 'https://console.cloud.tencent.com/hunyuan/api-key',
        models: ['hunyuan-turbos-latest', 'hunyuan-pro', 'hunyuan-standard', 'hunyuan-lite'], defaultModel: 'hunyuan-turbos-latest',
        temperature: 0.2, maxTokens: 4096
    },
    qianfan: {
        label: '百度千帆（文心）', baseUrl: 'https://qianfan.baidubce.com/v2',
        apiKeyUrl: 'https://console.bce.baidu.com/iam/#/iam/apikey/list',
        models: ['ernie-4.5-turbo-128k', 'ernie-4.5-turbo-32k', 'ernie-speed-128k'], defaultModel: 'ernie-4.5-turbo-128k',
        temperature: 0.2, maxTokens: 4096
    },
    yi: {
        label: '零一万物（ Yi）', baseUrl: 'https://api.lingyiwanwu.com/v1',
        apiKeyUrl: 'https://platform.lingyiwanwu.com/apikeys',
        models: ['yi-lightning', 'yi-large', 'yi-medium'], defaultModel: 'yi-lightning',
        temperature: 0.2, maxTokens: 4096
    },
    minimax: {
        label: 'MiniMax', baseUrl: 'https://api.minimaxi.com/v1',
        apiKeyUrl: 'https://platform.minimaxi.com/user-center/basic-information/interface-key',
        models: ['MiniMax-M1', 'MiniMax-Text-01', 'abab6.5s-chat'], defaultModel: 'MiniMax-M1',
        temperature: 0.2, maxTokens: 4096, note: '使用 OpenAI 兼容的文本接口'
    },
    gemini: {
        label: 'Google Gemini（OpenAI 兼容）', baseUrl: 'https://generativelanguage.googleapis.com/v1beta/openai',
        apiKeyUrl: 'https://aistudio.google.com/apikey',
        models: ['gemini-2.5-flash', 'gemini-2.5-pro', 'gemini-2.0-flash'], defaultModel: 'gemini-2.5-flash',
        temperature: 0.2, maxTokens: 4096, note: 'Google 官方 OpenAI 兼容端点'
    },
    openai: {
        label: 'OpenAI', baseUrl: 'https://api.openai.com/v1',
        apiKeyUrl: 'https://platform.openai.com/api-keys',
        models: ['gpt-4o-mini', 'gpt-4o', 'gpt-4.1-mini', 'gpt-4.1', 'o4-mini'], defaultModel: 'gpt-4o-mini',
        temperature: 0.2, maxTokens: 4096
    },
    xai: {
        label: 'xAI（Grok）', baseUrl: 'https://api.x.ai/v1',
        apiKeyUrl: 'https://console.x.ai',
        models: ['grok-3-mini', 'grok-3', 'grok-4'], defaultModel: 'grok-3-mini',
        temperature: 0.2, maxTokens: 4096
    },
    openrouter: {
        label: 'OpenRouter（聚合）', baseUrl: 'https://openrouter.ai/api/v1',
        apiKeyUrl: 'https://openrouter.ai/keys',
        models: ['openai/gpt-4o-mini', 'deepseek/deepseek-chat', 'qwen/qwen-2.5-72b-instruct', 'anthropic/claude-3.5-sonnet'], defaultModel: 'openai/gpt-4o-mini',
        temperature: 0.2, maxTokens: 4096
    },
    ollama: {
        label: 'Ollama（本地）', baseUrl: 'http://127.0.0.1:11434/v1',
        apiKeyUrl: '',
        models: ['qwen2.5:7b', 'qwen2.5:14b', 'deepseek-r1:7b', 'llama3.1:8b', 'glm4:9b'], defaultModel: 'qwen2.5:7b',
        temperature: 0.2, maxTokens: 4096, local: true, note: '本地免 Key；模型名取决于 ollama pull 过的模型'
    },
    custom: {
        label: '自定义（OpenAI 兼容）', baseUrl: '',
        apiKeyUrl: '',
        models: [], defaultModel: '',
        temperature: 0.2, maxTokens: 4096, note: '任意 OpenAI 兼容端点，baseUrl 与模型必填'
    }
};

/** .zero 运行时包含的目录 */
const RUNTIME_DIRS = ['agents', 'skills', 'scripts', 'hooks', 'plugins', 'knowledge', 'spec'];
/** 重装时保留的自定义资产（相对 .zero 根） */
const PRESERVE_TREES = ['agents/custom', 'skills/custom', 'hooks/custom', 'plugins', 'knowledge'];
const PRESERVE_FILES = ['skills/index.json'];
/** IDE 指令文件管理区块标记（与 install.py 保持一致） */
const BLOCK_BEGIN = '<!-- zero:begin (Zero 安装器管理区块，勿手改；重装会原位替换) -->';
const BLOCK_END = '<!-- zero:end -->';
const SECRET_KEY = 'zero.llm.apiKey';

let outChannel = null;
let secrets = null;
let extContext = null;
let chatApproverFn = null;          // 对话视图内联审批器（设置后命令审批卡片呈现在 Zero 对话区）
const pendingApprovals = new Map(); // 待决审批：id → resolve(decision)

/** 探测本机常见代理端口（Clash 7890/7897，V2Ray 10809，SS 1080，Privoxy 8118） */
const PROXY_PORTS = [7890, 7897, 10809, 1080, 8118];
async function detectLocalProxy() {
    const net = require('net');
    for (const port of PROXY_PORTS) {
        const ok = await new Promise((resolve) => {
            const s = new net.Socket();
            const done = (v) => { s.destroy(); resolve(v); };
            s.setTimeout(500, () => done(false));
            s.once('connect', () => done(true));
            s.once('error', () => done(false));
            s.connect(port, '127.0.0.1');
        });
        if (ok) { return 'http://127.0.0.1:' + port; }
    }
    return null;
}

/** 扩展内置运行时快照根目录（随 .vsix 分发，离线安装首选） */
function bundledRoot() {
    try {
        if (!extContext) { return null; }
        const p = extContext.asAbsolutePath('runtime');
        return fs.existsSync(path.join(p, 'agents')) ? p : null;
    } catch (e) { return null; }
}

/** 输出日志到 Zero 输出通道 */
function log(msg, level = 'INFO') {
    const line = `[${new Date().toISOString()}] [${level}] ${msg}`;
    if (!outChannel) { outChannel = vscode.window.createOutputChannel('Zero'); }
    outChannel.appendLine(line);
    if (level === 'ERROR') { console.error(line); }
}

/** 读取 Zero 配置项 */
function cfg(section) {
    return vscode.workspace.getConfiguration('zero').get(section);
}

/** 获取 API Key（SecretStorage 加密存储） */
async function getApiKey() {
    return secrets ? (await secrets.get(SECRET_KEY)) || '' : '';
}

/** exec 包装：shell 执行命令，返回 {code, out}（输出截断） */
function execShell(cmd, cwd, timeoutMs = 180000) {
    return new Promise((resolve) => {
        exec(cmd, { cwd: cwd || os.tmpdir(), windowsHide: true, timeout: timeoutMs, maxBuffer: 8 * 1024 * 1024 },
            (err, stdout, stderr) => {
                const out = ((stdout || '') + (stderr || '')).trim();
                resolve({ code: err && err.code !== undefined ? err.code : (err ? 1 : 0), out: out.length > 8000 ? out.slice(0, 8000) + '...(截断)' : out });
            });
    });
}

/** 递归删除目录（容错） */
function rmRf(p) {
    try { fs.rmSync(p, { recursive: true, force: true }); } catch (e) { /* 忽略 */ }
}

/** 递归拷贝目录（ignore 过滤函数：返回 true 表示跳过） */
function copyTree(src, dst, ignore) {
    fs.mkdirSync(dst, { recursive: true });
    for (const name of fs.readdirSync(src)) {
        if (ignore && ignore(name, src)) { continue; }
        const s = path.join(src, name);
        const d = path.join(dst, name);
        if (fs.statSync(s).isDirectory()) { copyTree(s, d, ignore); }
        else { fs.copyFileSync(s, d); }
    }
}

/** 确保目录存在 */
function ensureDir(p) { fs.mkdirSync(p, { recursive: true }); }

/** 读 JSON 文件（容错返回 null） */
function readJson(p) {
    try { return JSON.parse(fs.readFileSync(p, 'utf-8')); } catch (e) { return null; }
}

/** 写 UTF-8 文本（统一 CRLF） */
function writeText(p, text) {
    ensureDir(path.dirname(p));
    fs.writeFileSync(p, String(text).replace(/\r\n/g, '\n').replace(/\n/g, '\r\n'), 'utf-8');
}

/** 解析 LLM 连接参数：供应商预设（端点/默认模型/推荐参数）+ 用户覆盖。

    覆盖规则：baseUrl/model 留空 → 用预设；temperature/maxTokens 设为 -1 或未设 → 用预设推荐值。
*/
function resolveLlm() {
    const provider = cfg('llm.provider') || 'deepseek';
    const preset = PROVIDERS[provider] || PROVIDERS.custom;
    const baseUrl = (cfg('llm.baseUrl') || preset.baseUrl || '').replace(/\/+$/, '');
    const model = cfg('llm.model') || preset.defaultModel || '';
    const t = cfg('llm.temperature');
    const mt = cfg('llm.maxTokens');
    return {
        provider, preset, baseUrl, model,
        temperature: (typeof t === 'number' && t >= 0) ? t : preset.temperature,
        maxTokens: (typeof mt === 'number' && mt > 0) ? mt : preset.maxTokens
    };
}

/** node http(s) JSON POST：返回 {status, json}（超时 120s；失败时 status=0） */
function httpPostJson(url, headers, bodyObj, timeoutMs = 120000) {
    return new Promise((resolve) => {
        let u;
        try { u = new URL(url); } catch (e) { return resolve({ status: 0, json: { error: 'URL 无效: ' + url } }); }
        const lib = u.protocol === 'http:' ? http : https;
        const payload = JSON.stringify(bodyObj);
        const req = lib.request({
            hostname: u.hostname, port: u.port || (u.protocol === 'http:' ? 80 : 443),
            path: u.pathname + u.search, method: 'POST',
            headers: Object.assign({ 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(payload) }, headers),
            timeout: timeoutMs
        }, (res) => {
            let data = '';
            res.on('data', (c) => { data += c; });
            res.on('end', () => {
                let json = null;
                try { json = JSON.parse(data); } catch (e) { json = { raw: String(data).slice(0, 500) }; }
                resolve({ status: res.statusCode, json });
            });
        });
        req.on('timeout', () => { req.destroy(new Error('请求超时')); });
        req.on('error', (e) => resolve({ status: 0, json: { error: String(e.message || e) } }));
        req.write(payload);
        req.end();
    });
}

/** 调用 LLM chat/completions，返回助手文本（失败抛错，含状态码与摘要） */
async function chatComplete(messages, maxTokensOverride) {
    const llm = resolveLlm();
    if (!llm.baseUrl || !llm.model) {
        throw new Error('LLM 未配置完整（baseUrl/model 为空）：请打开 Zero 设置面板填写');
    }
    const key = await getApiKey();
    const headers = { 'User-Agent': 'zero-vscode' };
    if (key) { headers['Authorization'] = 'Bearer ' + key; }
    const r = await httpPostJson(llm.baseUrl + '/chat/completions', headers, {
        model: llm.model,
        messages,
        temperature: llm.temperature,
        max_tokens: maxTokensOverride || llm.maxTokens
    });
    if (r.status !== 200) {
        const detail = JSON.stringify(r.json).slice(0, 400);
        throw new Error(`LLM HTTP ${r.status}: ${detail}`);
    }
    const choice = r.json && r.json.choices && r.json.choices[0];
    const text = choice && choice.message && choice.message.content;
    if (typeof text !== 'string') { throw new Error('LLM 响应缺少 choices[0].message.content'); }
    return text;
}

/** 弹出 API Key 输入框并存入加密存储（命令与聊天视图共用） */
async function promptApiKey() {
    const key = await vscode.window.showInputBox({
        prompt: '输入 LLM API Key（存入加密存储，不落盘明文）', password: true, ignoreFocusOut: true
    });
    if (key && key.trim()) {
        await secrets.store(SECRET_KEY, key.trim());
        vscode.window.showInformationMessage('Zero：API Key 已保存 ✅');
        return true;
    }
    return false;
}

/** 判断 LLM 是否具备调用条件（本地端点无需 Key；云端需 Key + baseUrl/model） */
async function llmReady() {
    const llm = resolveLlm();
    if (!llm.baseUrl || !llm.model) {
        return { ok: false, reason: 'baseUrl/model 未配置（请打开设置面板选择服务商或填写）' };
    }
    const local = !!(llm.preset && llm.preset.local) || /^https?:\/\/(127\.0\.0\.1|localhost)/i.test(llm.baseUrl);
    if (!local && !(await getApiKey())) {
        return { ok: false, reason: '尚未设置 API Key' };
    }
    return { ok: true };
}

/** 测试 LLM 连接：发送极小请求验证连通与鉴权 */
async function testLlm() {
    const llm = resolveLlm();
    const key = await getApiKey();
    if (!key && llm.provider !== 'ollama' && llm.provider !== 'custom') {
        vscode.window.showWarningMessage('尚未设置 API Key：请执行命令「Zero: 设置 API Key」');
        return false;
    }
    const text = await chatComplete([{ role: 'user', content: '回复两个字：正常' }], 16);
    vscode.window.showInformationMessage(`Zero LLM 连接成功（${llm.provider} / ${llm.model}）：${String(text).trim().slice(0, 40)}`);
    return true;
}

/** 获取 Zero 源根目录：localSource → 扩展内置快照（离线）→ GitHub（git 克隆重试/代理自动探测 → zip 下载）。

    返回 { root, via, tmp }；tmp 非 null 时调用方在复制完成后应 rmRf(tmp)。
*/
async function fetchSource() {
    // 0) 本地源优先（开发调试 / 离线安装）
    const local = cfg('install.localSource');
    if (local && fs.existsSync(path.join(local, 'agents'))) {
        log('使用本地源: ' + local);
        return { root: local, via: 'local', tmp: null };
    }
    // 0.5) 扩展内置运行时快照（随 .vsix 分发；zero.install.source=github 可强制走网络更新）
    const bundled = bundledRoot();
    if (bundled && cfg('install.source') !== 'github') {
        log('使用扩展内置运行时快照: ' + bundled);
        return { root: bundled, via: 'bundled', tmp: null };
    }
    const sourceUrl = cfg('install.sourceUrl') || 'https://github.com/Jorian93/zero';
    const branch = cfg('install.branch') || 'main';
    let proxy = cfg('install.proxy') || '';
    if (proxy === 'auto') { proxy = await detectLocalProxy(); log('代理探测: ' + (proxy || '未发现本地代理'), 'WARN'); }
    const tmp = path.join(os.tmpdir(), 'zero-src-' + Date.now());
    ensureDir(tmp);
    const errors = [];
    // 1) git 克隆（2 次尝试；直连失败自动探测本地代理重试）
    for (let attempt = 1; attempt <= 2; attempt++) {
        const p = attempt === 2 && !proxy ? (await detectLocalProxy()) : proxy;
        const proxyArgs = p ? `-c http.proxy=${p} -c https.proxy=${p}` : '';
        const r = await execShell(`git ${proxyArgs} clone --depth 1 --branch ${branch} ${sourceUrl} "${path.join(tmp, 'repo')}"`, tmp, 300000);
        if (r.code === 0 && fs.existsSync(path.join(tmp, 'repo', 'agents'))) {
            log('源获取方式: git clone（' + (p || '直连') + '）');
            return { root: path.join(tmp, 'repo'), via: 'git', tmp };
        }
        errors.push(`git#${attempt}(${p || '直连'}): ${r.out.slice(0, 100)}`);
        if (attempt === 1 && !p) { const d = await detectLocalProxy(); if (d) { proxy = d; log('直连失败，改用本地代理重试: ' + d, 'WARN'); } }
    }
    // 2) zip 归档（PowerShell；关闭进度条提速；下载产物校验，避免误导性报错）
    const zipUrl = `${sourceUrl}/archive/refs/heads/${branch}.zip`;
    const zipPath = path.join(tmp, 'src.zip');
    const proxyArg = proxy ? ` -Proxy ${proxy}` : '';
    const dl = await execShell(
        `powershell -NoProfile -Command "$ProgressPreference='SilentlyContinue'; Invoke-WebRequest '${zipUrl}' -OutFile '${zipPath}'${proxyArg} -UseBasicParsing"`,
        tmp, 300000);
    const zipOk = dl.code === 0 && fs.existsSync(zipPath) && fs.statSync(zipPath).size > 1000;
    if (!zipOk) {
        errors.push(`zip下载: ${(dl.out || '产物缺失').slice(0, 100)}`);
    } else {
        const up = await execShell(
            `powershell -NoProfile -Command "Expand-Archive -Path '${zipPath}' -DestinationPath '${tmp}' -Force"`,
            tmp, 180000);
        const inner = path.join(tmp, 'zero-' + branch);
        if (up.code === 0 && fs.existsSync(path.join(inner, 'agents'))) {
            log('源获取方式: zip 归档');
            return { root: inner, via: 'zip', tmp };
        }
        errors.push(`zip解压: ${(up.out || '').slice(0, 100)}`);
    }
    rmRf(tmp);
    throw new Error('获取源失败。尝试记录：' + errors.join(' | ') +
        '。建议：设置 zero.install.proxy（如 http://127.0.0.1:7890）、zero.install.localSource（本地 Zero 仓库），或重装带内置快照的扩展。');
}

/** 安装/更新 .zero 到工作区（--force 语义由调用方把关；保留自定义资产） */
function installLocal(target, srcRoot, mode) {
    const zeroDir = path.join(target, '.zero');
    const saved = [];
    if (fs.existsSync(zeroDir)) {
        // 暂存自定义资产
        for (const rel of PRESERVE_TREES) {
            const src = path.join(zero_dir_safe(zeroDir, rel));
            if (fs.existsSync(src)) {
                const dst = path.join(zero_dir_safe(tmpBase(target), rel));
                ensureDir(path.dirname(dst));
                fs.renameSync(src, dst);
                saved.push([dst, rel]);
            }
        }
        for (const rel of PRESERVE_FILES) {
            const src = path.join(zero_dir_safe(zeroDir, rel));
            if (fs.existsSync(src)) {
                const dst = path.join(zero_dir_safe(tmpBase(target), rel));
                ensureDir(path.dirname(dst));
                fs.renameSync(src, dst);
                saved.push([dst, rel]);
            }
        }
        rmRf(zero_dir_safe(zeroDir, '.'));
    }
    ensureDir(zeroDir);
    // 复制运行时目录
    for (const d of RUNTIME_DIRS) {
        const src = path.join(srcRoot, d);
        if (fs.existsSync(src)) { copyTree(src, path.join(zeroDir, d), (n, dir) => ignoreNames(n)); }
    }
    if (fs.existsSync(path.join(srcRoot, 'README.md'))) {
        fs.copyFileSync(path.join(srcRoot, 'README.md'), path.join(zeroDir, 'README.md'));
    }
    // 恢复自定义资产（覆盖同名新拷贝）
    const restored = [];
    for (const [tmpPath, rel] of saved) {
        const dst = path.join(zero_dir_safe(zeroDir, rel));
        ensureDir(path.dirname(dst));
        if (fs.existsSync(dst)) { rmRf(dst); }
        fs.renameSync(tmpPath, dst);
        restored.push(rel);
    }
    rmRf(tmpBase(target));
    // 路径改写（引导词/README 中源根路径 → .zero）
    const patched = [];
    for (const rel of ['spec/prompt/zero-bootstrap.md', 'README.md']) {
        const p = path.join(zeroDir, ...rel.split('/'));
        if (fs.existsSync(p)) {
            const text = fs.readFileSync(p, 'utf-8');
            if (text.includes(srcRoot)) {
                writeText(p, text.split(srcRoot).join(zeroDir));
                patched.push(rel);
            }
        }
    }
    // 引导词副本置于项目根（便于发现）
    const bootstrapSrc = path.join(zeroDir, 'spec', 'prompt', 'zero-bootstrap.md');
    const topBootstrap = path.join(target, 'zero-bootstrap.md');
    if (fs.existsSync(bootstrapSrc)) { fs.copyFileSync(bootstrapSrc, topBootstrap); }
    return { zeroDir, copiedFiles: countFiles(zeroDir), patched, restored, topBootstrap };
}

// 辅助：拼接 .zero 内相对路径
function zero_dir_safe(zeroDir, rel) { return path.join(zeroDir, ...rel.split('/')); }
// 辅助：暂存根目录
function tmpBase(target) { return path.join(os.tmpdir(), 'zero-vsc-' + path.basename(target)); }
// 辅助：忽略名集合
function ignoreNames(n) {
    return ['.git', '.zero', '__pycache__', '.vscode', '.idea'].includes(n)
        || n.endsWith('.pyc') || n.endsWith('.log') || n === '.probe.txt';
}
// 辅助：统计文件数
function countFiles(root) {
    let n = 0;
    const walk = (d) => { for (const f of fs.readdirSync(d)) { const p = path.join(d, f); if (fs.statSync(p).isDirectory()) { walk(p); } else { n++; } } };
    walk(root);
    return n;
}

/** 生成 IDE 管理区块（zroot = 框架根：local 为 .zero） */
function zeroBlock(zroot) {
    const z = zroot.replace(/\\/g, '/');
    return [
        BLOCK_BEGIN,
        '# Zero 多 Agent 协作系统',
        '',
        '本项目已安装 Zero（运行时位于 `' + z + '/`）。当用户消息以 `[ZERO]` 开头、或明确要求使用 Zero / 多 Agent 流程时，按以下协议工作（普通小改动无需启用）：',
        '',
        '1. 读取 `' + z + '/agents/zero.md` 作为协调协议：任务分类 → 动态装配 Agent 队列 → 串行调度 → 100 分制质量门禁 → 知识沉淀。',
        '2. 运行态写入 `.zero/runs/{runId}/`，按 `' + z + '/spec/protocol.md` 维护 run.json（支持断点续跑）。',
        '3. 扮演队列中的 Agent：读取 `' + z + '/agents/` 下对应角色定义（含 `agents/custom/` 与 `plugins/*/agents/` 自定义 Agent）；技能编排依据 `' + z + '/skills/*.yaml`。',
        '4. 现实操作一律调用 `' + z + '/scripts/` 下的 Python 脚本（stdout 末行 JSON 为结果）：分析阶段先跑 `scripts/search/batch_search.py`；评分必须真实执行 `scripts/lib/score.py`，禁止口头打分。',
        '5. 安全约束：不修改端口/默认配置；push/删分支/发布须经用户确认；未完成 Run 先询问是否续跑。',
        '',
        '完整引导词：`' + z + '/spec/prompt/zero-bootstrap.md`',
        BLOCK_END
    ].join('\n');
}

/** 生成 Copilot 聊天模式定义（VS Code 1.101+） */
function chatModeText(zroot) {
    const z = zroot.replace(/\\/g, '/');
    return [
        '---',
        "description: 'Zero：多 Agent 协调模式（任务分类 → 动态 Agent 队列 → 100 分制质量门禁 → 知识沉淀）'",
        '---',
        '你是 Zero 协调器。读取 ' + z + '/agents/zero.md 并严格按其协议接管当前任务。',
        '运行态写入 .zero/runs/{runId}/（run.json 按 ' + z + '/spec/protocol.md）。',
        '经终端运行 ' + z + '/scripts/ 下的 Python 脚本（stdout 末行 JSON 为结果）。',
        '评分真实执行 scripts/lib/score.py；安全约束：不改端口/默认配置，危险操作先确认。',
        '完整协议：' + z + '/spec/prompt/zero-bootstrap.md'
    ].join('\n');
}

/** 合并管理区块进 Markdown：已有标记则原位替换，否则追加。返回 created|replaced|appended */
function mergeBlock(p, block) {
    if (!fs.existsSync(p)) {
        ensureDir(path.dirname(p));
        writeText(p, block + '\n');
        return 'created';
    }
    const text = fs.readFileSync(p, 'utf-8');
    const b = text.indexOf(BLOCK_BEGIN), e = text.indexOf(BLOCK_END);
    let out, action;
    if (b !== -1 && e > b) { out = text.slice(0, b) + block + text.slice(e + BLOCK_END.length); action = 'replaced'; }
    else { out = text.replace(/\s+$/, '') + '\n\n' + block + '\n'; action = 'appended'; }
    writeText(p, out);
    return action;
}

/** 按标记移除区块；文件变空则删除。返回 removed-file|cleaned|untouched|absent */
function removeBlock(p) {
    if (!fs.existsSync(p)) { return 'absent'; }
    const text = fs.readFileSync(p, 'utf-8');
    const b = text.indexOf(BLOCK_BEGIN), e = text.indexOf(BLOCK_END);
    if (b === -1 || e === -1 || e < b) { return 'untouched'; }
    const rest = (text.slice(0, b) + text.slice(e + BLOCK_END.length)).trim();
    if (!rest) { fs.rmSync(p); return 'removed-file'; }
    writeText(p, rest + '\n');
    return 'cleaned';
}

/** IDE 接线：Copilot 指令 + 聊天模式 + Cline 规则（幂等） */
function wireIde(ws, zroot) {
    const s = {};
    s.copilot = mergeBlock(path.join(ws, '.github', 'copilot-instructions.md'), zeroBlock(zroot));
    const clineDir = path.join(ws, '.clinerules');
    if (fs.existsSync(clineDir) && fs.statSync(clineDir).isDirectory()) {
        writeText(path.join(clineDir, 'zero.md'), zeroBlock(zroot) + '\n');
        s.cline = 'dir:.clinerules/zero.md';
    } else {
        s.cline = mergeBlock(clineDir, zeroBlock(zroot));
    }
    const cmDir = path.join(ws, '.github', 'chatmodes');
    ensureDir(cmDir);
    writeText(path.join(cmDir, 'zero.chatmode.md'), chatModeText(zroot) + '\n');
    s.chatmode = 'created';
    return s;
}

/** 卸载时清理 IDE 接线（按标记；用户自有内容不动） */
function unwireIde(ws) {
    const s = {};
    s.copilot = removeBlock(path.join(ws, '.github', 'copilot-instructions.md'));
    const zmd = path.join(ws, '.clinerules', 'zero.md');
    if (fs.existsSync(zmd)) { fs.rmSync(zmd); s.cline = 'removed:.clinerules/zero.md'; }
    else { s.cline = removeBlock(path.join(ws, '.clinerules')); }
    const cm = path.join(ws, '.github', 'chatmodes', 'zero.chatmode.md');
    if (fs.existsSync(cm)) { fs.rmSync(cm); s.chatmode = 'removed'; } else { s.chatmode = 'absent'; }
    return s;
}

/** 确保 .zero 已安装（含运行态目录 / gitignore / IDE 接线），返回安装摘要 */
async function ensureZeroInstalled(ws) {
    const src = await fetchSource();
    const res = installLocal(ws, src.root, cfg('install.mode'));
    if (src.tmp) { rmRf(src.tmp); }   // 清理网络克隆/解压临时目录
    const runsDir = path.join(ws, '.zero', 'runs');
    ensureDir(runsDir);
    ensureDir(path.join(ws, '.zero', 'logs'));
    const giPath = path.join(ws, '.gitignore');
    const entries = ['.zero/runs/', '.zero/logs/'];
    if (fs.existsSync(giPath)) {
        const lines = fs.readFileSync(giPath, 'utf-8').split(/\r?\n/).map((x) => x.trim());
        const missing = entries.filter((e) => !lines.includes(e));
        if (missing.length) { fs.appendFileSync(giPath, '\n# Zero 运行态\n' + missing.join('\n') + '\n', 'utf-8'); }
    } else {
        writeText(giPath, '# Zero 运行态（任务工件与日志）\n' + entries.join('\n') + '\n');
    }
    let ide = {};
    if (cfg('ide.wiring') !== false) { ide = wireIde(ws, '.zero'); }   // 默认接线；显式 false 才跳过
    const v = verifyInstall(res.zeroDir);
    return { res, v, ide };
}

/** 校验安装完整性：关键文件 + agents/skills 计数 */
function verifyInstall(zeroDir) {
    const need = ['agents/zero.md', 'skills/index.json', 'scripts/lib/zcommon.py', 'scripts/lib/zagents.py',
        'scripts/search/batch_search.py', 'spec/prompt/zero-bootstrap.md'];
    const missing = need.filter((rel) => !fs.existsSync(path.join(zeroDir, ...rel.split('/'))));
    let agents = 0, skills = 0;
    try { agents = fs.readdirSync(path.join(zeroDir, 'agents')).filter((f) => f.endsWith('.md')).length; } catch (e) { /* 忽略 */ }
    try { skills = fs.readdirSync(path.join(zeroDir, 'skills')).filter((f) => f.endsWith('.yaml')).length; } catch (e) { /* 忽略 */ }
    return { ok: missing.length === 0, missing, agents, skills };
}

/** 当前工作区根（未打开则 null） */
function workspaceRoot() {
    const folders = vscode.workspace.workspaceFolders;
    return folders && folders.length ? folders[0].uri.fsPath : null;
}

/** .zero 目录（工作区根下） */
function zeroDirOf(ws) { return path.join(ws, '.zero'); }

/** 列出全部 Run（按修改时间倒序） */
function listRuns(ws) {
    const runsDir = path.join(ws, '.zero', 'runs');
    const out = [];
    if (!fs.existsSync(runsDir)) { return out; }
    for (const id of fs.readdirSync(runsDir)) {
        const dir = path.join(runsDir, id);
        const rj = path.join(dir, 'run.json');
        if (!fs.existsSync(rj)) { continue; }
        const meta = readJson(rj) || {};
        out.push({ id, state: meta.state || '?', dir, mtime: fs.statSync(rj).mtimeMs });
    }
    return out.sort((a, b) => b.mtime - a.mtime);
}

/** 视为"已完成"的终态（其余状态均视为可恢复） */
const TERMINAL_STATES = ['ARCHIVED', 'DONE'];

/** 找出未完成的 Run（非终态），按时间倒序 */
function findUnfinishedRuns(ws) {
    return listRuns(ws).filter((r) => !TERMINAL_STATES.includes(r.state));
}

/** 恢复对话消息：优先 messages.json（机器可精确还原），旧 Run 回退 transcript 尾部重建上下文 */
function restoreMessages(zeroDir, runDir) {
    const saved = readJson(path.join(runDir, 'messages.json'));
    if (Array.isArray(saved) && saved.length >= 2 && saved[0] && saved[0].role === 'system') {
        return saved;
    }
    const tp = path.join(runDir, 'transcript.md');
    const tail = fs.existsSync(tp) ? fs.readFileSync(tp, 'utf-8').slice(-4000) : '';
    return [
        { role: 'system', content: buildSystemPrompt(zeroDir) },
        { role: 'user', content: '继续之前的任务（附最近上下文）：\n' + (tail || '（无历史记录）') }
    ];
}

/** 持久化对话消息到 {runDir}/messages.json（供重载/重启后精确恢复） */
function persistMessages(runDir, messages) {
    try { writeText(path.join(runDir, 'messages.json'), JSON.stringify(messages, null, 2)); } catch (e) { /* 忽略 */ }
}


/** 生成 runId：yyyyMMdd-HHmmss-分类-短码 */
function makeRunId(classification) {
    const d = new Date();
    const ts = d.getFullYear().toString() + String(d.getMonth() + 1).padStart(2, '0') + String(d.getDate()).padStart(2, '0')
        + '-' + String(d.getHours()).padStart(2, '0') + String(d.getMinutes()).padStart(2, '0') + String(d.getSeconds()).padStart(2, '0');
    const cls = classification || 'GENERAL';
    return `${ts}-${cls}-run`;
}

/** 命令是否命中白名单前缀 */
function inWhitelist(cmd) {
    const list = cfg('runner.commandAllowPrefixes') || [];
    return list.some((p) => cmd.startsWith(p));
}

/** 命令执行审批：优先对话区内联卡片（聊天运行时），否则模态弹窗兜底。返回 allow|skip|abort */
async function approveCommand(cmd) {
    const auto = cfg('runner.autoApprove');
    const safe = inWhitelist(cmd);
    if (auto && safe) { return 'allow'; }
    if (chatApproverFn) { return await chatApproverFn(cmd, safe); }
    const pick = await vscode.window.showWarningMessage(
        `Zero 请求执行命令：\n${cmd}` + (safe ? '' : '\n⚠️ 该命令不在白名单内'),
        { modal: false }, '允许', '本会话总是允许', '跳过', '中止任务');
    if (pick === '允许' || pick === '本会话总是允许') { return 'allow'; }
    if (pick === '跳过') { return 'skip'; }
    return 'abort';
}

/** 追加运行记录到 transcript.md（目录缺失时自愈创建） */
function appendTranscript(runDir, role, content) {
    const p = path.join(runDir, 'transcript.md');
    ensureDir(runDir);   // 自愈：外层流程变更/目录被清理时不至于 ENOENT
    const stamp = new Date().toISOString();
    fs.appendFileSync(p, `\n\n### [${stamp}] ${role}\n\n${content}\n`, 'utf-8');
}

/** 更新 run.json 指定字段 */
function updateRunJson(runDir, patch) {
    const p = path.join(runDir, 'run.json');
    const meta = readJson(p) || {};
    Object.assign(meta, patch, { updatedAt: new Date().toISOString() });
    writeText(p, JSON.stringify(meta, null, 2));
}

/** 构造运行器系统提示（zero.md 协议 + 命令协议 + 白名单） */
function buildSystemPrompt(zeroDir) {
    let protocol = '';
    const zp = path.join(zeroDir, 'agents', 'zero.md');
    if (fs.existsSync(zp)) { protocol = fs.readFileSync(zp, 'utf-8').slice(0, 12000); }
    const whitelist = (cfg('runner.commandAllowPrefixes') || []).join(' | ');
    return [
        '你是 Zero 多 Agent 系统的协调器，运行在 VS Code 扩展的轻量运行器中（lite 模式）。',
        '以下是 Zero 协议全文（遵守其分类/队列/调度/门禁思想，但以 lite 运行器能力为限）：',
        '====== 协议开始 ======', protocol, '====== 协议结束 ======',
        '',
        '## 运行器能力与输出协议（严格遵守）',
        '每轮回复你可以使用以下指令（每行一条）：',
        '- `[CMD] <shell 命令>`：执行命令。仅允许白名单前缀：' + whitelist,
        '- `[WRITE] <工作区相对路径>`：随后必须紧跟一个 ``` 围栏代码块作为完整文件内容（覆盖写入；禁止绝对路径与 ../ 越界）。',
        '- `[DONE] <总结>`：任务完成，输出总结（扩展会写入 final-report.md）。',
        '规则：不要伪造命令执行结果；等待每轮结果再继续；输出使用中文；',
        '第一轮请先输出「分类/复杂度/Agent 队列」的计划文本；完成后务必输出 [DONE]。'
    ].join('\n');
}

/** 新建任务运行入口 */
async function newRun() {
    const ws = workspaceRoot();
    if (!ws) { vscode.window.showWarningMessage('请先打开一个工作区文件夹'); return; }
    const zDir = zeroDirOf(ws);
    if (!fs.existsSync(path.join(zDir, 'agents'))) {
        vscode.window.showWarningMessage('当前工作区未安装 Zero：请先执行「Zero: 安装 / 更新到当前工作区」');
        return;
    }
    if (!cfg('runner.enabled')) {
        vscode.window.showWarningMessage('内置运行器已关闭（zero.runner.enabled=false），请使用引导词方式配合 Copilot/Cline');
        return;
    }
    const task = await vscode.window.showInputBox({
        prompt: '输入 Zero 任务描述',
        placeHolder: '例如：分析本项目的目录结构并输出概览报告'
    });
    if (!task) { return; }
    const runDir = path.join(zDir, 'runs', makeRunId(null));
    ensureDir(runDir);
    updateRunJson(runDir, { runId: path.basename(runDir), task, state: 'RECEIVED', createdAt: new Date().toISOString() });
    appendTranscript(runDir, 'user', task);
    await runnerLoop(ws, runDir, task, false);
}

/** 恢复未完成 Run（含因轮次上限中止的；优先精确恢复 messages.json 上下文） */
async function resumeRun() {
    const ws = workspaceRoot();
    if (!ws) { return; }
    const runs = listRuns(ws).filter((r) => !TERMINAL_STATES.includes(r.state));
    if (!runs.length) { vscode.window.showInformationMessage('没有未完成的 Run'); return; }
    const pick = await vscode.window.showQuickPick(
        runs.map((r) => ({ label: `${r.id}（${r.state}）`, run: r })),
        { placeHolder: '选择要恢复的 Run' });
    if (!pick) { return; }
    const runDir = pick.run.dir;
    const messages = restoreMessages(zeroDirOf(ws), runDir);
    messages.push({ role: 'user', content: '（用户：继续之前的任务）' });
    appendTranscript(runDir, 'user', '（继续）');
    updateRunJson(runDir, { state: 'EXECUTING' });
    await conversationLoop(ws, runDir, messages, { aborted: false, pending: [] }, null);
    const st = (((readJson(path.join(runDir, 'run.json')) || {}).state) || '');
    st === 'ARCHIVED'
        ? vscode.window.showInformationMessage(`Zero 任务完成：${path.basename(runDir)}`)
        : vscode.window.showWarningMessage(`Zero 任务未完成（${st}）：${path.basename(runDir)}`);
}

/** 上下文压缩：总字符超预算时保留 system + 首个任务 + 最近若干轮，中间以说明占位（原地替换）。

    返回 true 表示发生了压缩。供长任务循环每轮开始前调用，避免上下文无限增长。
*/
function compactMessages(messages, maxChars = 70000) {
    const total = messages.reduce((s, m) => s + (m.content || '').length, 0);
    if (total <= maxChars || messages.length < 4) { return false; }
    const head = messages.slice(0, 2);   // system 提示 + 首个任务
    const tail = [];
    let acc = 0;
    for (let i = messages.length - 1; i >= 2; i--) {
        const len = (messages[i].content || '').length;
        if (acc + len > maxChars - 5000) { break; }
        tail.unshift(messages[i]);
        acc += len;
    }
    const note = { role: 'user', content: '（注：中间较早的对话与命令输出已省略以节省上下文；完整记录见 .zero/runs/{runId}/transcript.md）' };
    messages.splice(0, messages.length, ...head, note, ...tail);
    return true;
}

/** 对话核心循环：驱动 LLM → 解析指令 → 审批执行 → 回喂结果 → 直至 [DONE]/中止/超限。

    ctl: { aborted, pending[] }（中止标记与待补充输入队列）；emit(role, text)：对话事件回调（可为 null）。
*/
async function conversationLoop(ws, runDir, messages, ctl, emit) {
    const send = (role, text) => { if (emit) { emit(role, text); } };
    const maxIter = cfg('runner.maxIterations') ?? 12;
    let allowAll = false;
    updateRunJson(runDir, { state: 'CLASSIFIED' });
    persistMessages(runDir, messages);   // 起始即落盘，保证任意时刻可恢复
    for (let iter = 1; iter <= maxIter; iter++) {
        // 长任务上下文压缩：超预算时保留首尾、省略中间，避免撑爆上下文窗口
        if (compactMessages(messages)) { send('system', '💬 上下文较长，已自动压缩早期对话以继续'); }
        if (ctl.aborted) {
            updateRunJson(runDir, { state: 'ABORTED' });
            appendTranscript(runDir, 'system', '已中止');
            send('system', '任务已中止');
            return;
        }
        // 合并用户补充输入（对话中断期间排队的消息）
        while (ctl.pending && ctl.pending.length) {
            const extra = ctl.pending.shift();
            messages.push({ role: 'user', content: extra });
            appendTranscript(runDir, 'user', extra);
        }
        let text = '';
        try { text = await chatComplete(messages); }
        catch (e) {
            log('LLM 调用失败: ' + e.message, 'ERROR');
            send('error', 'LLM 调用失败: ' + e.message);
            persistMessages(runDir, messages);
            updateRunJson(runDir, { state: 'ABORTED' });
            appendTranscript(runDir, 'error', String(e.message));
            return;
        }
        appendTranscript(runDir, 'assistant', text);
        send('assistant', text);
        messages.push({ role: 'assistant', content: text });
        // —— 解析并执行指令 ——
        const results = [];
        let didAction = false;
        for (const raw of text.split(/\r?\n/)) {
            const line = raw.trim();
            if (line.startsWith('[CMD]')) {
                const cmd = line.slice(5).trim();
                const verdict = allowAll ? 'allow' : await approveCommand(cmd);
                if (verdict === 'abort') {
                    ctl.aborted = true;
                    persistMessages(runDir, messages);
                    updateRunJson(runDir, { state: 'ABORTED' });
                    appendTranscript(runDir, 'system', '用户中止');
                    send('system', '任务已中止');
                    return;
                }
                if (verdict === 'skip') { results.push(`[跳过] ${cmd}`); continue; }
                if (verdict === '本会话总是允许') { allowAll = true; }
                const r = await execShell(cmd, ws, 180000);
                didAction = true;
                results.push(`$ ${cmd}\n(exit=${r.code})\n${r.out.slice(0, 4000)}`);
            } else if (line.startsWith('[WRITE]')) {
                const rel = line.slice(7).trim().replace(/^["']|["']$/g, '');
                if (path.isAbsolute(rel) || rel.includes('..')) {
                    results.push(`[拒绝写入] ${rel}（绝对路径/越界）`);
                    continue;
                }
                const verdict = allowAll ? 'allow' : await approveCommand(`写入文件 ${rel}`);
                if (verdict === 'abort') {
                    ctl.aborted = true;
                    persistMessages(runDir, messages);
                    updateRunJson(runDir, { state: 'ABORTED' });
                    send('system', '任务已中止');
                    return;
                }
                if (verdict === 'skip') { results.push(`[跳过写入] ${rel}`); continue; }
                if (verdict === '本会话总是允许') { allowAll = true; }
                const idx = text.indexOf(line) + line.length;
                const fence = /```[a-zA-Z0-9]*\r?\n([\s\S]*?)```/.exec(text.slice(idx));
                if (!fence) { results.push(`[写入失败] ${rel}（未找到代码围栏）`); continue; }
                writeText(path.join(ws, rel), fence[1]);
                didAction = true;
                results.push(`[已写入] ${rel}（${fence[1].length} 字符）`);
            } else if (line.startsWith('[DONE]')) {
                writeText(path.join(runDir, 'final-report.md'), text);
            }
        }
        // —— 状态推进与完成判定 ——
        const done = text.includes('[DONE]');
        persistMessages(runDir, messages);   // 每轮结束落盘，支持精确恢复
        updateRunJson(runDir, { state: done ? 'ARCHIVED' : (didAction ? 'EXECUTING' : 'CLASSIFIED') });
        if (done) {
            appendTranscript(runDir, 'system', '任务完成');
            send('system', '✅ 任务完成，报告已写入 final-report.md');
            return;
        }
        if (results.length) { send('tool', results.join('\n\n')); }   // 执行结果以折叠卡片呈现
        messages.push({ role: 'user', content: '命令执行结果：\n' + (results.join('\n\n') || '（本轮无指令，请继续或输出 [DONE]）') + `\n\n已执行轮次 ${iter}/${maxIter}。` });
    }
    updateRunJson(runDir, { state: 'ABORTED' });
    send('system', `超过最大轮次（${maxIter}），任务标记为 ABORTED（可在对话中输入「继续」恢复）。`);
}

/** 通知路径的运行包装（命令面板入口：完成/中止以系统通知呈现） */
async function runnerLoop(ws, runDir, task, resume) {
    const ctl = { aborted: false, pending: [] };
    const messages = [
        { role: 'system', content: buildSystemPrompt(zeroDirOf(ws)) },
        { role: 'user', content: (resume ? '继续之前的任务（附最近上下文）：\n' : '') + task }
    ];
    updateRunJson(runDir, { state: 'RECEIVED' });
    await conversationLoop(ws, runDir, messages, ctl, null);
    const st = (readJson(path.join(runDir, 'run.json')) || {}).state;
    if (st === 'ARCHIVED') { vscode.window.showInformationMessage(`Zero 任务完成：${path.basename(runDir)}`); }
    else { vscode.window.showWarningMessage(`Zero 任务未完成（${st}）：${path.basename(runDir)}`); }
}

/** 侧边栏树节点 */
class ZeroNode extends vscode.TreeItem {
    constructor(label, opts = {}) {
        super(label, vscode.TreeItemCollapsibleState.None);
        Object.assign(this, opts);
    }
}

/** 侧边栏数据源：安装状态 / LLM 状态 / 快捷操作 / 运行记录 */
class ZeroTreeProvider {
    constructor() {
        this._emitter = new vscode.EventEmitter();
        this.onDidChangeTreeData = this._emitter.event;
    }
    refresh() { this._emitter.fire(); }
    getTreeItem(node) { return node; }
    getChildren(el) {
        if (el && el.children) { return el.children; }
        const ws = workspaceRoot();
        if (!ws) { return [new ZeroNode('⚠️ 请先打开一个工作区文件夹')]; }
        const zDir = zeroDirOf(ws);
        const installed = fs.existsSync(path.join(zDir, 'agents'));
        const nodes = [];
        if (!installed) {
            nodes.push(new ZeroNode('❌ 当前工作区未安装 Zero（点下方「安装」）'));
        } else {
            const v = verifyInstall(zDir);
            nodes.push(new ZeroNode(v.ok
                ? `✅ 已安装（agents ${v.agents} / skills ${v.skills}）`
                : `⚠️ 安装异常，缺失: ${v.missing.join(', ')}`));
        }
        const llm = resolveLlm();
        nodes.push(new ZeroNode(`🤖 LLM: ${(llm.preset && llm.preset.label) || llm.provider} / ${llm.model || '未设置模型'}`));
        const runs = listRuns(ws);
        nodes.push(new ZeroNode(`📂 运行记录（${runs.length}）`));
        for (const r of runs.slice(0, 20)) {
            const item = new ZeroNode(`　${r.id}（${r.state}）`);
            item.command = { command: 'zero.openRunDir', title: '打开 Run 目录', arguments: [r.dir] };
            nodes.push(item);
        }
        // 快捷操作
        const ops = [
            ['⚡ 安装 / 更新到当前工作区', 'zero.install'],
            ['✅ 校验安装完整性', 'zero.verify'],
            ['🚀 新建 Zero 任务', 'zero.newRun'],
            ['↩️ 恢复未完成 Run', 'zero.resumeRun'],
            ['🔑 设置 API Key', 'zero.setApiKey'],
            ['🧪 测试 LLM 连接', 'zero.testLlm'],
            ['⚙️ 打开设置面板', 'zero.openSettingsPanel'],
            ['🗑️ 从工作区卸载', 'zero.uninstall']
        ];
        for (const [label, cmd] of ops) {
            const item = new ZeroNode(label);
            item.command = { command: cmd, title: label };
            nodes.push(item);
        }
        return nodes;
    }
}

/** 侧边栏对话视图：用户与 Zero 直接对话（WebviewView；LLM 驱动多 Agent 循环） */
class ZeroChatViewProvider {
    constructor(treeRefresh) {
        this._view = null;
        this._treeRefresh = treeRefresh;
        this._busy = false;
        this._ctl = { aborted: false, pending: [] };
        this._messages = [];
        this._ws = null;
        this._runDir = null;
    }

    /** WebviewView 生命周期：渲染聊天界面（含未完成会话检测与会话列表） */
    resolveWebviewView(view) {
        this._view = view;
        view.webview.options = { enableScripts: true };
        const nonce = Math.random().toString(36).slice(2);
        // 渲染时检测未完成会话，写入欢迎提示（输入「继续」即可恢复）
        let welcome = '已连接 Zero 多 Agent 系统。直接输入任务开始（如：分析本项目目录结构并输出概览报告）。';
        let sessions = [];
        try {
            const ws = workspaceRoot();
            if (ws) {
                sessions = this._sessions(ws);
                const uf = sessions.filter((s) => s.unfinished);
                if (uf.length) {
                    welcome += `\n📌 检测到 ${uf.length} 个未完成会话（最近：${uf[0].title}，${uf[0].state}）。输入「继续」恢复最近一个；输入「/会话」查看全部。`;
                }
            }
        } catch (e) { /* 检测失败不影响渲染 */ }
        view.webview.html = this._html(nonce, welcome, sessions);
        view.webview.onDidReceiveMessage((m) => this._onMessage(m));
    }

    /** 对外消息通道（供事件转发） */
    post(msg) { if (this._view) { this._view.webview.postMessage(msg); } }

    /** 追加一条消息气泡（assistant/tool 长文本由 Webview 折叠为摘要卡片） */
    append(role, text) { this.post({ type: 'append', role, text }); }

    /** 会话列表（全部对话；标题取 run.title/task；unfinished = 可继续执行） */
    _sessions(ws) {
        return listRuns(ws).map((r) => {
            const meta = readJson(path.join(r.dir, 'run.json')) || {};
            const title = String(meta.title || meta.task || r.id).slice(0, 60);
            return { id: r.id, dir: r.dir, state: r.state, mtime: r.mtime, title, unfinished: !TERMINAL_STATES.includes(r.state) };
        });
    }

    /** 向 Webview 推送会话列表（下拉数据源） */
    _pushSessions(ws) {
        if (!this._view || !ws) { return; }
        this.post({ type: 'sessions', list: this._sessions(ws).map((s) => ({ id: s.id, title: s.title, state: s.state, unfinished: s.unfinished })) });
    }

    /** 对话区内联审批卡片：呈现在消息流中，等待用户点击决定 */
    async _chatApprove(cmd, safe) {
        const id = 'ap-' + Date.now() + '-' + Math.random().toString(36).slice(2, 6);
        this.post({ type: 'approval', id, cmd, safe });
        const decision = await new Promise((resolve) => { pendingApprovals.set(id, resolve); });
        this.append('system', decision === 'allow' ? `✅ 已批准执行: ${cmd}` : decision === 'skip' ? `⏭️ 已跳过: ${cmd}` : '🛑 已请求中止任务');
        return decision;
    }

    /** 处理来自 Webview 的消息：send / abort / new / switchSession / approvalDecision 等 */
    async _onMessage(m) {
        if (m.type === 'abort') {
            this._ctl.aborted = true;
            for (const [, res] of pendingApprovals) { try { res('skip'); } catch (e) { /* 忽略 */ } }
            pendingApprovals.clear();
            this.append('system', '已请求中止（当前动作结束后生效）');
            return;
        }
        if (m.type === 'approvalDecision') {
            // 对话区内联审批卡片的决定回传
            const res = pendingApprovals.get(m.id);
            if (res) {
                pendingApprovals.delete(m.id);
                const d = m.decision || 'skip';
                res(d === 'always' ? 'allow' : d);
                this.append('system', d === 'allow' || d === 'always' ? '✅ 已批准执行' : d === 'skip' ? '⏭️ 已跳过该命令' : '🛑 已请求中止任务');
            }
            return;
        }
        if (m.type === 'switchSession') {
            if (this._busy) { this.append('system', 'Zero 正在运行：请先 ⏹ 中止后再切换会话'); return; }
            const ws = workspaceRoot();
            if (!ws) { return; }
            const dir = path.join(zeroDirOf(ws), 'runs', String(m.id || ''));
            if (!fs.existsSync(dir)) { this.append('system', '会话不存在: ' + m.id); return; }
            this._runDir = dir;
            this._messages = restoreMessages(zeroDirOf(ws), dir);
            updateRunJson(dir, { state: 'EXECUTING' });   // 进入该会话：可继续对话或下达新指令
            this.post({ type: 'clear' });
            this.append('system', `↩️ 已进入会话 ${m.id}（上下文已加载）。直接继续对话，或下达新指令。`);
            this._messages.slice(-3).forEach((mm) => { if (mm.role !== 'system') { this.append('history', (mm.role === 'user' ? '用户: ' : 'Zero: ') + String(mm.content).slice(0, 500)); } });
            this._pushSessions(ws);
            this._treeRefresh && this._treeRefresh();
            return;
        }
        if (m.type === 'new') {
            if (this._busy) { this.append('system', 'Zero 正在运行：请先点击 ⏹ 中止，再开新任务'); return; }
            this._messages = [];
            this._runDir = null;
            this._ws = null;
            this._ctl = { aborted: false, pending: [] };
            this.post({ type: 'clear' });
            this.append('system', '🆕 新任务会话已就绪，请输入任务描述。');
            return;
        }
        if (m.type === 'setApiKey') { await promptApiKey(); return; }
        if (m.type === 'openSettings') { openSettingsPanel(); return; }
        if (m.type === 'send') {
            const text = String(m.text || '').trim();
            if (!text) { return; }
            this.append('user', text);
            if (this._busy) {
                // 运行中收到的输入排入队列，当前轮次结束后由循环自动合并
                this._ctl.pending.push(text);
                this.append('system', '📌 已加入队列：当前轮次结束后自动处理');
                return;
            }
            const ws = workspaceRoot();
            if (!ws) { this.append('system', '⚠️ 请先打开一个工作区文件夹'); return; }
            // LLM 就绪检查：未配 Key/模型时给出引导（弹出设置入口）而非直接报错
            const ready = await llmReady();
            if (!ready.ok) {
                this.append('system', '⚠️ ' + ready.reason + '。点右上角 🔑 设置 API Key，或 ⚙️ 打开设置面板。');
                const pick = await vscode.window.showWarningMessage('Zero：' + ready.reason, '🔑 设置 API Key', '⚙️ 打开设置面板');
                if (pick === '🔑 设置 API Key') { await promptApiKey(); }
                else if (pick === '⚙️ 打开设置面板') { openSettingsPanel(); }
                return;
            }
            // —— 会话挂接：未挂接且存在未完成会话时，「继续」恢复最近一个；否则开新会话 ——
            let attachResume = false;
            if (!this._runDir) {
                const sessions = this._sessions(ws);
                const unfinished = sessions.filter((s) => s.unfinished);
                if (unfinished.length && /^(继续|continue|\/continue)$/i.test(text)) {
                    this._runDir = path.join(zeroDirOf(ws), 'runs', unfinished[0].id);
                    attachResume = true;
                    this._messages = restoreMessages(zeroDirOf(ws), this._runDir);
                    updateRunJson(this._runDir, { state: 'EXECUTING' });
                    this.append('system', `↩️ 已恢复会话「${unfinished[0].title}」（上下文已加载），请继续。`);
                } else {
                    if (unfinished.length) {
                        this.append('system', `📌 检测到 ${unfinished.length} 个未完成会话（最近：${unfinished[0].title}）。输入「继续」恢复最近一个；直接发送新任务将开启新会话。`);
                    }
                    this._runDir = path.join(zeroDirOf(ws), 'runs', makeRunId(null));
                }
            }
            this._busy = true;
            this._ctl = { aborted: false, pending: [] };
            this.post({ type: 'busy', busy: true });
            try {
                // 未安装则自动安装（含 IDE 接线）
                if (!fs.existsSync(path.join(ws, '.zero', 'agents'))) {
                    this.append('system', '检测到未安装 Zero，正在自动安装……');
                    await vscode.window.withProgress(
                        { location: vscode.ProgressLocation.Notification, title: 'Zero: 正在安装 .zero 运行时…', cancellable: false },
                        () => ensureZeroInstalled(ws));
                    this.append('system', '✅ 安装完成');
                }
                // Run 生命周期：无 Run 或已完成（ARCHIVED/DONE）→ 新 Run，但保留对话上下文（支持多轮追问）；
                // 进行中或因轮次上限中止（ABORTED）→ 同一 Run 续跑（上下文完整保留）
                const st = this._runDir ? (((readJson(path.join(this._runDir, 'run.json')) || {}).state) || '') : '';
                const newRun = !this._runDir || st === 'ARCHIVED' || st === 'DONE';
                if (newRun) {
                    this._runDir = path.join(zeroDirOf(ws), 'runs', makeRunId(null));
                    ensureDir(this._runDir);
                    updateRunJson(this._runDir, { runId: path.basename(this._runDir), task: text, title: text.slice(0, 60), state: 'RECEIVED', createdAt: new Date().toISOString() });
                } else if (st === 'ABORTED') {
                    updateRunJson(this._runDir, { state: 'EXECUTING' });
                    this.append('system', '↩️ 在原 Run 中继续（上下文已保留）');
                }
                if (this._messages.length === 0) {
                    this._messages.push({ role: 'system', content: buildSystemPrompt(zeroDirOf(ws)) });
                }
                appendTranscript(this._runDir, 'user', text);
                this._messages.push({ role: 'user', content: text });
                persistMessages(this._runDir, this._messages);   // 用户消息即时落盘
                this._ws = ws;
                // 命令审批呈现到本对话区（approveCommand 优先调用 chatApproverFn）
                chatApproverFn = async (cmd, safe) => await this._chatApprove(cmd, safe);
                try {
                    await conversationLoop(ws, this._runDir, this._messages, this._ctl, (role, t) => this.append(role, t));
                } finally {
                    // 循环结束：撤销审批器并释放挂起审批（按跳过处理，避免流程卡死）
                    chatApproverFn = null;
                    for (const [, res] of pendingApprovals) { try { res('skip'); } catch (e) { /* 忽略 */ } }
                    pendingApprovals.clear();
                }
                // 终态处理：完成 → 下条消息开新 Run（对话上下文保留）；中止 → 可输入「继续」原 Run 续跑
                const st2 = (((readJson(path.join(this._runDir, 'run.json')) || {}).state) || '');
                if (st2 === 'ARCHIVED' || st2 === 'DONE') {
                    this.append('system', `✅ Run 已完成（${st2}）。对话上下文已保留：可继续追问，或直接输入新任务。`);
                    this._runDir = null;   // 保留 _messages 以支持多轮连续对话
                } else if (st2 === 'ABORTED') {
                    this.append('system', '⏸️ Run 已中止/达到轮次上限。输入「继续」可在原 Run 续跑（上下文保留）。');
                }
            } catch (e) {
                const msg = String((e && e.message) || e);
                this.append('error', msg);
                log('对话处理失败: ' + msg, 'ERROR');
            } finally {
                this._busy = false;
                this.post({ type: 'busy', busy: false });
                this._pushSessions(ws);   // 会话状态可能变化 → 刷新下拉列表
                if (this._treeRefresh) { this._treeRefresh(); }
            }
            return;
        }
    }

    /** 聊天界面 HTML（CSP：仅本 nonce 脚本；welcome 为首条系统提示） */
    _html(nonce, welcome, sessions) {
        const n = nonce;  // CSP 与 <script nonce> 必须使用同一随机串
        const w = String(welcome || '已连接 Zero 多 Agent 系统。直接输入任务开始。');
        const escHtml = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
        // 会话下拉初始选项（后续由 'sessions' 消息动态刷新）
        const sopts = (sessions || []).map((s) =>
            `<option value="${escHtml(s.id)}">${s.unfinished ? '▶' : '•'} ${escHtml(s.title)}（${escHtml(s.state)}）</option>`).join('');
        const h = [];
        h.push('<!DOCTYPE html><html><head><meta charset="utf-8">');
        h.push('<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src ' + this._view.webview.cspSource + ' \'unsafe-inline\'; script-src \'nonce-' + n + '\';">');
        h.push('<style>');
        h.push('body{font-family:var(--vscode-font-family);color:var(--vscode-foreground);margin:0;display:flex;flex-direction:column;height:100vh;font-size:13px}');
        h.push('#msgs{flex:1;overflow-y:auto;padding:8px 10px}');
        h.push('#top{display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 10px;border-bottom:1px solid var(--vscode-panel-border);font-weight:600}');
        h.push('#top button{padding:2px 8px;margin:0}');
        h.push('#top select{max-width:42%;background:var(--vscode-dropdown-background);color:var(--vscode-dropdown-foreground);border:1px solid var(--vscode-dropdown-border);padding:1px 4px;font-weight:normal}');
        h.push('.msg{margin:6px 0;padding:8px 10px;border-radius:8px;line-height:1.5;white-space:pre-wrap;word-break:break-word}');
        h.push('.user{background:var(--vscode-button-background);color:var(--vscode-button-foreground);margin-left:32px}');
        h.push('.assistant{background:var(--vscode-editor-background);border:1px solid var(--vscode-panel-border)}');
        h.push('.tool{font-family:Consolas,monospace;font-size:12px;opacity:.85;white-space:pre-wrap}');
        h.push('.system{opacity:.75;font-style:italic}.error{color:var(--vscode-errorForeground)}');
        h.push('.history{opacity:.7;border-left:2px solid var(--vscode-panel-border);padding-left:8px}');
        h.push('.collapse-head{cursor:pointer;opacity:.8;font-size:12px;padding:2px 0}');
        h.push('.collapse-body{display:none;white-space:pre-wrap;margin-top:4px}.collapse-body.open{display:block}');
        h.push('.approval{border:1px solid var(--vscode-inputValidation-warningBorder,#b58900);background:var(--vscode-editor-background)}');
        h.push('.approval-cmd{font-family:Consolas,monospace;background:rgba(128,128,128,.12);padding:6px;margin:6px 0;white-space:pre-wrap}');
        h.push('.approval-bar{display:flex;gap:6px}.approval-bar button{padding:3px 8px}');
        h.push('#status{padding:2px 10px;font-size:12px;opacity:.7;min-height:18px}');
        h.push('#bar{display:flex;gap:6px;padding:8px;border-top:1px solid var(--vscode-panel-border)}');
        h.push('textarea{flex:1;resize:none;height:64px;background:var(--vscode-input-background);color:var(--vscode-input-foreground);border:1px solid var(--vscode-input-border);font-family:inherit;font-size:13px;padding:6px}');
        h.push('button{background:var(--vscode-button-background);color:var(--vscode-button-foreground);border:none;padding:6px 10px;cursor:pointer}');
        h.push('button.sec{background:var(--vscode-button-secondaryBackground);color:var(--vscode-button-secondaryForeground)}');
        h.push('</style></head><body>');
        h.push('<div id="top"><span>Zero 对话</span>');
        h.push('<select id="sessions" title="历史会话列表：选择任意会话即可恢复上下文继续执行"><option value="">📂 会话列表…</option>' + sopts + '</select>');
        h.push('<span><button id="key" class="sec" title="设置 API Key">🔑 设置 Key</button> <button id="cfg" class="sec" title="打开设置面板">⚙️ 设置</button></span></div>');
        h.push('<div id="msgs"></div><div id="status"></div>');
        h.push('<div id="bar"><textarea id="input" placeholder="输入任务或补充说明（Enter 发送，Shift+Enter 换行；「继续」恢复最近会话）"></textarea>');
        h.push('<div><button id="send">发送</button><br><button id="abort" class="sec" style="margin-top:6px">⏹ 中止</button>');
        h.push('<button id="new" class="sec" style="margin-top:6px">🆕 新对话</button></div></div>');
        h.push('<script nonce="' + n + '">');
        h.push('const vsapi = acquireVsCodeApi();');
        h.push('const msgs = document.getElementById("msgs");');
        h.push('function esc(s){return String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");}');
        // 追加消息：assistant/tool 长文本（>240 字符）折叠为一行摘要卡片，点击展开全文（仅展示核心步骤）
        h.push('function append(role, text) { var div = document.createElement("div"); div.className = "msg " + role;');
        h.push(' var t = String(text);');
        h.push(' if ((role === "assistant" || role === "tool") && t.length > 240) {');
        h.push('  var firstLine = (t.split(/\\r?\\n/).filter(function(l){return l.trim();})[0] || "").slice(0, 120);');
        h.push('  var head = document.createElement("div"); head.className = "collapse-head";');
        h.push('  var sum = "▸ " + (role === "tool" ? "命令执行结果" : "过程记录（点击展开）") + "：" + firstLine + (firstLine.length >= 120 ? "…" : "");');
        h.push('  head.dataset.sum = sum; head.textContent = sum;');
        h.push('  var body = document.createElement("div"); body.className = "collapse-body"; body.textContent = t;');
        h.push('  head.onclick = function () { var open = body.classList.toggle("open"); head.textContent = open ? head.dataset.sum.replace("▸","▾") : head.dataset.sum; };');
        h.push('  div.appendChild(head); div.appendChild(body);');
        h.push(' } else { div.textContent = t; }');
        h.push(' msgs.appendChild(div); msgs.scrollTop = msgs.scrollHeight; }');
        // 命令授权卡片：呈现在对话流中，点击按钮回传决定（替代易被错过的弹窗）
        h.push('function renderApproval(m) {');
        h.push(' var div = document.createElement("div"); div.className = "msg approval";');
        h.push(' var head = document.createElement("div"); head.textContent = m.safe ? "🔐 命令执行授权（白名单内）" : "⚠️ 命令执行授权（白名单外，请谨慎确认）";');
        h.push(' var code = document.createElement("div"); code.className = "approval-cmd"; code.textContent = m.cmd;');
        h.push(' var bar = document.createElement("div"); bar.className = "approval-bar";');
        h.push(' [["allow","✅ 允许"],["always","🕘 总是允许"],["skip","⏭️ 跳过"],["abort","🛑 中止任务"]].forEach(function (b) {');
        h.push('  var btn = document.createElement("button"); btn.className = "sec"; btn.textContent = b[1];');
        h.push('  btn.onclick = function () { vsapi.postMessage({ type: "approvalDecision", id: m.id, decision: b[0], cmd: m.cmd });');
        h.push('   bar.querySelectorAll("button").forEach(function (x) { x.disabled = true; }); };');
        h.push('  bar.appendChild(btn); });');
        h.push(' div.appendChild(head); div.appendChild(code); div.appendChild(bar);');
        h.push(' msgs.appendChild(div); msgs.scrollTop = msgs.scrollHeight; }');
        // 会话下拉刷新（会话状态变化后由扩展推送）
        h.push('function renderSessions(list) { var sel = document.getElementById("sessions"); sel.innerHTML = "";');
        h.push(' var ph = document.createElement("option"); ph.value = ""; ph.textContent = "📂 会话列表…"; sel.appendChild(ph);');
        h.push(' (list || []).forEach(function (s) { var o = document.createElement("option"); o.value = s.id;');
        h.push('  o.textContent = (s.unfinished ? "▶ " : "• ") + s.title + "（" + s.state + "）"; sel.appendChild(o); }); }');
        h.push('window.addEventListener("message", (e) => { const m = e.data;');
        h.push(' if (m.type === "append") { append(m.role, m.text); }');
        h.push(' else if (m.type === "approval") { renderApproval(m); }');
        h.push(' else if (m.type === "sessions") { renderSessions(m.list); }');
        h.push(' else if (m.type === "busy") { document.getElementById("status").textContent = m.busy ? "Zero 运行中…" : ""; }');
        h.push(' else if (m.type === "clear") { msgs.innerHTML = ""; } });');
        h.push('function send() { const t = document.getElementById("input").value.trim(); if (!t) return;');
        h.push(' document.getElementById("input").value = ""; vsapi.postMessage({ type: "send", text: t }); }');
        h.push('document.getElementById("send").onclick = send;');
        h.push('document.getElementById("abort").onclick = () => vsapi.postMessage({ type: "abort" });');
        h.push('document.getElementById("new").onclick = () => vsapi.postMessage({ type: "new" });');
        h.push('document.getElementById("key").onclick = () => vsapi.postMessage({ type: "setApiKey" });');
        h.push('document.getElementById("cfg").onclick = () => vsapi.postMessage({ type: "openSettings" });');
        h.push('document.getElementById("sessions").onchange = function (e) { if (e.target.value) { vsapi.postMessage({ type: "switchSession", id: e.target.value }); e.target.selectedIndex = 0; } };');
        h.push('document.getElementById("input").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } });');
        h.push('append("system", ' + JSON.stringify(w) + ');');
        h.push('</script></body></html>');
        return h.join('\n');
    }
}

/** 设置面板：LLM API + 安装/运行配置表单（Webview，写入 settings + SecretStorage） */
function openSettingsPanel() {
    const llm = resolveLlm();
    const panel = vscode.window.createWebviewPanel('zeroSettings', 'Zero 设置', vscode.ViewColumn.One, { enableScripts: true });
    const esc = (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    const providers = Object.keys(PROVIDERS);
    // 面板内嵌的供应商预设（切换供应商时自动带出端点/模型/参数/取 Key 地址）
    const pv = {};
    for (const [id, p] of Object.entries(PROVIDERS)) {
        pv[id] = { label: p.label, baseUrl: p.baseUrl, models: p.models, defaultModel: p.defaultModel,
            temperature: p.temperature, maxTokens: p.maxTokens, apiKeyUrl: p.apiKeyUrl, local: !!p.local, note: p.note || '' };
    }
    const html = [];
    html.push('<!DOCTYPE html><html><head><meta charset="utf-8"><style>');
    html.push('body{font-family:var(--vscode-font-family);color:var(--vscode-foreground);padding:12px;font-size:13px;max-width:640px}');
    html.push('h3{border-bottom:1px solid var(--vscode-panel-border);padding-bottom:4px}');
    html.push('label{display:block;margin:10px 0 2px}input,select{width:100%;box-sizing:border-box;padding:4px;background:var(--vscode-input-background);color:var(--vscode-input-foreground);border:1px solid var(--vscode-input-border)}');
    html.push('.row{display:flex;gap:8px}.row>div{flex:1}');
    html.push('button{margin-top:12px;padding:6px 14px;background:var(--vscode-button-background);color:var(--vscode-button-foreground);border:none;cursor:pointer}');
    html.push('#msg{margin-top:10px;white-space:pre-wrap;color:var(--vscode-descriptionForeground)}');
    html.push('</style></head><body>');
    html.push('<h3>LLM API 设置 <small style="font-weight:normal;opacity:.7">选供应商 → 粘贴 Key → 测试即可，端点/模型/参数自动带出</small></h3>');
    html.push('<label>服务商</label><select id="provider">' +
        providers.map((p) => `<option value="${p}" ${llm.provider === p ? 'selected' : ''}>${esc(PROVIDERS[p].label)}</option>`).join('') + '</select>');
    html.push('<div id="pnote" style="opacity:.7;font-size:12px;margin-top:4px"></div>');
    html.push('<label>API Key（写入加密存储，不落盘明文；已设置则留空保持不变）</label>');
    html.push('<div class="row"><input id="apiKey" type="password" style="flex:1"><button id="openKeyUrl" style="margin-top:0;white-space:nowrap">🔑 获取 Key</button></div>');
    html.push('<label>模型（可下拉选择或手动输入；留空用预设默认）</label><input id="model" list="modelList" value="' + esc(cfg('llm.model')) + '"><datalist id="modelList"></datalist>');
    html.push('<label>baseUrl（留空使用预设：<span id="purl"></span>）</label><input id="baseUrl" value="' + esc(cfg('llm.baseUrl')) + '">');
    html.push('<div class="row"><div><label>温度（-1 = 跟随供应商预设）</label><input id="temperature" type="number" step="0.1" value="' + (cfg('llm.temperature') ?? -1) + '"></div>');
    html.push('<div><label>maxTokens（-1 = 跟随供应商预设）</label><input id="maxTokens" type="number" value="' + (cfg('llm.maxTokens') ?? -1) + '"></div></div>');
    html.push('<button id="applyLlm">应用 LLM 设置</button> <button id="testLlm">🧪 测试连接</button>');
    html.push('<h3>安装与网络</h3>');
    html.push('<label>安装源</label><select id="installSource">' +
        '<option value="bundled" ' + (cfg('install.source') !== 'github' ? 'selected' : '') + '>扩展内置快照（离线秒装）</option>' +
        '<option value="github" ' + (cfg('install.source') === 'github' ? 'selected' : '') + '>GitHub 最新版</option></select>');
    html.push('<label>源仓库</label><input id="sourceUrl" value="' + esc(cfg('install.sourceUrl')) + '">');
    html.push('<div class="row"><div><label>分支</label><input id="branch" value="' + esc(cfg('install.branch')) + '"></div>');
    html.push('<div><label>代理（可选）</label><input id="proxy" value="' + esc(cfg('install.proxy')) + '" placeholder="http://127.0.0.1:7890"></div></div>');
    html.push('<label>本地 Zero 仓库路径（优先于网络，可留空）</label><input id="localSource" value="' + esc(cfg('install.localSource')) + '">');
    html.push('<h3>运行器与质量门禁</h3>');
    html.push('<div class="row"><div><label>最大轮次</label><input id="maxIterations" type="number" value="' + (cfg('runner.maxIterations') ?? 12) + '"></div>');
    html.push('<div><label>通过阈值</label><input id="passThreshold" type="number" value="' + (cfg('quality.passThreshold') ?? 85) + '"></div></div>');
    html.push('<label><input type="checkbox" id="autoApprove" ' + (cfg('runner.autoApprove') ? 'checked' : '') + '> 自动批准白名单内命令</label>');
    html.push('<label><input type="checkbox" id="ideWiring" ' + (cfg('ide.wiring') ? 'checked' : '') + '> 安装时接入 IDE 自动识别</label>');
    html.push('<button id="applyOther">应用安装/运行配置</button>');
    html.push('<div id="msg"></div>');
    html.push('<script>const vsapi = acquireVsCodeApi();');
    html.push('function val(id){return document.getElementById(id).value;}');
    html.push('function num(id){return parseFloat(document.getElementById(id).value)||0;}');
    html.push('function chk(id){return document.getElementById(id).checked;}');
    // 供应商预设联动：切换时自动带出模型/参数/取 Key 地址（baseUrl 留空=用预设）
    html.push('const P = ' + JSON.stringify(pv) + ';');
    html.push('function numOr(id){ var v = parseFloat(document.getElementById(id).value); return isNaN(v) ? -1 : v; }');
    html.push('function updateProvider(id) { var p = P[id] || {}; var dl = document.getElementById("modelList"); dl.innerHTML = "";');
    html.push('  (p.models || []).forEach(function (m) { var o = document.createElement("option"); o.value = m; dl.appendChild(o); });');
    html.push('  document.getElementById("model").placeholder = p.defaultModel || "（自定义，必填）";');
    html.push('  document.getElementById("baseUrl").placeholder = p.baseUrl || "（自定义，必填）";');
    html.push('  document.getElementById("purl").textContent = p.baseUrl || "无";');
    html.push('  document.getElementById("pnote").textContent = p.note || "";');
    html.push('  document.getElementById("openKeyUrl").style.display = p.apiKeyUrl ? "" : "none"; }');
    html.push('function applyProviderDefaults(id) { var p = P[id] || {};');
    html.push('  document.getElementById("model").value = p.defaultModel || ""; document.getElementById("baseUrl").value = "";');
    html.push('  document.getElementById("temperature").value = p.temperature; document.getElementById("maxTokens").value = p.maxTokens; updateProvider(id); }');
    html.push('document.getElementById("provider").onchange = function (e) { applyProviderDefaults(e.target.value); };');
    html.push('document.getElementById("openKeyUrl").onclick = function () { vsapi.postMessage({ type: "openKeyUrl", id: document.getElementById("provider").value }); };');
    html.push('updateProvider(document.getElementById("provider").value);');
    html.push('document.getElementById("applyLlm").onclick = () => vsapi.postMessage({type:"applyLlm", v:{');
    html.push(' provider: val("provider"), baseUrl: val("baseUrl"), model: val("model"),');
    html.push(' temperature: numOr("temperature"), maxTokens: numOr("maxTokens"), apiKey: val("apiKey") }});');
    html.push('document.getElementById("testLlm").onclick = () => vsapi.postMessage({type:"testLlm"});');
    html.push('document.getElementById("applyOther").onclick = () => vsapi.postMessage({type:"applyOther", v:{');
    html.push(' sourceUrl: val("sourceUrl"), branch: val("branch"), proxy: val("proxy"), localSource: val("localSource"), installSource: val("installSource"),');
    html.push(' maxIterations: num("maxIterations"), passThreshold: num("passThreshold"),');
    html.push(' autoApprove: chk("autoApprove"), ideWiring: chk("ideWiring") }});');
    html.push('window.addEventListener("message", (e) => { document.getElementById("msg").textContent = e.data.text || ""; });</script>');
    html.push('</body></html>');
    panel.webview.html = html.join('\n');
    // 表单消息处理：写 settings / SecretStorage
    panel.webview.onDidReceiveMessage(async (m) => {
        const wcfg = vscode.workspace.getConfiguration('zero');
        if (m.type === 'applyLlm') {
            const v = m.v;
            await wcfg.update('llm.provider', v.provider, vscode.ConfigurationTarget.Global);
            await wcfg.update('llm.baseUrl', v.baseUrl, vscode.ConfigurationTarget.Global);
            await wcfg.update('llm.model', v.model, vscode.ConfigurationTarget.Global);
            await wcfg.update('llm.temperature', v.temperature, vscode.ConfigurationTarget.Global);
            await wcfg.update('llm.maxTokens', v.maxTokens, vscode.ConfigurationTarget.Global);
            if (v.apiKey) { await secrets.store(SECRET_KEY, v.apiKey); }
            panel.webview.postMessage({ text: '✅ LLM 设置已应用（API Key 已存入加密存储）；可用命令「Zero: 测试 LLM 连接」验证' });
            log('LLM 设置已更新: provider=' + v.provider + ' model=' + v.model);
        } else if (m.type === 'applyOther') {
            const map = {
                'install.sourceUrl': m.v.sourceUrl, 'install.branch': m.v.branch,
                'install.proxy': m.v.proxy, 'install.localSource': m.v.localSource,
                'install.source': m.v.installSource,
                'runner.maxIterations': m.v.maxIterations, 'quality.passThreshold': m.v.passThreshold,
                'runner.autoApprove': m.v.autoApprove, 'ide.wiring': m.v.ideWiring
            };
            for (const [k, val] of Object.entries(map)) {
                await wcfg.update(k, val, vscode.ConfigurationTarget.Global);
            }
            panel.webview.postMessage({ text: '✅ 安装/运行配置已应用' });
            log('安装与运行配置已更新');
        } else if (m.type === 'openKeyUrl') {
            // 打开当前供应商的 API Key 控制台（默认浏览器）
            const p = PROVIDERS[m.id];
            if (p && p.apiKeyUrl) { vscode.env.openExternal(vscode.Uri.parse(p.apiKeyUrl)); }
        } else if (m.type === 'testLlm') {
            // 面板内测试连接：就绪检查 → 真实调用一次极小请求 → 结果回显到面板
            panel.webview.postMessage({ text: '⏳ 正在测试 LLM 连接…' });
            try {
                const ready = await llmReady();
                if (!ready.ok) {
                    panel.webview.postMessage({ text: '❌ ' + ready.reason + '（填写后点「应用 LLM 设置」再测）' });
                } else {
                    await chatComplete([{ role: 'user', content: '回复两个字：正常' }], 16);
                    panel.webview.postMessage({ text: '✅ LLM 连接成功（' + resolveLlm().provider + ' / ' + resolveLlm().model + '）' });
                }
            } catch (e) {
                panel.webview.postMessage({ text: '❌ 测试失败：' + String((e && e.message) || e) });
            }
        }
    });
}

/** 扩展激活：初始化存储、注册命令与侧边栏视图 */
function activate(context) {
    secrets = context.secrets;
    extContext = context;
    log('Zero 扩展已激活');

    const provider = new ZeroTreeProvider();
    context.subscriptions.push(vscode.window.registerTreeDataProvider('zeroStatus', provider));

    // 对话视图（Zero 交互入口）
    const chatProvider = new ZeroChatViewProvider(() => provider.refresh());
    context.subscriptions.push(vscode.window.registerWebviewViewProvider('zeroChat', chatProvider));
    context.subscriptions.push(vscode.commands.registerCommand('zero.openChat', () => {
        vscode.commands.executeCommand('zeroChat.focus');
    }));

    // 刷新侧边栏
    context.subscriptions.push(vscode.commands.registerCommand('zero.refresh', () => provider.refresh()));

    // 安装 / 更新到当前工作区（网络三级兜底：localSource → git clone → zip）
    context.subscriptions.push(vscode.commands.registerCommand('zero.install', async () => {
        const ws = workspaceRoot();
        if (!ws) { vscode.window.showWarningMessage('请先打开一个工作区文件夹'); return; }
        try {
            const info = await vscode.window.withProgress(
                { location: vscode.ProgressLocation.Notification, title: 'Zero: 正在安装/更新 .zero 运行时…', cancellable: false },
                () => ensureZeroInstalled(ws));
            const ok = info.v.ok;
            provider.refresh();
            const msg = `Zero 安装${ok ? '成功' : '完成（自检异常）'}：${info.res.copiedFiles} 文件 | agents ${info.v.agents} / skills ${info.v.skills}` +
                (info.res.restored.length ? ' | 保留自定义: ' + info.res.restored.join(',') : '') +
                ` | IDE: ${JSON.stringify(info.ide)}`;
            log(msg, ok ? 'INFO' : 'WARN');
            ok ? vscode.window.showInformationMessage(msg)
               : vscode.window.showWarningMessage(msg + '；缺失: ' + info.v.missing.join(', '));
        } catch (e) {
            log('安装失败: ' + e.message, 'ERROR');
            vscode.window.showErrorMessage('Zero 安装失败: ' + e.message);
        }
    }));

    // 校验安装完整性
    context.subscriptions.push(vscode.commands.registerCommand('zero.verify', () => {
        const ws = workspaceRoot();
        if (!ws) { return; }
        const v = verifyInstall(zeroDirOf(ws));
        const msg = v.ok
            ? `✅ 安装完整：agents ${v.agents} / skills ${v.skills}`
            : `⚠️ 缺失文件: ${v.missing.join(', ')}`;
        v.ok ? vscode.window.showInformationMessage(msg) : vscode.window.showErrorMessage(msg);
        log('校验: ' + msg, v.ok ? 'INFO' : 'WARN');
    }));

    // 卸载（含 IDE 接线清理；模态确认）
    context.subscriptions.push(vscode.commands.registerCommand('zero.uninstall', async () => {
        const ws = workspaceRoot();
        if (!ws) { return; }
        const pick = await vscode.window.showWarningMessage(
            '将从当前工作区移除 .zero 与 zero-bootstrap.md（IDE 接线区块自动清理；自定义资产将丢失）',
            { modal: true }, '确认卸载');
        if (pick !== '确认卸载') { return; }
        const ide = unwireIde(ws);
        rmRf(zeroDirOf(ws));
        const tb = path.join(ws, 'zero-bootstrap.md');
        if (fs.existsSync(tb)) { fs.rmSync(tb); }
        provider.refresh();
        vscode.window.showInformationMessage('Zero 已卸载: ' + JSON.stringify(ide));
        log('已卸载: ' + JSON.stringify(ide), 'WARN');
    }));

    // 任务运行
    context.subscriptions.push(vscode.commands.registerCommand('zero.newRun', () => newRun()));
    context.subscriptions.push(vscode.commands.registerCommand('zero.resumeRun', () => resumeRun()));

    // 打开 .zero/runs 目录（资源管理器中定位）
    context.subscriptions.push(vscode.commands.registerCommand('zero.openRunsFolder', async () => {
        const ws = workspaceRoot();
        const dir = ws ? path.join(ws, '.zero', 'runs') : null;
        if (dir && fs.existsSync(dir)) {
            await vscode.commands.executeCommand('revealInExplorer', vscode.Uri.file(dir));
        } else { vscode.window.showInformationMessage('尚无 .zero/runs 目录'); }
    }));

    // 打开某个 Run 目录（侧边栏点击）
    context.subscriptions.push(vscode.commands.registerCommand('zero.openRunDir', async (dir) => {
        if (dir && fs.existsSync(dir)) { await vscode.commands.executeCommand('revealInExplorer', vscode.Uri.file(dir)); }
    }));

    // LLM 相关
    context.subscriptions.push(vscode.commands.registerCommand('zero.testLlm', async () => {
        await vscode.window.withProgress({ location: vscode.ProgressLocation.Notification, title: 'Zero: 正在测试 LLM 连接…' },
            async () => {
                try { await testLlm(); }
                catch (e) { vscode.window.showErrorMessage('LLM 测试失败: ' + e.message); }
            });
    }));
    context.subscriptions.push(vscode.commands.registerCommand('zero.setApiKey', () => promptApiKey()));

    // 设置面板
    context.subscriptions.push(vscode.commands.registerCommand('zero.openSettingsPanel', () => openSettingsPanel()));
}

function deactivate() { /* 无需清理 */ }

// 导出内部工具仅供冒烟测试使用（VS Code 运行时只使用 activate/deactivate）
module.exports = { activate, deactivate, _internals: { compactMessages, llmReady, PROVIDERS, resolveLlm, approveCommand, setChatApprover: (fn) => { chatApproverFn = fn; } } };
