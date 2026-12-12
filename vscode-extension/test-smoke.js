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
    window: {
        createOutputChannel: () => ({ appendLine() {}, show() {}, dispose() {} }),
        createWebviewPanel: () => ({ webview: makeWebview(), dispose() {}, onDidDispose() {}, reveal() {} }),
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
    Uri: { file: (p) => ({ fsPath: p }) }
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
    const html = view.webview.html;
    assert(html.includes('nonce-'), 'HTML 缺少 nonce');
    const cspNonce = /script-src 'nonce-([^']+)'/.exec(html);
    const tagNonce = /<script nonce="([^"]+)"/.exec(html);
    assert(cspNonce && tagNonce && cspNonce[1] === tagNonce[1], 'CSP nonce 与 <script nonce> 不一致');
    assert(!html.includes('undefined'), 'HTML 含 "undefined"（疑似未定义变量拼接）');
    assert(html.includes('acquireVsCodeApi'), '缺少 acquireVsCodeApi');

    // 2) 消息流程：new（应 clear + 提示）
    assert(msgHandler, 'webview 未注册消息处理器');
    await msgHandler({ type: 'new' });
    assert(posted.some((m) => m.type === 'clear'), 'new 未触发 clear');

    // 3) 设置面板命令（HTML 构建不得抛错）
    await commands['zero.openSettingsPanel']();

    // 4) 全部命令已注册
    for (const c of ['zero.install', 'zero.verify', 'zero.uninstall', 'zero.newRun', 'zero.resumeRun',
        'zero.openRunsFolder', 'zero.openRunDir', 'zero.testLlm', 'zero.setApiKey',
        'zero.openSettingsPanel', 'zero.openChat', 'zero.refresh']) {
        assert(typeof commands[c] === 'function', '命令未注册: ' + c);
    }
    console.log('SMOKE OK: chat view renders, nonce consistent, ' + Object.keys(commands).length + ' commands registered');
})().catch((e) => { console.error('FAIL: ' + (e && e.stack || e)); process.exit(1); });
