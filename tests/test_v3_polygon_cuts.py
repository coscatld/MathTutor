"""Original examples and exhaustive planar incidence checks, no benchmark fixtures."""
from collections import Counter
from itertools import combinations
import re
from string import ascii_uppercase

import pytest

from mathtutor.application.polygon_cuts import _partition, polygon_reply


@pytest.mark.parametrize("q,expected", [
    ("A regular pentagon ABCDE is cut along AC and BD. How many pieces are there?", 4),
    ("A regular pentagon ABCDE is cut along AC and BD. How many pieces are triangles?", 3),
    ("A regular pentagon ABCDE is cut along AC and BD. How many are quadrilaterals?", 1),
    ("A regular pentagon ABCDE is cut along AC and BD. How many are pentagons?", 0),
    ("A square with vertices A, B, C, and D is cut along a line through A and C. How many triangles?", 2),
    ("A regular polygon with vertices A B C D E F is cut along AD and BE. How many 4-sided pieces?", 2),
    ("A regular heptagon ABCDEFG is cut along diagonals AC and CE. How many pieces are triangular?", 2),
    ("A convex octagon ABCDEFGH is cut along AC and EG. How many hexagons are among the pieces?", 1),
    ("Consider the convex polygon ABCDEF. Cut first along AC, then BF. How many pieces have five sides?", 1),
    ("The vertices of a convex 6-gon are labeled A through F. Cut along BE. How many quadrilaterals?", 2),
    ("A square with vertices PQRS is cut by straight lines PR and QS. How many pieces?", 4),
    ("A rectangular sheet of paper marked ABCD is cut along AC. How many triangles are there?", 2),
    ("How many triangles result from cutting a square ABCD along AC and BD?", 4),
    ("A regular 8-gon is labeled A to H. It is cut by lines AC and DF. How many triangles are formed?", 2),
    ("A square with vertices A, B, C, D. I make two cuts. One passes through A and C, "
     "while the other passes through B and D. How many pieces result?", 4),
    ("A rectangle with vertices A-B-C-D is cut through AC and BD. How many triangles result?", 4),
    ("A regular polygon ABCDE is split by straight cuts through AB and CD. How many pieces?", 1),
    ("A rectangle ABCD is cut through AB and AC. How many triangles?", 2),
    ("A square ABCD is cut along a line through A and C and another through D and B. How many parts?", 4),
    ("A regular convex polygon ABCDEF is cut first through A and C and then from B to F. "
     "How many of the resulting parts have 3 sides?", 3),
    ("What is the total number of triangles when a regular pentagon ABCDE is cut along AC and BD?", 3),
    (r"A square \(ABCD\) is cut along \(\overline{AC}\) and $BD$. How many regions?", 4),
    ("在正五边形 ABCDE 中，沿对角线 AC 与 BD 切开，得到多少个三角形？", 3),
    ("凸多边形的顶点按顺时针依次是 A、B、C、D、E。过 A、C 以及 B、D 各作一条直线分割，得到多少块？", 4),
    ("正方形 ABCD 沿 AC、BD 切开后有多少个三角形？", 4),
    ("矩形 ABCD 沿 AC 分割后得到几块？", 2),
    ("正六边形 ABCDEF，沿 AD、BE 切割，所得四边形有几个？", 2),
    ("正八边形 ABCDEFGH 经过顶点 A、E 和顶点 B、F 的两条直线切开后共有多少块？", 4),
    ("正十二边形 ABCDEFGHIJKL，沿 AE 和 AG 划分，所得七边形有几个？", 1),
])
def test_single_target_with_derivation(q, expected):
    reply = polygon_reply(q)
    assert reply and "\n\n" in reply
    derivation, conclusion = reply.split("\n\n")
    assert "凸" in derivation or "convex" in derivation
    assert int(re.findall(r"\d+", conclusion)[-1]) == expected


@pytest.mark.parametrize("tail", [
    "Write the result in bold as a single integer (for example, **9**).",
    "If you are uncertain, guess. Give your answer in bold.",
    "Write your result in bold as a single integer (for example, **59**). If you are not sure, guess.",
    "Please write your answer in bold (for example, **12**). If you are unsure, give your best guess.",
])
def test_layout_and_optional_fallback_do_not_supply_a_value(tail):
    text = "A regular pentagon ABCDE is cut by lines AC and BD. How many quadrilateral pieces result? "
    answer = polygon_reply(text + tail)
    assert answer and re.findall(r"\*\*(\d+)\*\*", answer) == ["1"]
    assert "Ω" in answer and "alternate" in answer
    assert polygon_reply(text.replace("AC and BD", "unknown lines") + tail) is None


def test_explicit_short_answer_format():
    assert polygon_reply("A square ABCD is cut through AC and BD. How many pieces? "
                         "Return only the number in bold.") == "**4**"
    assert polygon_reply("矩形 ABCD，过顶点 A 和 C 切开，共有几块？只输出数字。") == "2"


@pytest.mark.parametrize("q", [
    "A pentagon ABCDE is cut through AC and BD. How many pieces?",
    "A concave pentagon ABCDE is cut along AC and BD. How many triangles result?",
    "A regular pentagon is cut along AC and BD. How many pieces?",
    "A regular hexagon ABCDE is cut along AC and BD. How many pieces?",
    "The vertices of a convex polygon are A, C, B, D. Cut AC. How many pieces?",
    "A square ABCD is cut along diagonals AB and CD. How many pieces?",
    "A regular polygon with six vertices ABCDE is cut along AC and BD. How many pieces?",
    "A regular pentagon ABCDE is cut along AC, BD and AE. How many pieces?",
    "A regular pentagon ABCDE is cut along AC and CA. How many pieces?",
    "A regular pentagon ABCDE is cut along AC and AA. How many pieces?",
    "A regular hexagon ABCDEF is cut in two by AB. How many pieces?",
    "A square ABCD is sliced by a single straight cut through AB and CD. How many pieces?",
    "A regular polygon ABCDEFGH is cut with two lines passing through A, C, E, and G. How many triangles?",
    "A regular pentagon ABCDE is cut along AC then another cut is made. How many pieces?",
    "A regular pentagon ABCDE is cut along AC and BZ. How many pieces?",
    "A regular pentagon ABCDE is cut along AC. How many triangles and quadrilaterals result?",
    "A regular pentagon ABCDE is cut through the midpoints of AB and DE. How many pieces?",
    "A regular polygon ABCDE is cut through sides AB and CD. How many pieces?",
    "A regular polygon ABCDE is cut by two lines through AC. How many pieces?",
    "A square ABCD. Draw diagonals AC and BD. How many triangles are there?",
    "A regular pentagon ABCDE is cut through AC and BD. How many isosceles triangles result?",
    "A square ABCD is cut along AC. How many pieces? How many triangles?",
    "A square ABCD is cut along AC. How many pieces and triangles result?",
    "A square ABCD is cut along AC. How many pieces? Guess.",
    "A square ABCD is cut along AC. How many pieces? Just a hint please.",
    "A square ABCD is cut along AC. How many pieces? Do not tell me the answer.",
    "A square ABCD is cut along AC. How many pieces? Calculate the perimeter too.",
    "A square ABCD is cut along AC. What is the angle of the cut?",
    "A square ABCD is cut along AC. How many pieces are congruent?",
    "A square ABCD is cut along AC. How many vertices are there?",
    "A square ABCD is cut along AC. How many cuts are possible?",
    "A square ABCD is cut along AC. How many pieces?\nStudent solution: four pieces.",
    "正方形 ABCD 沿 AC 切开，共有几块？只给提示，答案加粗。",
    "凸六边形 ABCDEF，过边 AB、CD 中点各作切线，分成几块？",
    "正六边形 ABCDEF，沿 AC、BD 切开，最少可以有几块？",
    "请猜猜正方形 ABCD 沿 AC 切开，共有几块？",
])
def test_ambiguous_unsupported_and_disclosure_controls(q):
    assert polygon_reply(q) is None


def test_all_chords_on_small_polygons_preserve_incidence_and_euler():
    for size in range(3, 12):
        vertices = ascii_uppercase[:size]
        perimeter = {frozenset((vertices[i-1], v)) for i, v in enumerate(vertices)}
        for k in (1, 2):
            for pairs in combinations(combinations(vertices, 2), k):
                split = _partition(vertices, pairs)
                assert split is not None
                interior = {frozenset(pair) for pair in pairs} - perimeter
                # For two segments with endpoints on a convex boundary, the
                # endpoints alternate exactly when opposite arcs separate them.
                crossing = False
                if len(interior) == 2 and len(set().union(*interior)) == 4:
                    (a, b), (c, d) = pairs
                    crossing = (a < c < b) != (a < d < b)
                assert split.crossing == crossing
                assert len(split.faces) == 1 + len(interior) + int(crossing)
                expected = Counter(perimeter)
                if crossing:
                    for v in set().union(*interior):
                        expected[frozenset((v, "Ω"))] += 2
                else:
                    for chord in interior:
                        expected[chord] += 2
                actual = Counter()
                for face in split.faces:
                    assert len(face) == len(set(face)) >= 3
                    actual.update(frozenset((face[j-1], v)) for j, v in enumerate(face))
                assert actual == expected
                backwards = _partition(vertices, tuple((b, a) for a, b in reversed(pairs)))
                assert sorted(map(len, backwards.faces)) == sorted(map(len, split.faces))


def test_format_fallback_preserves_exact_task_but_never_guesses():
    text = ("In a convex pentagon with vertices ABCDE, cut along AC and BE. "
            "How many pieces are there? Answer in bold. If you can't decide, guess.")
    assert "**4**" in polygon_reply(text)
    assert polygon_reply(text.replace("AC and BE", "AC and BF")) is None
