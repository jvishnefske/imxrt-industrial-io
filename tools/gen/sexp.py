"""Minimal KiCad s-expression reader/writer (no third-party deps)."""

import re

_TOK = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))')


class Sym(str):
    """Bare (unquoted) atom."""


def parse(text):
    stack, cur = [], []
    pos = 0
    text = text.rstrip()
    while pos < len(text):
        m = _TOK.match(text, pos)
        if not m:
            raise ValueError(f"bad sexp at {pos}")
        pos = m.end()
        o, c, s, a = m.groups()
        if o:
            stack.append(cur)
            cur = []
        elif c:
            if not stack:
                raise ValueError(f"unbalanced parentheses: unexpected ')' at {pos - 1}")
            done, cur = cur, stack.pop()
            cur.append(done)
        elif s is not None:
            cur.append(s.replace('\\"', '"').replace("\\\\", "\\"))
        else:
            cur.append(Sym(a))
    if stack:
        raise ValueError("unbalanced parentheses")
    return cur[0] if len(cur) == 1 else cur


def q(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def num(v):
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def find(node, tag):
    """All direct children lists whose head is `tag`."""
    return [c for c in node if isinstance(c, list) and c and c[0] == tag]


def find1(node, tag):
    r = find(node, tag)
    return r[0] if r else None


def walk(node, tag):
    """Recursively yield all lists with head `tag`."""
    if isinstance(node, list):
        if node and node[0] == tag:
            yield node
        for c in node:
            yield from walk(c, tag)
