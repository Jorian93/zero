'use strict';
/**
 * Zero 扩展冒烟测试：stub `vscode` 模块后真实执行 activate() 与 Webview 渲染/消息流程，
 * 捕获 node --check 查不出的运行时错误（如未定义变量、CSP nonce 不一致）。
 * 用法：node test-smoke.js  （退出码 0 = 通过）
 */
const Module = require('module');
const path = require('path');

// —— 测试断言工具 ——
function assert(cond, msg) { if (!cond) { console.error('FAIL: ' + msg); process.exit(1); } }

// —— vscode 模块 stub ——
let chatProvider = null;
const commands = {};
const posted = [];
let msgHandler = null;
let lastPanelWebview = null;
const opened = [];

function makeWebview() {
    return {
        options: {},
        cspSource: 'https://file+.vscode-webview.test',
        html: '',
        onDidReceiveMessage: (fn) => { msgHandler = fn; return { dispose() {} }; },
        postMessage: (m) => { posted.push(m); return Promise.resolve(true); },
        asWebviewUri: (u) => u
    };
}

const vscodeStub = {
    env: { openExternal: async (u) => { opened.push(u); return true; } },
    window: {
        createOutputChannel: () => ({ appendLine() {}, show() {}, dispose() {} }),
        createWebviewPanel: () => { lastPanelWebview = makeWebview(); return { webview: lastPanelWebview, dispose() {}, onDidDispose() {}, reveal() {} }; },
        registerTreeDataProvider: () => ({ dispose() {} }),
        registerWebviewViewProvider: (id, p) => { if (id === 'zeroChat') { chatProvider = p; } return { dispose() {} }; },
        showWarningMessage: async () => undefined,
        showInformationMessage: () => undefined,
        showErrorMessage: () => undefined,
        showInputBox: async () => undefined,
        showQuickPick: async () => undefined,
        setStatusBarMessage: () => () => {},
        withProgress: async (o, fn) => fn()
    },
    commands: {
        registerCommand: (id, fn) => { commands[id] = fn; return { dispose() {} }; },
        executeCommand: async () => undefined
    },
    workspace: {
        workspaceFolders: undefined,
        getConfiguration: () => ({ get: () => undefined, update: async () => {} })
    },
    EventEmitter: class { constructor() { this.event = () => ({ dispose() {} }); } fire() {} },
    TreeItem: class { constructor(label) { this.label = label; } },
    TreeItemCollapsibleState: { None: 0, Collapsed: 1, Expanded: 2 },
    ProgressLocation: { Notification: 15 },
    ViewColumn: { One: 1 },
    ConfigurationTarget: { Global: 1 },
    Uri: { file: (p) => ({ fsPath: p }), parse: (s) => s }
};

const origLoad = Module._load;
Module._load = function (request) {
    if (request === 'vscode') { return vscodeStub; }
    return origLoad.apply(this, arguments);
};

// —— 执行测试 ——
(async () => {
    const ext = require(path.join(__dirname, 'extension.js'));
    const ctx = { subscriptions: [], secrets: { get: async () => '', store: async () => {} } };
    ext.activate(ctx);
    assert(chatProvider, 'zeroChat provider 未注册');

    // 1) 渲染聊天视图（复现 "loading view" 场景）
    const view = { webview: makeWebview(), show() {}, dispose() {}, onDidChangeVisibility: () => ({ dispose() {} }), onDidDispose: () => ({ dispose() {} }) };
    chatProvider.resolveWebviewView(view, {}, {});
    const chatHandler = msgHandler;   // 固定聊天视图处理器（打开设置面板会覆盖 msgHandler）
    const html = view.webview.html;
    assert(html.includes('nonce-'), 'HTML 缺少 nonce');
    const cspNonce = /script-src 'nonce-([^']+)'/.exec(html);
    const tagNonce = /<script nonce="([^"]+)"/.exec(html);
    assert(cspNonce && tagNonce && cspNonce[1] === tagNonce[1], 'CSP nonce 与 <script nonce> 不一致');
    assert(!html.includes('undefined'), 'HTML 含 "undefined"（疑似未定义变量拼接）');
    assert(html.includes('acquireVsCodeApi'), '缺少 acquireVsCodeApi');

    // 2) 消息流程：new（应 clear + 提示）
    assert(msgHandler, 'webview 未注册消息处理器');
    await chatHandler({ type: 'new' });
    assert(posted.some((m) => m.type === 'clear'), 'new 未触发 clear');

    // 2b) 工具栏消息类型不得抛错（🔑 设置 Key / ⚙️ 设置面板）
    await chatHandler({ type: 'openSettings' });   // 打开设置面板（此刻 msgHandler 指向面板处理器）
    await chatHandler({ type: 'setApiKey' });
    // 2c) 无工作区时 send 给出提示且不崩溃
    posted.length = 0;
    await chatHandler({ type: 'send', text: '你好' });
    assert(posted.some((m) => m.type === 'append' && /工作区|API Key/.test(m.text)), '无工作区 send 未给出提示');
    // 2d) 聊天 HTML 含设置按钮
    assert(/id="key"/.test(html) && /id="cfg"/.test(html), '聊天视图缺少 🔑/⚙️ 设置按钮');
    // 2e) 长任务上下文压缩：超预算时保留首尾并省略中间
    const { compactMessages } = ext._internals;
    const big = [{ role: 'system', content: 'SYS' }, { role: 'user', content: 'TASK' }];
    for (let i = 0; i < 40; i++) { big.push({ role: 'assistant', content: 'x'.repeat(5000) }); big.push({ role: 'user', content: 'y'.repeat(1000) }); }
    const before = big.length;
    const changed = compactMessages(big);
    assert(changed && big.length < before && big[0].content === 'SYS' && big[1].content === 'TASK' && big.some((m) => /已省略/.test(m.content)), '上下文压缩行为异常');
    const reduced = big.reduce((s, m) => s + m.content.length, 0);
    assert(reduced <= 70000, '压缩后仍超预算: ' + reduced);

    // 3) 设置面板命令（HTML 构建不得抛错）
    await commands['zero.openSettingsPanel']();
    // 3b) 面板「测试连接」在未配 Key 时给出明确回显（不崩溃、不静默）
    posted.length = 0;
    await msgHandler({ type: 'testLlm' });   // msgHandler 此刻指向最新设置面板的处理器
    assert(posted.some((m) => m.text && /API Key|未配置|测试失败|连接成功/.test(m.text)), '面板测试连接无结果回显');
    // 3c) 设置面板含预设联动元素（模型下拉/取 Key 按钮/内嵌预设表），「获取 Key」打开对应控制台
    const panelHtml = lastPanelWebview.html;
    assert(/id="modelList"/.test(panelHtml) && /id="openKeyUrl"/.test(panelHtml) && /const P = \{/.test(panelHtml), '设置面板缺少预设联动元素');
    await msgHandler({ type: 'openKeyUrl', id: 'deepseek' });
    assert(opened.some((u) => String(u).includes('platform.deepseek.com')), 'openKeyUrl 未打开控制台');

    // 4) 供应商预设注册表完整性 + 无配置时的默认解析（用户只需选供应商 + 给 Key）
    const { PROVIDERS, resolveLlm } = ext._internals;
    const ids = Object.keys(PROVIDERS);
    assert(ids.length >= 15, '预设供应商数量不足: ' + ids.length);
    for (const [id, p] of Object.entries(PROVIDERS)) {
        assert(p.label && typeof p.label === 'string', id + ' 缺少 label');
        if (id !== 'custom') {
            // custom 允许无预设；其余供应商必须有模型列表且默认模型在列表中
            assert(Array.isArray(p.models) && p.models.length > 0 && p.defaultModel && p.models.includes(p.defaultModel), id + ' defaultModel 不在 models 中');
        }
        assert(typeof p.temperature === 'number' && p.temperature >= 0, id + ' temperature 非法');
        assert(typeof p.maxTokens === 'number' && p.maxTokens > 0, id + ' maxTokens 非法');
        if (id !== 'custom') { assert(/^https?:\/\//.test(p.baseUrl), id + ' baseUrl 非法'); }
        if (!p.local && id !== 'custom') { assert(/^https?:\/\//.test(p.apiKeyUrl || ''), id + ' 缺少 apiKeyUrl'); }
    }
    const r0 = resolveLlm();   // stub 配置全空 → deepseek 预设端点/模型/参数
    assert(r0.provider === 'deepseek' && r0.baseUrl === PROVIDERS.deepseek.baseUrl && r0.model === 'deepseek-chat'
        && r0.temperature === 0.2 && r0.maxTokens === 4096, 'resolveLlm 默认预设解析异常: ' + JSON.stringify(r0));

    // 4) 全部命令已注册
    for (const c of ['zero.install', 'zero.verify', 'zero.uninstall', 'zero.newRun', 'zero.resumeRun',
        'zero.openRunsFolder', 'zero.openRunDir', 'zero.testLlm', 'zero.setApiKey',
        'zero.openSettingsPanel', 'zero.openChat', 'zero.refresh']) {
        assert(typeof commands[c] === 'function', '命令未注册: ' + c);
    }
    console.log('SMOKE OK: chat view renders, nonce consistent, ' + Object.keys(commands).length + ' commands registered');
})().catch((e) => { console.error('FAIL: ' + (e && e.stack || e)); process.exit(1); });
