# test/*.py 의 시험마다 클록 발생기를 켜는 횟수의 상한을 세는 도구: 변수의 class 를 대입문에서 추정하고, class 를 모르는 .start() 는 따로 알림
# usage: python3 -I multi_clock_scan3.py <test dir>
import ast, os, sys
INF = 99; F = (ast.FunctionDef, ast.AsyncFunctionDef); d = sys.argv[1]
mods = {f[:-3]: ast.parse(open(os.path.join(d, f), encoding='utf8').read()) for f in sorted(os.listdir(d)) if f.endswith('.py')}
funcs, classes, imp, modimp, unknown = {}, {}, {}, {}, {}
for m, t in mods.items():
    imp[m] = {}; modimp[m] = {}
    for n in ast.walk(t):
        if isinstance(n, ast.ImportFrom) and n.module:
            for a in n.names: imp[m][a.asname or a.name] = (n.module.split('.')[-1], a.name)
        if isinstance(n, ast.Import):
            for a in n.names: modimp[m][a.asname or a.name] = a.name.split('.')[-1]
    for n in t.body:
        if isinstance(n, F): funcs[(m, n.name)] = n
        if isinstance(n, ast.ClassDef): classes[(m, n.name)] = n
def res(m, name, table, depth=0):
    if (m, name) in table: return (m, name)
    if name in imp.get(m, {}) and depth < 6: return res(imp[m][name][0], imp[m][name][1], table, depth + 1)
def rescls(m, e):
    if isinstance(e, ast.Name): return res(m, e.id, classes)
    if isinstance(e, ast.Attribute) and isinstance(e.value, ast.Name) and e.value.id in modimp[m]: return res(modimp[m][e.value.id], e.attr, classes)
def method(c, name, depth=0):
    if c is None or depth > 6: return None
    for k in classes[c].body:
        if isinstance(k, F) and k.name == name: return (c, k)
    for b in classes[c].bases:
        r = method(rescls(c[0], b), name, depth + 1)
        if r: return r
retcls = {}
def rtype(m, fn, depth=0):
    k = id(fn)
    if k in retcls: return retcls[k]
    retcls[k] = None; ty = types(m, fn, None, depth + 1)
    for n in ast.walk(fn):
        if isinstance(n, ast.Return) and n.value is not None:
            v = n.value.elts[0] if isinstance(n.value, ast.Tuple) and n.value.elts else n.value
            c = etype(m, v, ty, depth + 1)
            if c: retcls[k] = c; break
    return retcls[k]
def etype(m, e, ty, depth=0):
    if isinstance(e, ast.Await): e = e.value
    if isinstance(e, ast.Name): return ty.get(e.id)
    if isinstance(e, ast.Attribute) and isinstance(e.value, ast.Name) and e.value.id == 'self': return ty.get('self.' + e.attr)
    if isinstance(e, ast.Call):
        c = rescls(m, e.func)
        if c: return c
        if depth < 6:
            if isinstance(e.func, ast.Name):
                f = res(m, e.func.id, funcs)
                if f: return rtype(f[0], funcs[f], depth)
            if isinstance(e.func, ast.Attribute):
                c = etype(m, e.func.value, ty, depth + 1); k = method(c, e.func.attr) if c else None
                if k: return rtype(k[0][0], k[1], depth)
def types(m, fn, cls, depth=0):
    ty = {'self': cls} if cls else {}
    if cls:
        for k in classes[cls].body:
            if isinstance(k, F):
                for n in ast.walk(k):
                    if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call):
                        for t in n.targets:
                            if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == 'self':
                                c = rescls(m, n.value.func)
                                if c: ty['self.' + t.attr] = c
    for _ in range(2):
        for n in ast.walk(fn):
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    if isinstance(t, ast.Name):
                        c = etype(m, n.value, ty, depth)
                        if c: ty[t.id] = c
                    if isinstance(t, ast.Tuple) and t.elts and isinstance(t.elts[0], ast.Name):
                        v = n.value.elts[0] if isinstance(n.value, ast.Tuple) and n.value.elts else n.value
                        c = etype(m, v, ty, depth)
                        if c: ty[t.elts[0].id] = c
    return ty
memo, busy = {}, set()
def body(m, fn, cls):
    k = (id(fn), cls)
    if k in memo: return memo[k]
    if k in busy: return 0
    busy.add(k); ty = types(m, fn, cls); nest = {x.name: x for x in ast.walk(fn) if isinstance(x, F) and x is not fn}
    r = min(INF, block(m, fn.body, ty, nest, cls)); busy.discard(k); memo[k] = r
    return r
def call(m, c, ty, nest, cls):
    f = c.func
    if isinstance(f, ast.Name):
        if f.id == '_hand_clock': return 0
        if f.id in nest: return body(m, nest[f.id], cls)
        r = res(m, f.id, funcs)
        if r: return 1 if r == ('test', 'start_clock') else body(r[0], funcs[r], None)
        c2 = res(m, f.id, classes); k = method(c2, '__init__') if c2 else None
        return body(k[0][0], k[1], c2) if k else 0
    if isinstance(f, ast.Attribute):
        s = ast.unparse(f.value)
        if f.attr == 'start' and (s.startswith('Clock(') or 'Clock(' in s): return 1
        if isinstance(f.value, ast.Name) and f.value.id in modimp[m]:
            r = res(modimp[m][f.value.id], f.attr, funcs)
            if r: return 1 if r == ('test', 'start_clock') else body(r[0], funcs[r], None)
        if s == 'super()' and cls:
            for b in classes[cls].bases:
                k = method(rescls(cls[0], b), f.attr)
                if k: return body(k[0][0], k[1], cls)
            return 0
        t = etype(m, f.value, ty)
        if t:
            k = method(t, f.attr); return body(k[0][0], k[1], t) if k else 0
        if f.attr == "start": unknown[(m, c.lineno, s)] = 1; return 1
    return 0
def expr(m, n, *a):
    t = sum(call(m, c, *a) for c in ast.walk(n) if isinstance(c, ast.Call))
    if t and any(isinstance(c, (ast.ListComp, ast.GeneratorExp, ast.DictComp)) and any(isinstance(x, ast.Call) and call(m, x, *a) for x in ast.walk(c)) for c in ast.walk(n)): t = INF
    return t
def block(m, stmts, *a):
    t = 0
    for s in stmts:
        if isinstance(s, (ast.For, ast.AsyncFor, ast.While)): t += INF if block(m, s.body, *a) else 0
        elif isinstance(s, ast.If): t += expr(m, s.test, *a) + max(block(m, s.body, *a), block(m, s.orelse, *a))
        elif isinstance(s, (ast.With, ast.AsyncWith)): t += block(m, s.body, *a) + sum(expr(m, i.context_expr, *a) for i in s.items)
        elif isinstance(s, ast.Try): t += block(m, s.body, *a) + sum(block(m, h.body, *a) for h in s.handlers) + block(m, s.finalbody, *a)
        elif isinstance(s, F + (ast.ClassDef,)): pass
        else: t += expr(m, s, *a)
    return t
n = zero = 0; out = []
for (m, name), node in sorted(funcs.items()):
    if any('cocotb.test' in ast.unparse(x) or 'parametrize' in ast.unparse(x) for x in node.decorator_list):
        n += 1; c = body(m, node, None)
        if c > 1: out.append((m, node.lineno, name, 'loop' if c >= INF else c))
        if c == 0: zero += 1; out.append((m, node.lineno, name, 'none?'))
for o in out: print(*o, sep='\t')
print('tests', n, 'more than one', sum(o[3] != 'none?' for o in out), 'no start seen', zero, 'unknown .start() receivers', len(unknown), file=sys.stderr)
for k in list(unknown)[:60]: print('unknown', *k, file=sys.stderr)
