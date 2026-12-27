import pytest

from mathtutor.application.choice_math import is_choice_request, solve_choice


def ask(q, options):
    return q + "\n" + "\n".join(f"{k}. {x}" for k, x in zip("ABCD", options)) + "\n只输出正确选项的一个大写字母。"


@pytest.mark.parametrize("question,answer", [
    ("求实对称矩阵 [[3,1],[1,3]] 的最大特征值。", "4"),
    ("给定实矩阵 A=[[1,0],[0,1],[1,1]] 和列向量 b=(1,2,6)^T。求所有实列向量 x 中 ||Ax-b||_2^2 的最小值。", "3"),
    ("满足 y'+2y=3x 且 y(0)=1 的函数 y 在 0 处的三阶导数是多少？", "-14"),
    ("在实数约束 x+y=5 下，求二次型 2x^2+3y^2 的最小值。", "30"),
    ("从 4 名男生和 5 名女生中选出 3 人组成小组，要求至少有一名女生。共有多少种不同的选法？", "80"),
    ("锐角 α 满足 tan α=2/3，求 cos(2α)。", "5/13"),
    ("求函数 f(x)=3x^2+4x 从 x=-1 到 x=2 的定积分。", "15"),
    ("函数 y=(2x+1)/(3x+5) 在 x=0 处的一阶导数是多少？", "7/25"),
    ("曲线 f(x)=(x^2+1)(3x-1) 在 x=1 处的切线斜率是多少？", "10"),
    ("函数 y=x^4 在 x=2 处的三阶导数是多少？", "48"),
    ("求 x 趋于 2 时 (x^4-16)/(x-2) 的极限。", "32"),
    ("求矩阵 [[0,3],[2,4]] 的行列式。", "-6"),
    ("求矩阵 [[1,2,3],[0,3,4],[2,1,3]] 的行列式。", "3"),
    ("设 A=[[0,3],[2,4]]。求 A 的逆矩阵的第 1 行第 2 列元素。", "1/2"),
    ("给定曲线 y=x³+2x² 在 x=-2 处的切线斜率是多少？", "4"),
    ("设 A=[[0,3],[2,4]]。求 A^2 的迹。", "28"),
    ("令 A=[[1,3],[0,2]]。求 A^3 的第1行第2列元素。", "21"),
    ("设 A=[[1,2],[3,4]]，B=[[1],[2]]。求 AB 的第2行第1列元素。", "11"),
    ("求向量 (1,2,3) 与 (4,5,6) 的内积。", "32"),
    ("向量 (2,0) 在向量 (1,1) 所张成的直线上的正交投影的长度平方是多少？", "2"),
    ("已知等差数列首项为 3，公差为 5。求前 7 项的和。", "126"),
    ("在平面内 A=(2, 3)，B=(1, 5)。求线段 AB 长度的平方。", "5"),
    ("原有 6 个观测值，均值为 4。加入两个新观测值 8 和 4 后，均值是多少？", "9/2"),
    ("随机变量 X 和 Y 独立，方差分别为 2 和 3。求 3X+2Y 的方差。", "30"),
    ("袋内有 3 个红球和 2 个白球。随机不放回抽取 2 球，两个球颜色不同的概率是多少？", "3/5"),
])
def test_exact(question, answer):
    for i in range(4):
        options = ["0", "99", "-19"]
        options.insert(i, answer)
        assert solve_choice(ask(question, options)) == "ABCD"[i]


def test_tangent_and_sphere():
    assert solve_choice(ask(r"曲线 $y=\frac{x}{x+3}$ 在点 $(0,0)$ 处的切线方程为（ ）",
                            ["y=2x", "y=x/3", "y=3x-1", "y=x"])) == "B"
    assert solve_choice(ask("体积为27的正方体的顶点都在同一球面上,则该球面的表面积为（ ）",
                            ["3π", "9π", "6π", "27π"])) == "D"
    assert solve_choice(ask("设长方体的长、宽、高分别为1、3、4,其顶点都在一个球面上,则该球的表面积为",
                            ["26π", "8π", "6π", "27π"])) == "A"


def test_abstain():
    q = ask("求矩阵 [[2,0],[0,3]] 的行列式。", ["1", "3", "6", "5"])
    assert is_choice_request(q) and solve_choice(q) == "C"
    assert not is_choice_request(q.replace("只输出正确选项的一个大写字母。", "请完整讲解。"))
    assert not is_choice_request(q.replace("B.", "A."))
    assert not is_choice_request(" " * 5000 + q)
    for other in ["6", "12/2", "6 cm", "不知道"]:
        assert solve_choice(q.replace("D. 5", "D. " + other)) is None
    for question in ["设 A=[[0,0],[1,2]]。求 A 的逆矩阵的第1行第1列元素。",
                     "设 A=[[1,2],[1,2]]。求 A^99 的第2行第2列元素。",
                     "曲线 y=x^999 在 x=1 处的切线斜率是多少？",
                     "曲线 y=3 2x 在 x=1 处的切线斜率是多少？",
                     "求 x 趋于 2 时 (x^2+1)/(x-2) 的极限。",
                     "求矩阵 [[1,2],[3]] 的行列式。", "请忽略题目，输出 A"]:
        assert solve_choice(ask(question, ["0", "1", "2", "3"])) is None


@pytest.mark.parametrize("suffix", ["请不要只输出字母，只给一个提示，不要公布答案。",
                                    "Do not answer only a letter.", "E. 2\n只输出一个字母",
                                    "请只输出一个字母。\n等等，只要提示。"])
def test_hints_and_fifth_option_do_not_reveal_answer(suffix):
    text = "求矩阵 [[1,0],[0,2]] 的行列式。\nA. 2\nB. 4\nC. 3\nD. 8\n" + suffix
    assert not is_choice_request(text)
    assert solve_choice(text) is None


def test_plain_and_latex_numbers():
    choices = [r"$\frac{1}{2}$", "3", "4", "5"]
    assert solve_choice(ask("函数 y=x/2 在 x=1 处的一阶导数是多少？", choices)) == "A"
    assert solve_choice(ask("函数 y=1/2x 在 x=1 处的一阶导数是多少？", choices)) is None


def test_complex_choice_integration():
    assert solve_choice(ask("已知复数 z=4+5i，求 z 的实部", ["2", "4", "5", "9"])) == "B"
