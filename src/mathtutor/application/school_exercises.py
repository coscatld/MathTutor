"""Local reasoning on explicit mathematical objects, independent of question IDs."""
from fractions import Fraction
from itertools import combinations, product
from math import comb
import re

from .bounded_calculus import UnsupportedCalculus, _parse_polynomial
from .solid_math import cross, dot, sub


def exercise_prompt(text: str) -> bool:
    """Recognise mathematical requests without treating a numbered list as homework."""
    if not text or len(text) > 12000 or text.lstrip().startswith(">"):
        return False
    s = re.sub(r"\s+", "", text)
    if re.search(r"(?:切线方程|切线斜率|切线的斜率|处的切线)", s) and re.search(r"(?:y|[fgh]\(x\))=", s):
        return True
    if re.search(r"概率(?:是|为|有多大|是多少)|选法共有|安排方法共有", s) and re.search(
            r"(?:随机|任选|任取|等可能|抽取|选[出取]?\d|不同的[选排]|概率[为是]0\.)", s):
        return True
    if not re.match(r"^(?:第?\d{1,3}[.．、题]|[（(]\d{1,3}[)）]|【例\d+】)", s):
        return False
    # Require both subject matter and a mathematical condition, task or choice.
    topic = re.search(
        r"函数|切线|斜率|极值|方程|数列|不等式|导数|单调|集合|抛物线|椭圆|双曲线|圆锥|几何体|"
        r"向量|正视图|复数|命题|坐标|三角形|棱锥|棱柱|正方体|圆柱|球体|平面|概率|抽样|频率|"
        r"分布列|期望|方差|直方图|正态分布|中位数|平均数|排列|组合|最[大少小]值", s)
    return bool(topic and re.search(r"已知|若|则|求|证明|设|为|是|多少|共有|可以|[=$]|[AＡ][.．]", s))


_NUMBER = r"[+-]?(?:\d{1,6}(?:\.\d{1,6})?|\d{1,6}/\d{1,6})"
_POINT = re.compile(rf"在(?:点|横坐标为)?(?:[A-Z])?(?:\(({_NUMBER}),({_NUMBER})\)|(?:x=)?({_NUMBER}))处?的?切线")
_AFFINE_LOG = re.compile(r"([+-]?\d{0,5})\*?ln(?:x|\(x\))([+-]\d{1,5})?")
_QUOTIENT = re.compile(r"\(([^()]+)\)/\(([^()]+)\)")


def _value_and_slope(poly, x):
    value = sum((c*x**n for n,c in poly.items()), Fraction())
    slope = sum((n*c*x**(n-1) for n,c in poly.items() if n), Fraction())
    return value, slope


def _line(k, b):
    if not k:
        return str(b)
    term = {1: "x", -1: "−x"}.get(k, f"{k}x")
    return term + (f"+{b}" if b > 0 else str(b) if b else "")


def tangent(s: str, mode: str, request: str) -> str | None:
    """A point must lie on the original curve. A hole survives cancellation."""
    if "切线" not in s or s.count("切线") != 1 or re.search(r"过点|参数|分段|的法线|面积|垂直|平行|分别|且|若|直线与", s):
        return None
    point = _POINT.search(s)
    if not point or re.search(r"\((?:[iIⅡ]|[一二])\)|[①②]|第[一二12]问", s):
        return None
    match = re.search(r"(?:y|f\(x\))=([0-9.x+*/^()ln-]{1,180})[,。]?$", s[:point.start()])
    if not match or re.search(r"(?:y|f\(x\))=", s[:match.start()]):
        return None
    expr = match[1]
    log = _AFFINE_LOG.fullmatch(expr)
    quotient = _QUOTIENT.fullmatch(expr) or re.fullmatch(r"([+-]?\d{1,6})/(x)", expr)
    try:
        x = Fraction(point[1] or point[3])
        y = Fraction(point[2]) if point[2] else None
        if log:
            if x <= 0:
                return "对数函数的定义域要求 x>0。该处没有函数值，不能作切线。"
            if x != 1:
                return None
            a = int(log[1]) if log[1].strip("+-") else (-1 if log[1]=="-" else 1)
            f, k = Fraction(log[2] or 0), Fraction(a)/x
            rule = f"x>0。利用 (ln x)′=1/x，得 f′(x)={a}/x。"
            hint = "先看定义域，再用 (ln x)′=1/x。对数前的常数应如何处理？"
        elif quotient:
            u, du = _value_and_slope(_parse_polynomial(quotient[1], "x"), x)
            v, dv = _value_and_slope(_parse_polynomial(quotient[2], "x"), x)
            if not v:
                return "原分母在该点为零。即使约分后有极限，这个点也不在原曲线上，不能作该处的切线。"
            f, k = u/v, (du*v-u*dv)/v**2
            rule = (f"保留原分母 {quotient[2]}≠0。令分子为 u、分母为 v，商法则给出 "
                    f"f′=(u′v−uv′)/v²。在 x={x} 处，u={u}，v={v}，u′={du}，v′={dv}。")
            hint = "先检查分母是否为零。把分子、分母记为 u、v，商法则的分子是 u′v−uv′，分母是什么？"
        else:
            f, k = _value_and_slope(_parse_polynomial(expr, "x"), x)
            rule = "对多项式逐项求导，常数项的导数为零，其余项按幂法则降幂。"
            hint = "先逐项求导，再把切点的横坐标代入。导数与切线斜率有什么关系？"
    except (ValueError, ZeroDivisionError, UnsupportedCalculus):
        return None
    if y is not None and y != f:
        return f"先核对切点。代入原式得到 f({x})={f}，与所给纵坐标 {y} 不符。请核对点或函数。"
    b = f - k*x
    if mode == "check":
        attempt = re.fullmatch(r"(?:我得到|所以|切线方程为)?y=([0-9.x+*/^()-]{1,120})[。?？]?", request)
        if not attempt:
            return None
        try:
            line = _parse_polynomial(attempt[1], "x")
        except UnsupportedCalculus:
            return None
        if max(line, default=0) > 1:
            return "你写的是非线性曲线。先把切线写成一次函数或水平线。"
        if line.get(1, 0) != k:
            return "切线斜率与该处导数不一致。先复核求导和代入过程。"
        return ("切线斜率和过点条件均已用精确数值核对。推导过程另行检查。"
                if line.get(0, 0) == b else "斜率正确，但直线没有经过切点。请代回切点求截距。")
    if mode != "solution":
        return hint
    return (f"{rule}\n\n核对切点 ({x},{f})，斜率 k=f′({x})={k}。"
            f"由点斜式 y−({f})=({k})(x−({x}))，得到切线方程 y={_line(k,b)}。")


def vertex_probability(s: str, mode: str) -> str | None:
    """Uniform unordered samples, no implicit restriction to the six faces."""
    if mode == "check" or not re.search("概率", s) or not re.search("正方体|长方体", s):
        return None
    draw = re.search(r"(?:的)?8个?顶点中(?:随机选取|随机抽取|任选|任取|随机选)([1-8])个", s)
    if not draw or not re.search(r"共面|在同一(?:个)?平面", s):
        return None
    if re.search(r"不共面|不在|至少|至多|恰有|指定|已知|放回|且|或|棱上|要求|条件下|对角|固定|平行|垂直|分别|相邻|∠|[A-Z]点", s):
        return None
    n = int(draw[1])
    if mode != "solution":
        return "先用组合数算出无序取点的总数。除了几何体的表面，还有哪些斜截面能经过顶点？"
    vertices = list(product((0, 1), repeat=3))
    def coplanar(points):
        if len(points) < 4:
            return True
        a,b,c,*tail = points
        normal = cross(sub(b,a), sub(c,a))
        return all(dot(normal, sub(d,a)) == 0 for d in tail)
    total = comb(len(vertices), n)
    good = sum(coplanar(points) for points in combinations(vertices, n))
    return (f"按等可能、不放回选取，样本数为 C(8,{n})={total}。将三条棱分别缩放为单位长度，"
            "可逆线性变换保持共面性。顶点的三个坐标各为 0 或 1。\n\n"
            "任意三个不同顶点不共线。至多三点总能共面，超过三点时，用前三点 "
            "P、Q、R 求法向量 n=PQ×PR，逐一检查其余点 S 是否满足 n·PS=0。"
            f"逐组枚举有 {good} 组符合，概率为 {good}/{total}，化为 {Fraction(good,total)}。")
