# -*- coding: utf-8 -*-
"""
最小 YAML 子集解析器（零依赖，供 validate_skill 等解析 skills/*.yaml）。

支持子集：
- 注释行（#）与空行；缩进块映射（key: value / 嵌套块）
- 缩进块序列（- 标量 / - key: value 映射项，后续键缩进 2 空格）
- 流式列表 [a, b] 与流式映射 { a: b }（值内不含逗号的简单场景）
- 引号字符串、true/false/null/~、整数、小数
不支持：多文档、锚点、多行字符串、Tab 缩进。
"""


def _scalar(s):
    """解析标量：引号字符串 / 流式集合 / 布尔 / 空值 / 数字。"""
    s = s.strip()
    if not s:
        return None
    # 引号字符串：去掉首尾配对的单/双引号
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        return s[1:-1]
    # 流式列表：[a, b, c]
    if s.startswith('[') and s.endswith(']'):
        inner = s[1:-1].strip()
        if not inner:
            return []
        return [_scalar(x) for x in inner.split(',')]
    # 流式映射：{ a: b }（简单场景：值内不含逗号）
    if s.startswith('{') and s.endswith('}'):
        inner = s[1:-1].strip()
        out = {}
        if inner:
            for pair in inner.split(','):
                kv = pair.split(':', 1)
                if len(kv) == 2:
                    out[kv[0].strip()] = _scalar(kv[1])
        return out
    # 布尔与空值
    low = s.lower()
    if low == 'true':
        return True
    if low == 'false':
        return False
    if low in ('null', '~'):
        return None
    # 数字（避免区域设置干扰）
    try:
        return int(s)
    except ValueError:
        pass
    try:
        return float(s)
    except ValueError:
        pass
    return s


def _lines(text):
    """行结构化：(缩进, 内容, 行号)；剔除空行与整行注释。"""
    out = []
    for i, raw in enumerate(text.replace('\uFEFF', '').splitlines()):
        raw = raw.rstrip()
        if not raw.strip() or raw.strip().startswith('#'):
            continue
        content = raw.lstrip(' ')
        out.append((len(raw) - len(content), content, i + 1))
    return out


class _Parser:
    """递归下降解析器：映射块 / 序列块。"""

    def __init__(self, lines):
        self.lines = lines

    def parse(self):
        """入口：从第 0 行、以其缩进为基准解析整个文档。"""
        if not self.lines:
            return None
        idx = 0
        val, _ = self._block(0, self.lines[0][0])
        return val

    def _block(self, idx, indent):
        """块分发：按首行形态决定映射或序列，返回 (值, 下一行号)。"""
        if self.lines[idx][1].startswith('- ') or self.lines[idx][1] == '-':
            return self._seq(idx, indent)
        return self._pairs(idx, indent)

    def _pairs(self, idx, indent):
        """键值对块：固定缩进的一组 key: value。"""
        out = {}
        while idx < len(self.lines):
            ind, content, lineno = self.lines[idx]
            if ind != indent:
                break
            if content.startswith('- '):
                break
            key, val_txt = self._split_kv(content, lineno)
            idx += 1
            if val_txt == '':
                # 值为空：取更深缩进的子块；无更深缩进则为 None
                if idx < len(self.lines) and self.lines[idx][0] > indent:
                    out[key], idx = self._block(idx, self.lines[idx][0])
                else:
                    out[key] = None
            else:
                out[key] = _scalar(val_txt)
        return out, idx

    def _seq(self, idx, indent):
        """序列块：固定缩进的 '- ' 项列表。"""
        arr = []
        while idx < len(self.lines):
            ind, content, _ = self.lines[idx]
            if ind != indent or not content.startswith('- '):
                break
            rest = content[2:].strip()
            idx += 1
            if rest == '':
                # '- ' 后为空：子块位于更深缩进
                if idx < len(self.lines) and self.lines[idx][0] > indent:
                    val, idx = self._block(idx, self.lines[idx][0])
                    arr.append(val)
                else:
                    arr.append(None)
                continue
            if ':' in rest and self._looks_like_kv(rest):
                # '- key: value'：序列项为映射；首对在 dash 行，后续键在 indent+2
                key, val_txt = self._split_kv(rest, self.lines[idx - 1][2])
                item = {}
                if val_txt == '':
                    if idx < len(self.lines) and self.lines[idx][0] > indent + 1:
                        item[key], idx = self._block(idx, self.lines[idx][0])
                    else:
                        item[key] = None
                else:
                    item[key] = _scalar(val_txt)
                more, idx = self._pairs(idx, indent + 2)
                item.update(more)
                arr.append(item)
            else:
                arr.append(_scalar(rest))
        return arr, idx

    @staticmethod
    def _looks_like_kv(s):
        """判断字符串是否形如 key: value（key 为 ASCII 标识符）。"""
        head = s.split(':', 1)[0]
        return head != '' and all(c.isalnum() or c in '_.' or c == '-' for c in head)

    @staticmethod
    def _split_kv(content, lineno):
        """拆分 key: value；不合法时抛异常（带行号）。"""
        head, sep, tail = content.partition(':')
        if not sep or not head or not all(c.isalnum() or c in '_.' or c == '-' for c in head):
            raise ValueError('YAML 映射行无法解析（第 {} 行）: {}'.format(lineno, content))
        return head.strip(), tail.strip()


def load(text):
    """解析 YAML 子集文本，返回 dict / list / 标量 / None。"""
    return _Parser(_lines(text)).parse()


def load_file(path):
    """读取 YAML 文件并解析（UTF-8，兼容 BOM）。"""
    with open(path, 'r', encoding='utf-8-sig') as f:
        return load(f.read())
