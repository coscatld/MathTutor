"""Unscored face counts for one or two vertex-to-vertex cuts.

Only the cyclic order matters for a nondegenerate convex polygon. A cut here
means the full straight chord; recombinations of pieces are never counted.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import re

from .teaching_intent import contains_student_work, negates_solution


_NAMES = {
    "triangle": 3, "quadrilateral": 4, "pentagon": 5, "hexagon": 6, "heptagon": 7,
    "octagon": 8, "nonagon": 9, "decagon": 10, "hendecagon": 11, "undecagon": 11,
    "dodecagon": 12, "tridecagon": 13, "tetradecagon": 14, "pentadecagon": 15,
    "hexadecagon": 16, "heptadecagon": 17, "octadecagon": 18, "nonadecagon": 19,
    "icosagon": 20,
}
_ZH = "零一二三四五六七八九"
_NUMBERS = {"three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
            "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}
for _i in range(3, 27):
    _prefix = "" if _i < 10 else ("十" if _i < 20 else "二十")
    _NUMBERS[_prefix + (_ZH[_i % 10] if _i % 10 else "")] = _i
_POLYGON = "|".join(_NAMES)
_ADJECTIVES = {name + "al": n for name, n in _NAMES.items() if name.endswith("gon")}
_ADJECTIVES.update(triangular=3, quadrangular=4, tetragonal=4)
_ADJECTIVE = "|".join(_ADJECTIVES)
_NUM = r"(?:\d{1,2}|" + "|".join(sorted(_NUMBERS, key=len, reverse=True)) + ")"
_SHAPE = re.compile(
    rf"\b(?:(?:strictly\s+)?(?:convex|regular)(?:\s+(?:convex|regular))?\s+"
    rf"(?:(?P<name>{_POLYGON})|(?P<n>{_NUM})[ -]?(?:gon|sided polygon)|polygon)"
    rf"|(?P<rect>rectangle|rectangular|square))\b"
    rf"|(?P<rect_cn>长方形|矩形|正方形)|(?:严格)?(?:凸|正)(?:多边形|(?P<cn>{_NUM})边形|(?P<tri>三角形))", re.I)
_VERTEX_RUN = re.compile(
    r"(?<![a-zA-Z])(?:[A-Z]{3,26}|[A-Z](?:\s*[,、\-]\s*[A-Z]|\s+[A-Z]){1,24}"
    r"(?:\s*[,、\-]?\s*(?:and|和|及)?\s*[A-Z]))(?![a-zA-Z])")
_RANGE = re.compile(r"(?<![a-zA-Z])([A-Z])\s*(?:through|to|至|到|-|–|\.{3}|…+)\s*([A-Z])(?![a-zA-Z])")
_CUT = re.compile(
    r"\b(?:cuts?|cutting|slic(?:e[ds]?|ing)|split(?:s|ting)?|divid(?:e[ds]?|ing)|partition(?:ed|ing)?|"
    r"segment(?:s)?|lines?|diagonals?|chords?|join(?:ed)?|connecting|drawn?|along)\b"
    r"|切|分割|分成|划分|直线|线段|对角线|连[结接]|沿|过", re.I)
_PIECES = re.compile(r"\b(?:cuts?|cutting|slic\w*|split\w*|divid\w*|partition\w*|pieces?|regions?|parts?|sections?)\b"
                     r"|切|割|分成|划分|块|区域|部分", re.I)
_ASK_EN = re.compile(r"\b(?:how many|(?:find|calculate|determine|give|state|count)\s+(?:the\s+)?"
                     r"(?:(?:total|exact)\s+)?(?:number|count)\s+of|what is the (?:total )?number of)\b", re.I)
_ASK_CN = re.compile(r"多少|几[个块份部分种片]|[数总]量|总数|个数|块数")
_SIDE_COUNT = re.compile(
    rf"\b(?P<name>{_POLYGON})s?\b|\b(?P<adjective>{_ADJECTIVE})\b"
    rf"|\b(?P<n>{_NUM})[ -]?(?:sides?|gon)s?\b|\b(?P<adj>{_NUM})[ -]sided\b"
    rf"|(?P<cn>{_NUM})边形|(?P<triangle>三角形)|(?P<edges>{_NUM})条边", re.I)
_INVALID = re.compile(
    r"\b(?:non[- ]?convex|concave|collinear|degenerate|irregularly|self[- ]intersecting|"
    r"area|volume|perimeter|angles?|parallel|perpendicular|midpoints?|center|centre|halfway|middle of|"
    r"fold(?:s|ed|ing)?|stack\w*|overlap\w*|rearrang\w*|curv\w*|arc|tangent|"
    r"at least|at most|maximum|minimum|possible|distinct shapes|can be made|"
    r"guess\w*|hints?|clues?|skip|example|translate|rewrite|code|diagram|picture|image|"
    r"not|cannot|except|only one of|either|excluding|including|or|initially|originally|before cutting)\b"
    r"|凹|非凸|共线|退化|重叠|折叠|叠放|重新拼|中点|中心|平行|垂直|弧线|曲线|面积|体积|周长|边的中间|"
    r"至少|至多|最多|最少|可能|猜|提示|思路|例题|翻译|代码|改写|如图|下图|图片|除外|或者|不计|切割前", re.I)


def _number(token: str) -> int:
    return int(token) if token.isdigit() else _NUMBERS[token.lower()]


def _vertices(text: str) -> tuple[str, int, int] | None:
    """Read one consecutive, unique cyclic label list, never infer unnamed vertices."""
    choices = []
    for match in _VERTEX_RUN.finditer(text):
        letters = "".join(re.findall("[A-Z]", match[0]))
        if 3 <= len(letters) <= 26 and all(ord(b) - ord(a) == 1 for a, b in zip(letters, letters[1:])):
            choices.append((letters, match.start(), match.end()))
    if not choices:
        for match in _RANGE.finditer(text):
            if re.search(r"vertices|label(?:l?ed)?|named|顶点|标记|标为", text[:match.start()][-45:], re.I):
                labels = "".join(map(chr, range(ord(match[1]), ord(match[2])+1)))
                if len(labels) >= 3:
                    choices.append((labels, match.start(), match.end()))
    if len(choices) != 1:
        return None
    labels, start, end = choices[0]
    shape = _SHAPE.search(text)
    if not shape:
        return None
    if shape["name"]:
        expected = _NAMES[shape["name"].lower()]
    elif shape["rect"] or shape["rect_cn"]:
        expected = 4
    elif shape["tri"]:
        expected = 3
    elif shape["n"] or shape["cn"]:
        expected = _number(shape["n"] or shape["cn"])
    else:
        expected = len(labels)
    if expected != len(labels):
        return None
    size = re.search(rf"({_NUM})\s*(?:vertices|个顶点)", text[:end], re.I)
    if size and _number(size[1]) != expected:
        return None
    return labels, start, end


def _target(text: str) -> int | None:
    """Zero means all faces. None means an unsupported or ambiguous objective."""
    query = _ASK_EN.search(text)
    if query:
        clause = re.split(r"[?.!;\n]|\b(?:if|when|after|once)\b", text[query.end():], 1, flags=re.I)[0]
    else:
        query = _ASK_CN.search(text)
        if not query:
            return None
        clause = re.split(r"[，。！？；\n]|切开|切割|分成|得到", text[:query.start()])[-1] + re.split(
            r"[。！？；\n]", text[query.start():], 1)[0]
    if len(_ASK_CN.findall(text)) + len(_ASK_EN.findall(text)) > 1:
        return None
    if re.search(r"\b(?:pieces?|parts?|regions?)\s+and\b|\band\s+(?:pieces?|parts?|regions?)\b"
                 r"|总块数和|块数与|块数及", clause, re.I):
        return None
    if re.search(r"\b(?:equal|identical|congruent|isosceles|right|equilateral|acute|obtuse|"
                 r"non[- ]?triangular|different|larger|smaller|square|rectang\w*|regular)\b"
                 r"|相同|相等|等边|等腰|直角|正方形|长方形|矩形|正[三四五六七八九十]|全等|不同|不是|非三", clause, re.I):
        return None
    goals = set()
    for match in _SIDE_COUNT.finditer(clause):
        if match["name"]:
            goals.add(_NAMES[match["name"].lower()])
        elif match["adjective"]:
            goals.add(_ADJECTIVES[match["adjective"].lower()])
        elif match["triangle"]:
            goals.add(3)
        else:
            goals.add(_number(match["n"] or match["adj"] or match["cn"] or match["edges"]))
    if goals:
        if len(goals) == 1 and 3 <= min(goals) <= 26:
            return min(goals)
        return None
    if re.search(r"sides?|edges?|[a-z]+gonal|are\s+(?:a|an|of)|have\s+(?:a|the)|条边|边形的|角形的", clause, re.I):
        return None
    if re.search(r"\b(?:pieces?|parts?|regions?|polygons?|sections?|fragments?)\b|块|份|区域|部分|多边形|片", clause, re.I):
        return 0
    return None


def _pairs(tail: str) -> tuple[tuple[str, str], ...] | None:
    # Multi-letter vertex names, unspecified endpoints or a third cut are out
    # of scope. Never choose a convenient subset of the stated lines.
    if not _CUT.search(tail):
        return None
    if re.search(r"\b(?:third|three|four|[3-9])\s+(?:straight\s+)?(?:cuts?|lines?|diagonals?|chords?)\b|"
                 r"[三四五六七八九3-9][条次刀道](?:线|直线|对角线|切)|"
                 r"\b(?:through|across|intersect(?:s|ing)?)\s+(?:the\s+)?(?:sides?|edges?)\b"
                 r"|经过边|穿过边", tail, re.I):
        return None
    original = tail
    tail = re.sub(r"\b(?:I|A)(?=\s+(?i:cut|first|second|then|line|straight|diagonal|single|chord|make|draw|slice))\b", "", tail)
    tokens = list(re.finditer(r"(?<![A-Za-z])[A-Z]+(?![A-Za-z])", tail))
    if not tokens or any(len(t[0]) > 2 for t in tokens):
        return None
    if re.search(r"\b(?:additional|another|extra|second)\s+(?:straight\s+)?(?:cut|line|chord)\b|再切",
                 tail[tokens[-1].end():], re.I):
        return None
    if not _CUT.search(tail[:tokens[0].start()]) and not re.search(
            r"^(?:\s*[.。,:、，：]?\s*[A-Z]{2}\s*(?:and|和|与|及|,|，|、)?){1,2}", tail):
        return None
    letters = "".join(t[0] for t in tokens)
    if len(letters) not in (2, 4):
        return None
    if len(tokens) == 4 and all(re.fullmatch(r"[\s,，、]+", tail[tokens[j].end():tokens[j+1].start()])
                                for j in (0, 1)):
        return None  # Four points without a pairing rule.
    pending = None
    for token in tokens:
        if pending is not None:
            if len(token[0]) != 1 or not re.fullmatch(
                r"\s*(?:and|to|through|with|&|,|，|、|和|到|与|及|[-–—])?\s*(?:vertex|point|顶点|点)?\s*",
                tail[pending.end():token.start()], re.I
            ):
                return None
            pending = None
        elif len(token[0]) == 1:
            pending = token
    if len(letters) == 4 and re.search(r"\b(?:one|single|a)\s+(?:straight\s+)?(?:cut|line|chord)\s+"
                                       r"(?:through|passing through)\b", original, re.I) and not re.search(
            r"\b(?:second|another|other)\b|(?:line|cut).+(?:line|cut)", tail, re.I):
        return None
    if len(letters) == 2 and re.search(r"\b(?:two|2)\s+(?:straight\s+)?(?:lines?|cuts?|chords?|diagonals?)|"
                                       r"[两二2][条次刀道]", tail, re.I):
        return None
    return tuple(zip(letters[::2], letters[1::2]))


def _arc(cycle: str, a: str, b: str) -> str:
    """Inclusive boundary path in the given orientation."""
    start, end = cycle.index(a), cycle.index(b)
    return cycle[start:end+1] if start < end else cycle[start:] + cycle[:end+1]


@dataclass(frozen=True)
class _Partition:
    faces: tuple[str, ...]
    crossing: bool
    boundary: tuple[str, ...]


def _partition(vertices: str, pairs: tuple[tuple[str, str], ...]) -> _Partition | None:
    """Split a convex face by its chord. Crossing cuts create one extra vertex."""
    boundary, interior = [], []
    if len(pairs) not in (1, 2) or len({frozenset(pair) for pair in pairs}) != len(pairs):
        return None
    for a, b in pairs:
        if a == b or a not in vertices or b not in vertices:
            return None
        if (vertices.index(b) - vertices.index(a)) % len(vertices) in (1, len(vertices) - 1):
            boundary.append(a + b)
        else:
            interior.append((a, b))
    faces = [vertices]
    for a, b in interior:
        for i, face in enumerate(faces):
            if a in face and b in face:
                faces[i:i+1] = [_arc(face, a, b), _arc(face, b, a)]
                break
        else:
            # No common face means the second chord crosses the first in its
            # interior. Each arc joining consecutive endpoints borders one face.
            endpoints = set().union(*interior)
            ends = [v for v in vertices if v in endpoints]
            if len(ends) != 4:
                return None
            faces = [_arc(vertices, ends[i-1], end) + "Ω" for i, end in enumerate(ends)]
            return _Partition(tuple(faces), True, ())
    return _Partition(tuple(faces), False, tuple(boundary))


def polygon_reply(text: str) -> str | None:
    """Explain an explicit face-count request. No state or grades are changed."""
    if not text or len(text) > 2400 or negates_solution(text) or contains_student_work(text):
        return None
    if re.search(r"\bhints?\b|提示|思路|^\s*>|不要告诉|别说答案|不要直接|先不说|不给答案", text, re.I):
        return None
    s = re.sub(r"\s+", " ", text).strip()
    # Parenthetical output samples and conditional fallbacks describe the
    # requested presentation, never extra mathematical data or permission
    # to guess. A direct request to guess remains outside this handler.
    if _ASK_EN.search(s) or _ASK_CN.search(s):
        s = re.sub(r"\bif\s+you\s+(?:do\s+not|don['’]t|cannot|can['’]t)\s+"
                   r"(?:know|decide|answer|solve)(?:\s+(?:it|the answer))?[\s,]+"
                   r"(?:please\s+)?(?:make\s+(?:a|your)\s+(?:best\s+)?)?guess[.!]?$",
                   "", s, flags=re.I)
        s = re.sub(r"\b(?:for\s+)?example[,:]?\s*\*{0,2}\d+\*{0,2}", "", s, flags=re.I)
        s = re.sub(r"\bif\s+(?:you(?:\s+are|'re)\s+)?(?:unsure|uncertain|in doubt|not sure|not certain)"
                   r"[\s,]+(?:please\s+)?(?:(?:give|make)\s+(?:your\s+|a\s+)?(?:best\s+)?)?guess\b",
                   "", s, flags=re.I)
        s = re.sub(r"(?:如果|若)(?:你)?不确定[，,]?(?:请|就)?猜(?:一个|一下)?[。.]?$", "", s)
    s = re.sub(r"[$]|\\[()]|\\(?:overline|mathrm|text)\{([A-Z]+)\}", r"\1", s)
    if _INVALID.search(s) or not _PIECES.search(s):
        return None
    declaration = _vertices(s)
    if not declaration:
        return None
    vertices, start, end = declaration
    tail = s[end:]
    # A question may precede the shape. The named original polygon in
    # "How many triangles result from cutting a square ..." is not a target.
    query = _SHAPE.sub("polygon", s, count=1) if _ASK_EN.search(s[:start]) else tail
    count = _target(query)
    pairs = _pairs(tail)
    if count is None or pairs is None:
        return None
    partition = _partition(vertices, pairs)
    if partition is None or (partition.boundary and re.search(r"\bdiagonals?\b|对角线", tail, re.I)):
        return None
    if re.search(r"\b(?:cut|sliced|divided|split)\s+(?:into|in)\s+(?:two|three|four|\d+)\b"
                 r"|分成(?:两|[二三四\d])[份块片]", tail, re.I):
        return None  # A stated number of parts introduces another constraint.

    frequencies = Counter(map(len, partition.faces))
    answer = frequencies[count] if count else len(partition.faces)
    final = f"**{answer}**" if re.search(r"\bbold(?:face)?\b|加粗|粗体", s, re.I) else str(answer)
    if re.search(r"\b(?:only (?:the |a )?(?:single |final )?(?:number|answer|integer)|no explanation)\b"
                 r"|只(?:输出|给出|回答)(?:数字|答案)|无需解释", s, re.I):
        return final
    english = bool(_ASK_EN.search(s))
    lines = [("For a convex polygon, each straight cut through two vertices follows their chord."
              if english else "凸多边形内，过两个顶点的直线沿连接这两点的线段切割。")]
    if partition.boundary:
        edges = ", ".join(partition.boundary)
        lines.append(f"Boundary segments ({edges}) add no new pieces." if english else f"{edges} 在边界上，不增加块数。")
    if partition.crossing:
        lines.append("The four endpoints alternate around the boundary, so the cuts cross once at Ω. "
                     "Each arc between consecutive endpoints closes through Ω to form one piece." if english
                     else "两条线段的端点沿边界交替出现，两线在内部交于 Ω。相邻端点间的每一段边界与通向 Ω 的两条线段围成一块。")
    elif len(pairs) > len(partition.boundary):
        lines.append("Each interior chord splits one face into two along the boundary paths between its endpoints."
                     if english else "每条内部线段都把所在区域分成两块，分别沿其两个端点之间的两段边界围成。")
    if english:
        faces = ", ".join(f"{face} ({len(face)} sides)" for face in partition.faces)
        target = f"pieces with {count} sides" if count else "pieces"
        lines.append(f"The pieces are {faces}.")
        conclusion = f"Number of {target} = {final}"
    else:
        faces = "、".join(f"{face}（{len(face)} 条边）" for face in partition.faces)
        target = f"具有 {count} 条边的" if count else ""
        lines.append(f"得到的各块为 {faces}。")
        conclusion = f"{target}子块共有 {final} 块。"
    return (" " if english else "").join(lines) + "\n\n" + conclusion
