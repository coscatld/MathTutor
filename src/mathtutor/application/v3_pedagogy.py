"""Scoped checks on student-authored work. Nothing here awards mastery."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import isqrt
import re

from .bounded_calculus import Polynomial, _parse_polynomial

_STEP = re.compile(r"^(?:Step\s*(\d{1,3})\s*[-–—:：.)]|第\s*(\d{1,3})\s*步\s*(?:[:：、]|\.(?!\d))?|(?:步骤\s*)?(\d{1,3})[.、):：])\s*(.*)$", re.I)
_ASK = re.compile(r"first\s+(?:incorrect|wrong|erroneous)\s+step|first\s+(?:error|mistake)|首(?:个|次)?错|第一(?:处|个|步).{0,32}?错|最早.{0,32}?错|哪一步.{0,32}?错", re.I)
_STRICT = re.compile(r"\bonly\b|do not explain|只(?:需|要)?(?:返回|答|输出|给)|(?:返回|输出)\s*[0０]|无需解释", re.I)
_NUMBER = r"[+\-−]?(?:\d{1,32}(?:/\d{1,32}|\.\d{1,32})?|\.\d{1,32})"
_TRANSLATE = str.maketrans({"−": "-", "×": "*", "·": "*", "÷": "/", "＝": "=", "²": "^2", "³": "^3",
                           "（": "(", "）": ")", "′": "'", "，": ",", "₁": "1"})


def _math(text: str) -> str:
    value = text.strip().translate(_TRANSLATE)
    for left, right in (("$$", "$$"), ("$", "$"), (r"\(", r"\)"), (r"\[", r"\]")):
        if value.startswith(left) and value.endswith(right):
            value = value[len(left):-len(right)].strip()
            break
    value = re.sub(r"\\(?:left|right)\b", "", value)
    value = re.sub(r"\\(?:cdot|times)\b", "*", value)
    value = re.sub(r"\^\{(\d{1,2})\}", r"^\1", value)
    return re.sub(r"\\(?:d|t)?frac\{([^{}]+)\}\{([^{}]+)\}", r"((\1)/(\2))", value)


def _poly(text: str, var: str = "x") -> Polynomial:
    # Reject comments, ambiguous juxtaposition in denominators and parser
    # extensions before handing the string to the bounded polynomial grammar.
    if (not re.fullmatch(r"[a-zA-Z0-9.()+*/^ \t-]+", text)
            or re.search(r"/\s*[+-]?[0-9.]+\s*[a-zA-Z(]", text)):
        raise ValueError("unsupported notation")
    return _parse_polynomial(text.strip(), var)


def _derivative(p: Polynomial) -> Polynomial:
    return {degree - 1: degree * coefficient for degree, coefficient in p.items() if degree}


def _linear_root(equation: str, var: str) -> Fraction:
    left, right = (_poly(side, var) for side in equation.split("="))
    if max(set(left) | set(right), default=0) > 1:
        raise ValueError("nonlinear equation")
    return Fraction(right.get(0, 0) - left.get(0, 0)) / (left.get(1, 0) - right.get(1, 0))


def _parse_goal(question: str) -> tuple[str, str, Fraction | Polynomial]:
    question = re.sub(r"^(?:题目|原题|problem|question)\s*[:：]\s*", "", question, flags=re.I)
    question = question.rstrip("。.？? ")
    solve = re.fullmatch(
        r"(?:(?:请)?(?:解(?:下列)?方程|求解)|(?:please\s+)?solve(?: the equation)?)"
        r"(?:\s+for\s+([a-z]))?\s*[:：]?\s*(.+?)(?:\s+for\s+([a-z]))?", question, re.I)
    if solve or ("=" in question and not re.search(r"求导|导数|differentiate|derivative", question, re.I)):
        source = _math(solve[2] if solve else question)
        variables = set(re.findall(r"[a-zA-Z]", source))
        if solve:
            variables.update(v for v in (solve[1], solve[3]) if v)
        var, = variables
        return "linear", var, _linear_root(source, var)

    derivative = re.fullmatch(
        r"(?:differentiate|find the derivative of|(?:请)?(?:对|求))\s*(?:f\s*\(x\)\s*=\s*)?"
        r"(.+?)(?:\s*(?:的导数|求导))?", question, re.I)
    if derivative and re.search(r"求导|导数|differentiate|derivative", question, re.I):
        return "derivative", "x", _derivative(_poly(_math(derivative[1])))
    source = re.sub(r"^(?:(?:请)?(?:计算|求值|化简|展开)|(?:calculate|compute|evaluate|simplify|expand)\b)\s*[:：]?\s*",
                    "", question, flags=re.I)
    return "expression", "x", _poly(_math(source))


def _first_bad(question: str, steps: list[str]) -> int:
    kind, var, expected = _parse_goal(question)
    for number, raw in enumerate(steps, 1):
        step = _math(re.sub(r"^(?:therefore\b|thus\b|so\b|所以|因此|得|即|答案是|answer\s*:)\s*[,，:]?\s*",
                            "", raw.rstrip("。. "), flags=re.I))
        if kind == "linear":
            if _linear_root(step, var) != expected:
                return number
        else:
            anchored = step.startswith("=")
            if kind == "derivative":
                step, count = re.subn(r"^(?:f'\s*\(x\)|y')\s*=\s*", "", step)
                anchored = anchored or bool(count)
            parts = step.removeprefix("=").split("=")
            claims = [_poly(part, var) for part in parts]
            if any(value != claims[0] for value in claims[1:]):
                return number
            if claims[0] != expected:
                # A true intermediate computation alone does not prove that
                # the line is an equivalent rewrite of the given expression.
                if not anchored and (len(parts) > 1 or number != len(steps)):
                    raise ValueError("unanchored intermediate")
                return number
    return 0


@dataclass(frozen=True)
class StepReview:
    reply: str
    # Only complete, well-numbered word-problem requests may ask the model
    # for a tentative label. A parsing failure alone never becomes a pass.
    model_step_limit: int = 0
    evidence: str = ""


STEP_REVIEW_PROMPT = """Audit the arithmetic AND the meaning of each line. Units, counts,
comparisons and what is being asked matter. A partial solution with valid intermediate steps
gets 0. Output ? if uncertain. Output only the earliest demonstrably wrong line number.

Example: A tray holds 4 red and 2 white buttons. There are 3 trays. Total number of buttons?
Step 1 - There are 4 * 3 = 12 red buttons.
Step 2 - There are 2 * 3 = 6 white buttons.
Step 3 - In total there are 12 + 6 = 18.
Label: 0

Same question.
Step 1 - There are 4 * 3 = 12 red buttons.
Step 2 - There are 2 * 3 = 6 white buttons.
Step 3 - In total there are 4 + 6 = 10.
Label: 3

Use 0 when all steps are correct. Do not assume a mistake exists."""

_LITERAL = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_ARITHMETIC = re.compile(
    rf"(?P<expression>{_LITERAL}(?:\s*[+\-−x×*/÷]\s*{_LITERAL}){{1,12}})"
    rf"\s*=\s*(?P<result>-?{_LITERAL})"
)


def _arithmetic_evidence(steps: list[str]) -> str:
    """Describe only exact literal calculations, without certifying the prose."""
    facts = []
    for number, step in enumerate(steps, 1):
        if len(step) > 512:
            continue
        line = step.replace("$", "").replace("<<", " ").replace(">>", " ")
        matches = list(_ARITHMETIC.finditer(line))
        if len(matches) != 1:
            continue
        match = matches[0]
        before, after = line[:match.start()].rstrip(), line[match.end():].lstrip()
        # A prefix of a longer calculation, percentages, units expressed as
        # rates and fragments following an operator have ambiguous scope.
        if (re.search(r"[-+*/×÷−^.(\d]$", before)
                or re.match(r"[-+*/×÷−^%=\d)(]|[xX]\b|\.\d|,\d", after)
                or re.match(r"[a-zA-Z]", line[match.end():])):
            continue
        expression = match["expression"].replace(",", "").replace("x", "*")
        if len(expression) > 160:
            continue
        try:
            result = _poly(_math(expression)).get(0, Fraction())
            asserted = Fraction(match["result"].replace(",", ""))
        except (ValueError, ArithmeticError):
            continue
        inputs = {Fraction(value) for value in re.findall(_LITERAL, expression)}
        facts.append((number, inputs, result, asserted))
    if not facts:
        return ""
    hints = ["\nNumeric checks only. Interpret the quantities independently."]
    for number, _, result, asserted in facts:
        if result != asserted:
            hints.append(f"Line {number} has an arithmetic mismatch: computed {result}, claimed {asserted}.")
    checked = [str(i) for i, _, v, claimed in facts if v == claimed]
    if checked:
        hints.append("Arithmetic agrees on lines " + ", ".join(checked) + ".")
    if len(facts) == len(steps):
        # Trace literal dependencies backwards. A disconnected result can
        # be a valid side calculation, so this is only a question for review.
        pending = set()
        unused = []
        for i, inputs, _, claimed in reversed(facts):
            if i != len(steps) and claimed not in pending:
                unused.append(str(i))
            pending.update(inputs)
        if unused:
            hints.append("No later arithmetic uses the results from lines " + ", ".join(reversed(unused))
                         + f". Check line {len(steps)} for a missing or double-counted quantity.")
        elif all(v == claimed for _, _, v, claimed in facts):
            hints.append("Each subtotal is reused. Return 0 if units and meaning also check out.")
    return " ".join(hints)


def review_steps(text: str) -> StepReview | None:
    """None means ordinary chat. An abstention is deliberately non-numeric."""
    if "\n" not in text or not _ASK.search(text):
        return None
    rows = [line.strip() for line in text.splitlines() if line.strip()]
    if not any(_STEP.match(line) for line in rows):
        return None
    english = not re.search(r"[\u4e00-\u9fff]", text)
    abstain = ("I cannot verify every preceding step. Please write one complete equality on each line."
               if english else "有步骤缺少可核验的依据，暂不判断首错。请逐行写出完整的等式。")
    questions, steps, requests = [], [], []
    for row in rows:
        match = _STEP.fullmatch(row)
        if match:
            idx = int(match[1] or match[2] or match[3])
            if idx != len(steps) + 1 or idx > 32 or not match[4]:
                return StepReview(abstain)
            steps.append(match[4])
        elif _ASK.search(row) and "=" not in row and not re.search(r"\d\s*[+*/-]\s*\d", row):
            requests.append(row)
        else:
            if steps:
                return StepReview(abstain)
            questions.append(row)
    if len(questions) != 1 or not requests or not steps:
        return StepReview(abstain)
    request = " ".join(requests)
    strict = (_STRICT.search(request) and re.search(
        r"编号|数字|序号|行号|[0０]|\b(?:number|line|index|digit)\b", request, re.I) and not re.search(
        r"(?:不要|别|不应|不可以|不能|无需)只|(?:不|别).{0,8}(?:编号|行号)|只给提示|解释原因"
        r"|(?:not|never|don['’]t)\s+(?:\w+\s+){0,2}only\b|^explain\b", request, re.I))
    try:
        bad = _first_bad(questions[0], steps)
    except (ValueError, ArithmeticError, RecursionError):
        if (english and strict
                and len(re.findall(r"[A-Za-z]{2,}", questions[0])) >= 6
                and any(re.search(r"\d", s) for s in steps)):
            return StepReview(abstain, len(steps), _arithmetic_evidence(steps))
        return StepReview(abstain)
    if strict:
        return StepReview(str(bad))
    if not bad:
        return StepReview("The written steps are equivalent. This checks only the steps shown."
                if english else "已写出的各步都与原题目标等价，只核验这些步骤。")
    if english:
        return StepReview(f"The first mismatch is step {bad}. Check both sides against the preceding equality or the original task.")
    return StepReview(f"第 {bad} 步首次不等价。请对照上一步或原题，检查等号两边的运算。")


def first_error_reply(text: str) -> str | None:
    """Deterministic projection for offline use and tests."""
    check = review_steps(text)
    return check.reply if check else None


@dataclass(frozen=True)
class _Lesson:
    answer: Fraction
    prompts: tuple[str, ...]
    rationale: str


def _sqrt(value: Fraction) -> Fraction:
    root = Fraction(isqrt(value.numerator), isqrt(value.denominator))
    if root**2 != value:
        raise ValueError("irrational target")
    return root


def _at(poly: Polynomial, x: Fraction) -> Fraction:
    return sum((v * x**k for k, v in poly.items()), Fraction())


def _terms(poly: Polynomial, x: str) -> str:
    return " + ".join(f"({v})" + (f"·{x}^{k}" if k > 1 else f"·{x}" if k else "")
                      for k, v in sorted(poly.items(), reverse=True)) or "0"


def _gap(poly: Polynomial, attempt: Fraction | None) -> _Lesson:
    if max(poly, default=0) != 3:
        raise ValueError("expected a cubic")
    derivative = _derivative(poly)
    a, b, c = (derivative.get(k, Fraction()) for k in (2, 1, 0))
    delta = _sqrt(b*b - 4*a*c)
    if not delta:
        raise ValueError("stationary inflection")
    # The second derivative at these roots is -delta and +delta, respectively.
    high, low = (-b - delta)/(2*a), (-b + delta)/(2*a)
    peak, valley = _at(poly, high), _at(poly, low)
    answer = peak - valley
    if attempt == -answer:
        focus = "请核对减法顺序，极大值应该放在被减数的位置。"
    elif attempt in (high, low, abs(high-low)):
        focus = "横坐标给出极值点的位置，题目要比较的是两个纵坐标。"
    elif attempt is not None and abs(attempt) == answer/2:
        focus = "这个数的绝对值只表示从中线到一个极值的高度。请在图上标出另一侧的高度。"
    elif attempt in (peak, valley):
        focus = "你给的数恰好是其中一个极值。另一个极值对差有什么影响？"
    else:
        focus = "先令导数为零，找出两个候选点。"
    return _Lesson(answer, (
        f"{focus} 用导函数 {_terms(derivative, 'x')} 检查候选点。",
        f"驻点的横坐标是 {min(high, low)} 和 {max(high, low)}。导数由正变负的是哪一处？",
        f"代回原函数，极大值 f({high}) = {peak}。请独立计算极小值，注意负数的奇次幂。",
        f"极小值 f({low}) = {valley}。把上一步的极大值减去这个数。差一定为正，减去负数要变成加法。",
        "请分两行写出两个驻点对应的函数值，保留正负号。接下来可以逐项复查代入过程。"
    ), "两处导数的变号方向分别决定极大和极小，代回原函数再相减")


def _slope(poly: Polynomial, x: Fraction, attempt: Fraction | None) -> _Lesson:
    derivative = _derivative(poly)
    if not any(k > 0 for k in derivative):
        raise ValueError("constant slope")
    focus = ("你给的数是函数值。切点的高度和切线的斜率是不同的量。" if attempt == _at(poly, x)
             else "切线斜率等于导函数在切点横坐标处的值。")
    contributions = [v*x**k for k, v in sorted(derivative.items(), reverse=True)]
    addition = " + ".join(f"({v})" for v in contributions)
    return _Lesson(_at(derivative, x), (
        f"{focus} 先展开多项式，暂时不要代入横坐标。",
        "按幂法则逐项求导，指数乘到系数上再降一次幂。常数项的导数是多少？",
        f"把你的导函数和 {_terms(derivative, 'x')} 对照一下，有没有漏掉一次项求导后的常数？",
        f"把 {x} 代入导函数，各项依次算完，最后一步剩下 {addition}。请自己做带符号的加法。",
        "请把每个非零导数项代入后的值分别列出，再检查求和时的符号。"
    ), "对多项式逐项求导并代入指定横坐标")


def _diagonal(u: Fraction, v: Fraction, h: Fraction, attempt: Fraction | None) -> _Lesson:
    if min(u, v, h) <= 0:
        raise ValueError("invalid lengths")
    base = u*u + v*v
    total = base + h*h
    focus = ("三条棱的和是沿棱走的路程，直线距离会更短。" if attempt == u + v + h
             else "先把空间对角线投影到底面，找出底面上的直角三角形。")
    compare = ""
    if attempt is not None:
        if attempt <= max(u, v, h):
            compare = "对角线要比每一条棱都长。"
        elif attempt*attempt > total:
            compare = "你的长度平方后偏大。"
        else:
            compare = "你的长度平方后偏小。"
    return _Lesson(_sqrt(total), (
        focus,
        f"底面两条直角边为 {u} 和 {v}，先用勾股定理求底面对角线的平方。",
        f"底面对角线的平方是 {base}。空间对角线所在的另一个直角三角形中，另一条直角边是哪条棱？",
        f"{compare}再次用勾股定理，空间对角线长的平方为 {base} + {h*h} = {total}。哪个正数的平方等于 {total}？",
        "把你的长度平方，减去底面对角线的平方，再核对余下的量是不是高的平方。"
    ), "将底面对角线与高组成直角三角形，两次使用勾股定理并取正根")


def _lesson(problem: str, attempt: Fraction | None) -> _Lesson | None:
    if len(problem) > 512 or re.search(r"\d\s+\d", problem):
        return None
    s = re.sub(r"\s+", "", problem.translate(_TRANSLATE)).rstrip("。?？.")
    gap = re.fullmatch(
        r"(?:已知|设|讨论|求|给定)?(?:三次)?(?:函数)?(?:f\(x\)|y)=(.+?)"
        r"(?:在(?:实数范围内|实数集上|R上))?(?:的极值)?[,。]?(?:求|计算)?(?:其|该函数的|函数的|的)?"
        r"极大值(?:(?:与|和)极小值(?:的差|之差|差)|减去极小值)(?:是多少)?", s)
    slope = re.fullmatch(
        r"(?:求|已知|设|给定)?(?:函数|曲线)?(?:f\(x\)|y)=(.+?)[,。]?(?:求)?(?:在)?x=("
        + _NUMBER + r")(?:处|时)(?:的)?切线(?:的)?斜率(?:是多少|为多少)?", s)
    box = re.fullmatch(
        r"(?:已知|在)?长方体(?:ABCD[-—]A1B1C1D1)?(?:中)?[,]?(?:AB|长)=(" + _NUMBER
        + r"),(?:AD|BC|宽)=(" + _NUMBER + r"),(?:AA1|高)=(" + _NUMBER
        + r")[,。]?(?:求|计算)?(?:其)?(?:空间|体)对角线(?:AC1)?(?:的)?(?:长|长度)?(?:是多少)?", s)
    try:
        if gap:
            return _gap(_poly(_math(gap[1])), attempt)
        if slope:
            return _slope(_poly(_math(slope[1])), Fraction(slope[2]), attempt)
        if box:
            return _diagonal(*(Fraction(part) for part in box.groups()), attempt)
    except (ValueError, ArithmeticError, RecursionError):
        return None
    return None


_ATTEMPT = re.compile(
    r"(?:我(?:的)?(?:答案|结果)(?:是|为|[:：=])|我算(?:得|出)(?:是)?|答案(?:是|为|[:：=]))\s*("
    + _NUMBER + r")\s*(?:[。？?！!，,]\s*(?:请|检查|对吗|有错|只给|不要|给我|提示|帮我|哪里)[^0-9=+\n]*)?[。？?！!]?\s*$")


def numeric_feedback(notebook: dict, text: str, mode: str) -> str | None:
    """Progress only within one discussion and only on supported submissions."""
    if mode not in {"hint", "check"}:
        return None
    problem = notebook["display_text"].strip()
    initial = _ATTEMPT.search(problem)
    stem = problem[:initial.start()].strip() if initial else problem
    if text.strip() == problem:
        text = problem[initial.start():] if initial else ""
    match = _ATTEMPT.fullmatch(text.strip()) or re.fullmatch(f"({_NUMBER})[。？?]?", text.strip())
    attempt = None
    if match:
        try:
            attempt = Fraction(match[1].replace("−", "-"))
        except (ArithmeticError, ValueError):
            return None
    elif not re.fullmatch(
        r"(?:请)?(?:围绕原题给我一个起步提示，暂不公布最终答案|再给(?:一个)?提示|再提示|提示|"
        r"我(?:还)?不懂|还是不会|没看懂)[。？?]?", text.strip()
    ):
        return None
    lesson = _lesson(stem, attempt)
    if lesson is None:
        return None
    if attempt == lesson.answer:
        notebook.pop("numeric_help", None)
        return f"数值核对一致。{lesson.rationale}，可以复现这个结果。这里只核对了数值，未核验你的推导。"
    if re.search(r"只(?:告诉我|说|需|要)?(?:正误|对错|对不对|是否正确)|(?:别|不要|无需)(?:给)?提示", text):
        return "数值还不一致。"
    index = notebook.get("numeric_help", 0)
    # A supplied coefficient can by coincidence be the target. In that case
    # choose a conceptual prompt instead of echoing the final number.
    prompt = lesson.prompts[index]
    if any(abs(Fraction(token)) == abs(lesson.answer) for token in re.findall(r"-?\d+(?:/\d+)?", prompt)):
        prompt = (
            "先区分已知量和待求量。能把它们分别写在纸上吗？",
            "先写出把这些量联系起来的公式。哪一项决定了结果的符号？",
            "保留字母整理表达式，再检查括号和乘方的顺序。",
            "把已知量逐项代入刚才的表达式，先分别计算各项再合并。",
            "把结果代回原来的关系，检查它是否满足题目给出的条件。",
        )[index]
    notebook["numeric_help"] = min(index + 1, len(lesson.prompts) - 1)
    return ("数值还不一致。" if attempt is not None else "") + prompt


def misconception_followup(notebook: dict, probe: str | None) -> str | None:
    """Supply a contrast or transfer task after an initial diagnostic probe."""
    level = notebook.get("probe_count", 0)
    if level < 2 or not probe or not notebook.get("diagnostic_probe"):
        return None
    if re.search(r"导数|极值|驻点|[fgh]\(x\)", notebook["display_text"]):
        response = ("用反例检查这个判断。函数 y=x⁵ 在原点的导数为零，但原点两边的导数都为正。"
                    "这和抛物线 y=x² 在原点附近有什么不同？" if level == 2 else
                    "回到原函数。请把驻点写在数轴上，在左右两侧分别标出导数的正负，再判断增减方向有没有改变。")
    elif re.search(r"平面|[棱锥柱]|正方体|长方体", notebook["display_text"]):
        response = ("纸上画一个十字。横线和竖线互相垂直，但都躺在纸面内。"
                    "要让一条直线垂直于纸面，还要补哪一个条件？" if level == 2 else
                    "回到原图。找出平面内两条相交直线，分别验证目标直线与它们垂直。哪一个垂直关系还有待证明？")
    else:
        return None
    notebook["diagnostic_probe"] = response
    return response
