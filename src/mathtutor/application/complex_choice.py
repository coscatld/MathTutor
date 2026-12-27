"""Small exact Gaussian-rational tool for unambiguous high-school choice questions."""
import ast
import re
from dataclasses import dataclass
from fractions import Fraction as F


@dataclass(frozen=True)
class _G:
    a: F = F(0)
    b: F = F(0)

    def __post_init__(self):
        if max(max(x.numerator.bit_length(), x.denominator.bit_length()) for x in (self.a, self.b)) > 512:
            raise ValueError

    def __add__(self, y):
        return _G(self.a + y.a, self.b + y.b)

    def __neg__(self):
        return _G(-self.a, -self.b)

    def __mul__(self, y):
        return _G(self.a * y.a - self.b * y.b, self.a * y.b + self.b * y.a)

    def norm2(self):
        return self.a**2 + self.b**2

    def conj(self):
        return _G(self.a, -self.b)

    def __truediv__(self, y):
        d = y.norm2()
        return self * _G(y.a / d, -y.b / d)


_ZERO, _ONE, _I = _G(), _G(F(1)), _G(F(0), F(1))


def _clean(s):
    s = re.sub(r"\\(?:mathrm|mathit)\{([iz])\}", r"\1", s)
    s = re.sub(r"\\(?:overline|bar)(?:\{z\}|z)", "Z", s)
    s = re.sub(r"\\(?:times|cdot)|[×·]", "*", s)
    s = re.sub(r"\\d?frac\{(\d*√(?:\{\d+\}|\d))\}\{(\d+)\}", r"\1/\2", s)
    for _ in range(4):
        s = re.sub(r"\\d?frac\{([^{}]+)\}\{([^{}]+)\}", r"((\1)/(\2))", s)
    return s.replace(r"\vert", "|")


def _parse(text, z=None):
    """Reduce only affine expressions to (coefficient of z, constant)."""
    if not re.fullmatch(r"[0-9izZ()+*/^-]{1,144}", text):
        raise ValueError
    if re.search(r"\d{13}|\*\*|/\d+[izZ(]|\)/\(\d+\)\^", text):
        raise ValueError
    text = re.sub(r"(?<=[\dizZ)])(?=[izZ(])", "*", text).replace("^", "**")
    # Parse syntax only. The walker below accepts no calls, attributes or indexing.
    root = ast.parse(text, mode="eval").body
    if sum(1 for _ in ast.walk(root)) > 90:
        raise ValueError

    def affine(node):
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return _ZERO, _G(F(node.value))
        if isinstance(node, ast.Name):
            if node.id == "i":
                return _ZERO, _I
            if node.id == "z":
                return (_ONE, _ZERO) if z is None else (_ZERO, z)
            if node.id == "Z" and z is not None:
                return _ZERO, z.conj()
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            a, b = affine(node.operand)
            return (-a, -b) if isinstance(node.op, ast.USub) else (a, b)
        if isinstance(node, ast.BinOp):
            a, b = affine(node.left)
            c, d = affine(node.right)
            if isinstance(node.op, ast.Add):
                return a + c, b + d
            if isinstance(node.op, ast.Sub):
                return a + (-c), b + (-d)
            if isinstance(node.op, ast.Mult) and _ZERO in (a, c):
                return a * d + b * c, b * d
            if isinstance(node.op, ast.Div) and c == _ZERO:
                return a / d, b / d
            if isinstance(node.op, ast.Pow) and a == _ZERO and isinstance(node.right, ast.Constant):
                if 1 <= node.right.value <= 16:
                    result = _ONE
                    for _ in range(node.right.value):
                        result = result * b
                    return _ZERO, result
        raise ValueError

    return affine(root)


def _value(s, z=None):
    a, b = _parse(s, z)
    if a != _ZERO or (z is None and re.search("[zZ]", s)):
        raise ValueError
    return b


def _absolute_match(s, squared):
    m = re.fullmatch(r"([+-]?)(\d{0,8})√(?:\{(\d{1,8})\}|(\d{1,8}))(?:/(\d{1,8}))?", s)
    if m:
        q = F(int(m[2] or 1), int(m[5] or 1))**2 * int(m[3] or m[4])
        return (m[1] != "-" or not q) and q == squared
    m = re.fullmatch(r"√\{\((\d{1,8})\)/\((\d{1,8})\)\}", s)
    if m:
        return F(int(m[1]), int(m[2])) == squared
    x = _value(s)
    return not x.b and x.a >= 0 and x.a**2 == squared


def _point(s):
    m = re.fullmatch(r"(?:[A-Z])?\(([^,]+),([^,]+)\)", s)
    if not m:
        raise ValueError
    x, y = map(_value, m.groups())
    if x.b or y.b:
        raise ValueError
    return _G(x.a, y.a)


def _matches(s, options):
    if "Z" in s:
        return None  # Z is reserved for explicitly marked conjugates.
    s = _clean(s).strip("。?？")
    s = re.sub(r"\((?:其中)?i[为是]虚数单位\)|,其中i[为是]虚数单位$", "", s)
    options = [_clean(v) for v in options]
    if "i" not in s or "Z" in "".join(options):
        return None
    s = re.sub(r"^(?:已知|若|设|令|求|在复平面[内上],?|i[为是]虚数单位,?|则|复数|满足)+", "", s)
    s = re.sub(r"^z满足", "", s)
    s = re.sub(r"(?:的|所)?对应点", "对应的点", s)
    s = re.sub(r"对应的点(?:所在的?象限|在第几象限|位于第几象限)", "对应的点所在的象限", s)
    s = re.sub(r"(?:z的|其)?共轭复数Z", "Z", s)
    s = re.sub(r"(?:等于|为多少|是多少|为|是|=)$", "", s)
    parts = re.split(r",(?:则|求)?|则|的复数(?=z)", s)
    if len(parts) > 2:
        return None
    query = re.sub(r"^(?:复数|求)", "", parts[-1])
    suffix = re.search(r"(?:的)?(实部|虚部|共轭复数|共轭|模|模长|"
                       r"(?:在复平面[内上])?(?:所)?对应的点(?:的坐标|位于|所在的象限|在)?)$", query)
    kind = suffix[1] if suffix else ""
    if suffix:
        query = query[:suffix.start()]
    z = None
    if len(parts) == 2 or "=" in query:
        equation = parts[0] if len(parts) == 2 else query
        left, right = equation.split("=")
        a, b = _parse(left)
        c, d = _parse(right)
        z = (d + (-b)) / (a + (-c))
        if len(parts) == 1:
            query = "z"
    if z is not None:
        query = re.sub(r"^z的共轭复数$", "Z", query)
        if query == "其" and kind:
            query = "z"
        if not re.search("[zZ]", query):
            return None
    bar = re.fullmatch(r"\\(?:bar|overline)\{([^{}]+)\}", query)
    if bar and not kind:
        kind, query = "共轭", bar[1]
    if re.fullmatch(r"\|[^|]+\|", query) and not kind:
        kind, query = "模", query[1:-1]
    target = _value(query, z)
    if kind in ("模", "模长"):
        return [_absolute_match(v, target.norm2()) for v in options]
    if "对应的点" in kind:
        labels = [re.fullmatch(r"第([一二三四])象限", v) for v in options]
        if all(labels):
            if not target.a or not target.b or kind.endswith("坐标"):
                return None
            name = ("一" if target.a > 0 else "二") if target.b > 0 else ("四" if target.a > 0 else "三")
            return [m[1] == name for m in labels]
        if kind.endswith("象限"):
            return None
        return [_point(v) == target for v in options]
    if kind in ("实部", "虚部"):
        target = _G(target.a if kind == "实部" else target.b)
    if kind in ("共轭", "共轭复数"):
        target = target.conj()
    return [_value(v) == target for v in options]


def complex_matches(s: str, options: list[str]) -> list[bool] | None:
    """Input is already normalized by choice_math. Unsupported forms fail closed."""
    if len(options) != 4 or len(s) > 320 or any(len(v) > 128 for v in options):
        return None
    try:
        result = _matches(s, options)
        return result if result and result.count(True) == 1 else None
    except (ArithmeticError, ValueError, SyntaxError, RecursionError):
        return None
