"""Bounded offline explanations. No teaching path here awards mastery."""
from __future__ import annotations

from fractions import Fraction
from math import isqrt
import re

from .solid_math import Plane

_SUB = str.maketrans({"−": "-", "²": "^2", "³": "^3", "₁": "1", "′": "'", "（": "(", "）": ")",
                      "，": ",", "＝": "=", "×": "*", "·": "*"})


def _compact(s: str) -> str:
    s = re.sub(r"\s+|\$|\\(?:left|right|,|!|;)", "", s.translate(_SUB))
    s = re.sub(r"\\(?:d|t)?frac\{([^{}]*)\}\{([^{}]*)\}", r"(\1)/(\2)", s)
    return re.sub(r"([_^])\{(\d+)\}", r"\1\2", s).replace("_1", "1").replace(r"\ln", "ln")


def _sqrt(n: int) -> str:
    for factor in range(isqrt(n), 0, -1):
        if n % factor**2 == 0:
            rest = n // factor**2
            return str(factor) if rest == 1 else (str(factor) if factor > 1 else "") + f"√{rest}"
    return "0"


def _box(s: str, mode: str) -> str | None:
    if not re.search("正方体|长方体", s) or not re.search("所成角|夹角|线面角|与底面成|与平面.*成角", s):
        return None
    # A supported spelling of a labelled prism. Never assume side lengths from a figure.
    m = re.search(r"([A-D])([A-D])1与(?:平面ABCD|底面)(?![A-Z])", s)
    if not m:
        return None
    a, b = m.groups()
    if mode == "hint":
        return f"{b}₁ 在底面上的投影是哪一点？先连接垂足与 {a}，想一想线面角的定义。"
    if "正方体" in s:
        values = re.findall(r"(?:棱长|边长|AB|AD|BC|AA1)(?:为|是|=)?(-?\d{1,5})(?![.\d√/a-z])", s)
        if not values and not re.search(r"棱长|边长|AB=|AD=|BC=|AA1=", s):
            values = ["1"]
            unit = "角度与缩放无关，取单位棱长作比例计算。"
        else:
            unit = ""
        if len(set(values)) != 1:
            return "请确认正方体各棱的共同长度。可以先用同一个正数表示它们，再求投影。"
        x = y = h = int(values[0])
    else:
        unit = ""
        dimensions = [re.findall(label+r"(-?\d{1,5})(?![.\d√/a-z])", s)
                      for label in (r"(?:AB=|长为)", r"(?:AD=|BC=|宽为)", r"(?:AA1=|高为|高=)")]
        if not all(len(set(vals)) == 1 for vals in dimensions):
            return "先把斜线投影到底面。请给出底面 AB、AD 与高 AA₁ 的长度或比例，才能算出角度。"
        x, y, h = [int(vals[0]) for vals in dimensions]
    if min(x, y, h) <= 0:
        return "棱长必须为正。给定长度无法构成非退化的几何体，请核对。"
    if a == b:
        return f"{a}{b}₁ 是侧棱，垂直于底面，所成角为 90°。垂直投影只有一个点。"
    coords = dict(A=(0,0,0), B=(x,0,0), C=(x,y,0), D=(0,y,0))
    p = coords[a]
    q = (*coords[b][:2], h)
    base = Plane.through(coords["A"], coords["B"], coords["D"])
    foot = base.project(q)
    dx, dy = int(foot[0]-p[0]), int(foot[1]-p[1])
    d = dx*dx+dy*dy
    radius = _sqrt(d+h*h)
    ratio = Fraction(d+h*h, h*h)
    denominator = _sqrt(ratio.numerator)
    if "√" in denominator and not denominator.startswith("√"):
        denominator = f"({denominator})"
    sin = f"1/{denominator}" if ratio.denominator == 1 else f"{h}/({radius})"
    if mode == "explore":
        return (f"{unit}从 {b}₁ 向底面作垂线，把空间中的角转到直角三角形里。"
                "旋转模型再选直线与底面，观察投影。屏幕投影会改变角度，不能直接用量角器测图。")
    if mode == "check":
        return None
    return (f"**几何法**　{unit}{b}{b}₁ ⊥ 平面 ABCD，所以 {a}{b}₁ 的正投影为 {a}{b}，"
            f"所求角 θ=∠{b}₁{a}{b}。在直角三角形 {a}{b}{b}₁ 中，"
            f"{a}{b}={_sqrt(d)}，{a}{b}₁={radius}，sin θ={sin}，θ=arcsin({sin})。\n\n"
            f"**向量法**　以 A 为原点，沿 AB、AD、AA₁ 建轴。直线方向向量 v=({dx},{dy},{h})，"
            f"底面单位法向量 n=(0,0,1)。线面角与直线和法向量的锐角互余，因此 sin θ=|v·n|/|v|={sin}。"
            "\n\n图上看到的是空间到屏幕的投影，一般不保角。")


def _calculus(s: str, request: str, mode: str) -> str | None:
    # Stop at the end of the function, not at an arbitrary matched prefix.
    cube = re.search(r"(?:f\(x\)=|y=|^)(\d{0,4})x\^3-([1-9]\d{0,3})?\*?a\*?x(?:[+-]\d{1,4})?(?=$|[,。?？;；]|的|求|讨论|在)", s)
    if cube and s.count("f(x)=") <= 1 and not re.search(r"[\[\]]|x[<>≤≥]|零点|恒成立|切线|最[大小]|a[=<>≤≥]|[gh]\(x\)=|在\(|分段|定义域为|且|当a", s):
        leading, coefficient = int(cube[1] or 1), int(cube[2] or 1)
        if not leading:
            return None
        ratio = Fraction(coefficient, 3*leading)
        arg = "a" if ratio == 1 else f"{ratio.numerator}a" + (f"/{ratio.denominator}" if ratio.denominator != 1 else "")
        rad = "√a" if ratio == 1 else f"√({arg})"
        derivative = f"f′(x)={3*leading}x²−{coefficient if coefficient > 1 else ''}a"
        if mode == "check":
            if ("a=0" in request or "a为0" in request) and re.search("极值|极大|极小", request):
                if re.search("不变号|没[有]?极值|无极值|不是极值|非极值", request):
                    return "检验依据是左右同号。把 a=0 代入导数，分别用 x=−1 和 x=1 对照，再用平方项说明整个区间的符号。"
                return ("a=0 时 f′(0)=0 只说明这里是驻点。要判为极值点还缺一步："
                        f"看 f′(x)={3*leading}x² 在 0 左右两侧的符号是否改变？")
            return None
        if mode == "hint":
            return "先对 x 求导，把 a 当作常数。导数的零点有几个？别忘了比较零点两侧的符号。"
        if mode == "explore":
            return f"{derivative}。把 a 从负数拖到正数，比较导函数与横轴相交和相切时，原函数的增减性有何不同。"
        return (f"定义域是全体实数。{derivative}。按导数零点和符号分三类。\n\n"
                "1. a<0 时，导数恒正，函数严格递增，无驻点、无极值。\n"
                "2. a=0 时，x=0 是驻点。两侧导数均为正，函数仍严格递增，无极值。\n"
                f"3. a>0 时，令导数为零得 x=±{rad}。从左到右导数符号为 +、−、+，"
                f"所以 −{rad} 为极大值点，{rad} 为极小值点，共 2 个极值点。")
    log = re.search(r"(?:^|求|函数|=|讨论)\(?ln(?:\(x\)|x)\)?/\(?x\)?(?=$|[，,。?？;；]|的|求|讨论|在)", s)
    if log and not re.search(r"切线|零点|[gh]\(x\)=|x[<>≤≥]", s):
        if mode == "check":
            return None
        if mode == "hint":
            return "先限制对数的真数为正，再用商法则。分母的平方会影响导数的符号吗？"
        closed = re.search(r"\[(-?\d{1,4}),(-?\d{1,4}|e(?:\^2)?)\]", s)
        if closed:
            left, right = int(closed[1]), closed[2]
            # Since 2<e<3 and 7<e²<8, integer comparisons are exact.
            upper_floor = {"e": 2, "e^2": 7}.get(right)
            if upper_floor is None:
                upper_floor = int(right)
                right = str(upper_floor)
        if closed and (left <= 0 or left > upper_floor):
            return "ln x 要求 x>0，所给闭区间不成立或没有完全落在定义域内。请核对两个端点。"
        body = "定义域 x>0。用商法则得 f′(x)=(1−ln x)/x²，分母恒正。"
        if mode == "explore":
            return body+"观察分子在哪一点由正变负，并检查区间端点。"
        body += "在 (0,e) 上递增，在 (e,+∞) 上递减。"
        if closed:
            def value(x: str):
                if x == "1":
                    return "0"
                if x in ("e", "e^2"):
                    return "1/e" if x == "e" else "2/e²"
                return f"ln({x})/{x}"

            peak = str(left) if left >= 3 else right if upper_floor < 2 or right == "2" else "e"
            if left == 1:
                trough = "1"
            elif left >= 3:
                trough = right
            elif right in ("e", "2", "3"):
                trough = "2"
            elif right == "4":
                trough = "2、4"
            else:
                trough = right
            compare = ("由 f(2)=f(4)，结合 e 右侧的单调性比较两个端点。" if left == 2 and upper_floor >= 3 else "")
            return (body + compare + f"区间内最大值 f({peak})={value(peak)}。"
                    + f"最小值 {value(trough.split('、')[0])}，在 x={trough} 处取得。")
        if ("区间" in s and "单调" not in s) or "[" in s or "在(" in s:
            return body+"还需按指定区间检查端点和驻点，不能直接套用全域结论。"
        return body+"在 x=e 处取得最大值 1/e。x 从右侧趋于 0 时函数趋向负无穷，没有最小值。"
    return None


def teach(problem: str, request: str, mode: str) -> str | None:
    if not problem or len(problem) > 3000 or mode not in {"explore", "solution", "hint", "check"}:
        return None
    s, q = _compact(problem), _compact(request[:2000])
    from .school_exercises import tangent, vertex_probability
    result = tangent(s, mode, q) or vertex_probability(s, mode)
    if result:
        return result
    if mode == "check" and re.search("垂直|⊥", q) and re.search("一条|一根", q) and "平面" in q:
        return "只垂直于平面内一条直线还不够。例如底面两条邻边互相垂直，却都在底面内。还需要哪一条与已知直线相交的线？"
    if mode == "check":
        return _calculus(s, q, mode)
    from mathtutor.question_bank.highschool import lookup
    item = lookup(problem)
    if item and mode == "solution":
        return f"**题库参考解**　{item['explanation']}\n\n**结论**　{item['reference_answer']}"
    if item and item.get("hints"):
        return item["hints"][0]
    answer = _box(s, mode) or _calculus(s, q, mode)
    if answer:
        return answer
    if re.search("如图|下图", s) and len(s) < 28:
        return "请补充图中点、线的标记和已给出的角度或垂直关系，尤其是所求角的两条边。"
    if "长方体" in s and "体积" in s and "底面" in s and "高" not in s and "分别为" in s:
        return "底面长乘宽可以求底面积。体积还需要乘以高，请给出垂直于底面的棱长。"
    if re.search("一条直线", s) and "垂直" in s and "平面" in s:
        return "考虑同一平面内两条垂直的直线，它们都在平面内。判定线面垂直需要平面内两条相交直线。"
    return None
