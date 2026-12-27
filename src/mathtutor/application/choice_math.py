"""Conservative, exact tools for explicit four-option answer requests."""
import math
import re
from fractions import Fraction as F

from .bounded_calculus import _parse_polynomial
from .complex_choice import complex_matches

_LABEL = re.compile(r"(?m)^[ \t]*([ABCD])[.．、:：)]\s*")
_DIRECT = re.compile(
    r"(?:请)?(?:直接给出最终答案[。.]?)?只(?:需|要)?(?:输出|给出|回答|返回|答)"
    r"(?:正确选项的)?(?:一个)?(?:大写)?(?:选项)?(?:的)?(?:大写)?字母"
    r"(?:\s*A、B、C\s*或\s*D)?(?:[，,]不要解释)?[。.！!]?"
    r"|(?:please\s+)?(?:answer|respond|return|output)\s+(?:with\s+)?only\s+"
    r"(?:a\s+|one\s+)?(?:single\s+)?(?:capital\s+)?letter[.!]?", re.I)


def _split(text: str):
    if len(text) > 4096:
        return None
    labels = list(_LABEL.finditer(text))
    if "".join(m[1] for m in labels) != "ABCD":
        return None
    tail = [s.strip() for s in text[labels[-1].end():].splitlines() if s.strip()]
    if len(tail) != 2 or not _DIRECT.fullmatch(tail[1].strip()):
        return None
    choices = [text[a.end():b.start()].strip() for a, b in zip(labels, labels[1:])] + [tail[0]]
    if any("\n" in c or re.search(r"(?:^|\s)[E-H][.．、:：)]", c) for c in choices):
        return None
    if all(choices) and text[:labels[0].start()].strip():
        return text[:labels[0].start()].strip(), choices
    return None


def is_choice_request(text: str) -> bool:
    return _split(text) is not None


def _normalize(text: str) -> str:
    text = text.replace("²", "^2").replace("³", "^3").translate(str.maketrans("（），−：", "(),-:"))
    text = re.sub(r"[\s$]|\\(?:quad|left|right)", "", text)
    text = re.sub(r"\\(?:d?frac)\{([-\d+x]+)\}\{([-\d+x]+)\}", r"(\1)/(\2)", text)
    text = re.sub(r"\^\{(\d+)\}", r"^\1", text)
    return text.replace("\\pi", "π").replace("\\sqrt", "√")


def _number(s: str) -> F:
    s = re.sub(r"^\(([+-]?\d+)\)/\((\d+)\)$", r"\1/\2", s)
    if not re.fullmatch(r"[-+]?\d{1,12}(?:/\d{1,12}|\.\d{1,10})?", s):
        raise ValueError("non-numeric option")
    return F(s)


def _eval(p, x, order=0):
    return sum((v * math.prod(range(k-order+1, k+1)) * x**(k-order)
                for k, v in p.items() if k >= order), F(0))


def _at(source, x, order):
    """Taylor coefficients of a rational function at a regular point."""
    ratio = re.fullmatch(r"\(([^()]+)\)/\(([^()]+)\)", source)
    if not ratio:
        return _eval(_parse_polynomial(source, "x"), x, order)
    top, bot = [_parse_polynomial(term, "x") for term in ratio.groups()]
    coeff = []
    den = _eval(bot, x)
    for i in range(order+1):
        numerator = _eval(top, x, i) / math.factorial(i)
        subtract = sum(coeff[i-k]*_eval(bot, x, k)/math.factorial(k) for k in range(1, i+1))
        coeff.append((numerator - subtract)/den)
    return coeff[-1] * math.factorial(order)


_N = r"(-?\d{1,7}(?:/\d{1,7})?)"
_FUNC = r"(?:求|已知|设|给定)?(?:曲线|函数)?(?:y|f\(x\))=([x\d+*^./()-]{1,150})"


def _calculus(s):
    match = re.fullmatch(_FUNC + r"[,。]?在(?:点)?x=" + _N +
                         r"(?:处|时)(?:的)?(切线斜率|[一二三]?阶?导数)(?:是多少|为多少)?", s)
    if match:
        return _at(match[1], F(match[2]), {"二": 2, "三": 3}.get(match[3][0], 1))
    match = re.fullmatch(r"求(?:函数)?(?:(?:f\(x\)|y)=)?([x\d+*^./()-]{1,150})从(?:x=)?" +
                         _N + r"到(?:x=)?" + _N + r"的定积分", s)
    if match:
        lo, hi = map(F, match.groups()[1:])
        poly = _parse_polynomial(match[1], "x")
        return sum(v*(hi**(k+1) - lo**(k+1))/(k+1) for k, v in poly.items())
    match = re.fullmatch(r"求x(?:趋于|→)" + _N + r"时\(([^()]+)\)/\(([^()]+)\)的极限", s)
    if match:
        x = F(match[1])
        p, q = [_parse_polynomial(v, "x") for v in match.groups()[1:]]
        for i in range(13):
            a, b = _eval(p, x, i), _eval(q, x, i)
            if b:
                return a / b
            if a:
                break
    return None


def _matrix(text):
    rows = [list(map(_number, row.split(","))) for row in text[2:-2].split("],[")]
    if not 1 <= len(rows) <= 5 or not 1 <= len(rows[0]) <= 5 or any(len(r) != len(rows[0]) for r in rows):
        raise ValueError("invalid matrix")
    return rows


def _mul(a, b):
    if len(a[0]) != len(b):
        raise ValueError("matrix shape")
    return [[sum(x*y for x, y in zip(row, col)) for col in zip(*b)] for row in a]


def _inverse_and_det(a):
    n = len(a)
    if len(a[0]) != n:
        raise ValueError("non-square matrix")
    m = [r + [F(i == j) for j in range(n)] for i, r in enumerate(a)]
    det = F(1)
    for i in range(n):
        pivot = next((r for r in range(i, n) if m[r][i]), None)
        if pivot is None:
            return None, F(0)
        if pivot != i:
            m[pivot], m[i] = m[i], m[pivot]
            det = -det
        d = m[i][i]
        det *= d
        m[i] = [v/d for v in m[i]]
        for k in range(n):
            if i != k:
                m[k] = [v - m[k][i]*u for u, v in zip(m[i], m[k])]
    return [row[n:] for row in m], det


_MAT = r"(\[\[[-+0-9.,/\[\]]{1,240}\]\])"
_INDEX = r"第([1-5])行第([1-5])列(?:的)?元素"


def _linear(s):
    m = re.fullmatch(r"求(?:实)?矩阵" + _MAT + r"的(行列式|迹)", s)
    if m:
        a = _matrix(m[1])
        _, det = _inverse_and_det(a)
        return det if m[2] == "行列式" else sum(row[i] for i, row in enumerate(a))
    m = re.fullmatch(r"(?:设|令|已知)A=" + _MAT + r"(?:,B=" + _MAT +
                     r")?[,。]求(A(?:\^\d{1,2}|的逆矩阵|B)?)的(?:(迹)|" + _INDEX + ")", s)
    if m:
        a = _matrix(m[1])
        op = m[3]
        if op == "AB" and m[2]:
            a = _mul(a, _matrix(m[2]))
        elif op == "A的逆矩阵":
            a, _ = _inverse_and_det(a)
            if a is None:
                return None
        elif op.startswith("A^") and len(a) == len(a[0]) and 1 <= int(op[2:]) <= 16:
            base = a
            for _ in range(int(op[2:])-1):
                a = _mul(a, base)
        elif op != "A":
            return None
        if m[4]:
            return sum(row[i] for i, row in enumerate(a)) if len(a) == len(a[0]) else None
        return a[int(m[5])-1][int(m[6])-1]
    v = r"\(([-\d,/]{1,100})\)"
    m = re.fullmatch(r"(?:在标准欧氏空间中,)?(?:求)?向量" + v + r"(与|在)(?:向量)?" + v +
                     r"(的内积|所张成的直线上的正交投影的长度平方)(?:是多少)?", s)
    if m:
        a, b = [list(map(_number, z.split(","))) for z in [m[1], m[3]]]
        if len(a) == len(b):
            dot = sum(x*y for x, y in zip(a, b))
            return dot if m[4] == "的内积" else dot**2/sum(y*y for y in b)
    return None


def _basic(s):
    m = re.fullmatch(r"(?:已知)?等差数列(?:的)?首项为" + _N + ",公差为" + _N + r"[,。]求前(\d{1,5})项(?:的)?和", s)
    if m and int(m[3]) > 0:
        a, d, n = map(F, m.groups())
        return n*(2*a+(n-1)*d)/2
    m = re.fullmatch(r"(?:在)?平面(?:内|上)A=\(" + _N + "," + _N + r"\),B=\(" + _N + "," + _N +
                     r"\)[,。]求(?:线段)?AB(?:长度|长)的平方", s)
    if m:
        x, y, a, b = map(F, m.groups())
        return (x-a)**2 + (y-b)**2
    m = re.fullmatch(r"原有(\d{1,6})个观测值,均值为" + _N +
                     r"。加入两个新观测值" + _N + "和" + _N + r"后,均值(?:是多少|为多少)", s)
    if m and int(m[1]) > 0:
        n, old, a, b = map(F, m.groups())
        return (n*old+a+b)/(n+2)
    m = re.fullmatch(r"随机变量X和Y(?:相互)?独立,方差分别为" + _N + "和" + _N +
                     r"[,。]求" + _N + r"X\+" + _N + "Y的方差", s)
    if m:
        vx, vy, a, b = map(F, m.groups())
        if min(vx, vy) >= 0:
            return vx*a*a+vy*b*b
    m = re.fullmatch(r"(?:盒|袋)内有(\d{1,6})个红球和(\d{1,6})个白球。随机不放回抽取2球,两个球颜色(不同|相同)的概率(?:是多少)?", s)
    if m:
        a, b = map(int, m.groups()[:2])
        p = F(2*a*b, (a+b)*(a+b-1))
        return p if m[3] == "不同" else 1-p
    return None



def _advanced(s):
    # Repeated differentiation of y' + a y = P(x) at a supplied initial value.
    m = re.fullmatch(r"(?:满足|已知|设)y'\+(\d{1,6})y=([x\d+*^./()-]{1,100})且y\(" + _N + r"\)=" + _N +
                     r"(?:的函数y|[,。]求y)在" + _N + r"处的([一二三四五六])阶导数(?:是多少)?", s)
    if m and F(m[3]) == F(m[5]):
        a, p, x, value = F(m[1]), _parse_polynomial(m[2], "x"), F(m[3]), F(m[4])
        for k in range("一二三四五六".index(m[6])+1):
            value = _eval(p, x, k) - a*value
        return value
    m = re.fullmatch(r"求(?:实对称)?矩阵" + _MAT + r"的(最大|最小)特征值", s)
    if m:
        a = _matrix(m[1])
        if len(a) == len(a[0]) == 2 and a[0][1] == a[1][0]:
            b, d = a[0]
            c = a[1][1]
            delta = (b-c)**2+4*d*d
            root = F(math.isqrt(delta.numerator), math.isqrt(delta.denominator))
            if root**2 == delta:
                return (b+c+(root if m[2] == "最大" else -root))/2
    # Normal equations, full column rank. A singular Gram matrix requires a different method.
    m = re.fullmatch(r"(?:给定|设)(?:实)?矩阵A=" + _MAT + r"和列向量b=\(([-\d,/]{1,100})\)\^T。"
                     r"求(?:所有实列向量x中)?\|\|Ax-b\|\|_2\^2的最小值", s)
    if m:
        a, b = _matrix(m[1]), [[_number(t)] for t in m[2].split(",")]
        at = [list(r) for r in zip(*a)]
        inv, _ = _inverse_and_det(_mul(at, a))
        if inv and len(a) == len(b):
            predicted = _mul(a, _mul(inv, _mul(at, b)))
            return sum((x[0]-y[0])**2 for x, y in zip(predicted, b))
    m = re.fullmatch(r"(?:已知|设)?(?:在)?实数约束x\+y=" + _N + r"下,求二次型" + _N +
                     r"x\^2\+" + _N + r"y\^2的最小值", s)
    if m:
        c, a, b = map(F, m.groups())
        if a+b > 0:
            return c*c*a*b/(a+b)
    m = re.fullmatch(r"(?:从)?(\d{1,3})名男生和(\d{1,3})名女生中选出(\d{1,3})人组成小组,"
                     r"要求至少有一名(男|女)生。共有多少种不同的选法", s)
    if m:
        boys, girls, n = map(int, m.groups()[:3])
        return math.comb(boys+girls, n)-math.comb(girls if m[4] == "男" else boys, n)
    m = re.fullmatch(r"锐角([αβθ])满足tan\1=" + _N + r",求(sin|cos|tan)\(2\1\)", s)
    if m and F(m[2]) > 0:
        t = F(m[2])
        if m[3] == "tan":
            return 2*t/(1-t*t)
        return (2*t if m[3] == "sin" else 1-t*t)/(1+t*t)
    return None


def _tangent(s, options):
    m = re.fullmatch(_FUNC + r"在点\(" + _N + "," + _N + r"\)处的切线方程(?:为|是)?", s)
    if not m:
        return None
    x, y = F(m[2]), F(m[3])
    if _at(m[1], x, 0) != y:
        return None
    slope = _at(m[1], x, 1)
    target = {k: v for k, v in enumerate([y-slope*x, slope]) if v}
    if not all(re.fullmatch(r"y=[x\d+*^./()-]{1,140}", o) for o in options):
        return None
    return [_parse_polynomial(o[2:], "x") == target for o in options]


def _sphere(s, options):
    """Compare positive squared coefficients of π, preserving any length scale."""
    box = re.fullmatch(r"(?:设|已知)?长方体的长、宽、高分别为([1-9]\d{0,4}a?|a)、([1-9]\d{0,4}a?|a)、"
                       r"([1-9]\d{0,4}a?|a),(?:其)?顶点都在(?:一|同一)个?球面上,则该球的表面积为", s)
    cube = re.fullmatch(r"(体积|棱长)为(\d{1,9})的正方体的顶点都在同一球面上,则该球面的表面积为", s)
    cut = re.fullmatch(r"平面(\\[a-z]+)截球(\\mathrm\{[A-Z]\}|[A-Z])的球面所得圆的半径为"
                       r"(\d{1,5}|√\{\d{1,5}\}),球心\2到平面\1的距离为"
                       r"(\d{1,5}|√\{\d{1,5}\}),则此球的(体积|表面积)为", s)
    unit = ""
    if box:
        units = {v.endswith("a") for v in box.groups()}
        if len(units) != 1:
            return None
        unit = "a^2" if True in units else ""
        squared = sum(int(v.rstrip("a") or "1")**2 for v in box.groups())**2
    elif cube:
        length = int(cube[2])
        if cube[1] == "体积":
            side = round(length**(1/3))
            if side**3 != length:
                return None
            length = side
        squared = (3*length*length)**2
    elif cut:
        def square(v):
            return int(v[2:-1]) if v.startswith("√") else int(v)**2
        if not square(cut[3]):
            return None
        r2 = square(cut[3]) + square(cut[4])
        squared = (4*r2)**2 if cut[5] == "表面积" else F(16*r2**3, 9)
    else:
        return None
    matches = []
    for o in options:
        m = re.fullmatch(r"(?:(\d{1,9})|\((\d{1,9})\)/\((\d{1,9})\))?(?:√\{(\d{1,9})\})?π" +
                         re.escape(unit), o)
        if not m:
            return None
        coefficient = F(int(m[1] or m[2] or 1), int(m[3] or 1))
        matches.append(coefficient**2 * int(m[4] or 1) == squared)
    return matches if squared > 0 else None


def solve_choice(text: str) -> str | None:
    """Require a complete supported stem, four parsed choices and one match."""
    parts = _split(text)
    if not parts:
        return None
    stem, raw = parts
    if re.search(r"/\s*[-+]?\d+\s*[a-zA-Z(]", stem):
        return None
    if re.search(r"\d\s+\d", stem) or any(re.search(r"\d\s+\d", o) for o in raw):
        return None
    s = re.sub(r"^\d{1,3}[.．](?!\d)(?:\(\d+分\))?", "", _normalize(stem))
    s = re.sub(r"\(\)?$", "", s.rstrip("？?。"))
    options = [_normalize(o) for o in raw]
    try:
        matches = _tangent(s, options) or _sphere(s, options) or complex_matches(s, options)
        if matches is None:
            numbers = [_number(o) for o in options]
            for operation in (_calculus, _linear, _basic, _advanced):
                value = operation(s)
                if value is not None:
                    matches = [n == value for n in numbers]
                    break
        if matches and matches.count(True) == 1:
            return "ABCD"[matches.index(True)]
    except (ArithmeticError, ValueError, IndexError, RecursionError):
        pass
    return None
