"""Original Chinese prompts with exact worked solutions and misconception distractors."""

from fractions import Fraction as F
from math import comb, factorial, gcd


def draw(key, rng):
    number = rng.randint

    def series(n, hi=15, lo=1):
        return tuple(number(lo, hi) for _ in range(n))

    def ratio():
        p, q = sorted(rng.sample(range(1, 27), 2))
        r = F(p, q)
        return r.numerator, r.denominator

    if key == "h01":
        a, d, n = series(3, 24, 2)
        last = a + (n - 1) * d
        return (
            (a, d, n),
            (a + last) * n // 2,
            f"末项为 {a}+({n}-1)×{d}={last}，首尾配对后和为 {n}×({a}+{last})/2",
            [last * n, a * n, last],
        )
    if key == "h02":
        a, b, c, d = series(4, 13, -13)
        u, v = c - a, d - b
        if not u * v:
            return
        return (
            (a, b, c, d),
            u * u + v * v,
            f"横、纵坐标差为 {u} 和 {v}，距离平方为 ({u})^2+({v})^2",
            [(abs(u) + abs(v)) ** 2, u * u, v * v],
        )
    if key == "h03":
        a, b, c, x = series(4, 12, 2)
        y = 3 * a * x * x - 2 * b * x + c
        return (
            (a, b, c, x),
            y,
            f"逐项求导并代入，斜率为 {3 * a}×{x}^2 - {2 * b}×{x}+{c}",
            [y - c, y + b * x, y + 4 * b * x],
        )
    if key == "h04":
        p = number(5, 30)
        q = number(2, (p * p - 1) // 4)
        return (
            (p, q),
            p * p - 2 * q,
            f"韦达定理给出 u+v={p}、uv={q}，所求为 {p}^2-2×{q}",
            [p * p, p * p - 4 * q, p * p + 2 * q],
        )
    if key == "h05":
        a, b = series(2, 14, 5)
        k = number(2, min(7, a))
        total, boys = comb(a + b, k), comb(a, k)
        return (
            (a, b, k),
            total - boys,
            f"全部 C({a + b},{k})={total} 种中排除全是男生的 C({a},{k})={boys} 种",
            [total, boys, b * comb(a, k - 1)],
        )
    if key == "h06":
        a, b, c = series(3)
        sq = a * a + b * b + c * c
        return (
            (a, b, c),
            F(c * c, sq),
            f"AC1 在底面的投影是 AC，AC1 长度平方为 {sq}，故正弦平方为 {c}^2/{sq}",
            [F(sq - c * c, sq), F(c * c, sq - a * a), F(a * a, sq)],
        )
    if key == "h07":
        a, b = ratio()
        if number(0, 1):
            a, b = b, a
        return (
            (a, b),
            F(b * b - a * a, b * b + a * a),
            f"由正切形式的二倍角公式，所求为 ({b}^2-{a}^2)/({b}^2+{a}^2)",
            [F(a * a - b * b, b * b + a * a), F(2 * a * b, b * b + a * a), F(b - a, b + a)],
        )
    if key == "h08":
        a, b = series(2, 37, 2)
        return (
            (a, b),
            4 * a * b,
            f"两项乘积恒为 {a * b}，均值不等式在 x=√({b}/{a}) 时取等号，最小值的平方为 4×{a * b}",
            [a * b, 2 * a * b, (a + b) ** 2],
        )
    if key == "h09":
        a, b, c = series(3)
        s = F(1, a * a) + F(1, b * b) + F(1, c * c)
        return (
            (a, b, c),
            1 / s,
            f"以 A 为原点、三棱为坐标轴，截距式为 x/{a}+y/{b}+z/{c}=1，距离平方为 1/({s})",
            [s, F(a * a * b * b, a * a + b * b), F(a * b * c, a + b + c)],
        )
    if key == "h10":
        a, k = series(2, 15)
        b = 3 * a * k * k
        peak = 2 * a * k**3
        return (
            (a, b),
            2 * peak - 1,
            f"令导数为零得 x=±{k}，极值为 ±{peak}。须满足 -{peak}<m<{peak}，整数个数为 2×{peak}-1",
            [2 * peak + 1, 2 * peak, peak - 1],
        )
    if key == "h11":
        a, b, d = series(3, 19, 2)
        c2 = a * a + b
        if (a + d) ** 2 <= c2:
            return
        y2 = F(b * ((a + d) ** 2 - c2), c2)
        return (
            (a * a, b, d),
            c2 * y2,
            f"焦半距 c 满足 c^2={c2}。由 PF1={d + 2 * a}、PF2={d} 的平方差得 x={a * (a + d)}/c，代入曲线得 y^2={y2}，所求为 {c2}×({y2})",
            [y2, 4 * c2 * y2, a * a * y2],
        )
    if key == "h12":
        a, b = series(2, 6, 2)
        n = number(4, 9)
        k = number(1, (2 * n - 1) // 3)
        m = 2 * n - 3 * k
        val = a ** (n - k) * b**k
        return (
            (a, b, n, m),
            comb(n, k) * val,
            f"选第二项 k 次时指数是 {2 * n}-3k，故 k={k}，系数为 C({n},{k})×{a}^{n - k}×{b}^{k}",
            [val, comb(n, k) * a**k * b ** (n - k), comb(n, k - 1) * val],
        )
    if key == "c01":
        a, n = number(2, 23), number(2, 9)
        return (
            (a, n, a**n, a),
            n * a ** (n - 1),
            f"这是 x^{n} 在 x={a} 处的导数定义，极限为 {n}×{a}^{n - 1}",
            [a ** (n - 1), n * a**n, (n - 1) * a ** (n - 1)],
        )
    if key == "c02":
        a, b, c, d, x = series(5, 12, 2)
        u, v = a * d - b * c, c * x + d
        if not u:
            return
        return (
            (a, b, c, d, x),
            F(u, v * v),
            f"商法则化简后的分子为 {a}×{d}-{b}×{c}={u}，分母为 {v}^2",
            [F(-u, v * v), F(u, v), F(a, v)],
        )
    if key == "c03":
        a, b = series(2, 13, 2)
        l, h = sorted(rng.sample(range(1, 16), 2))
        u, v = F(a * (h**3 - l**3), 3), F(b * (h * h - l * l), 2)
        return (
            (a, b, l, h),
            u + v,
            f"用原函数 {a}x^3/3+{b}x^2/2 在 {h} 与 {l} 处作差，两项分别为 {u} 和 {v}",
            [u, v, u + 2 * v],
        )
    if key == "c04":
        a, b, x, y = series(4, 10, 2)
        val = 2 * a * x * y + b * y * y
        return (
            (a, b, x, y),
            val,
            f"固定 y={y}，对 x 求导后代入得到 {2 * a}×{x}×{y}+{b}×{y}^2",
            [a * x * x + 2 * b * x * y, val - b * y * y, val - a * x * y],
        )
    if key == "c05":
        a, b, c = series(3, 13, 2)
        u, v = 2 * a - 1, b * c * (c - 1)
        return (
            (a, b, c),
            u + v,
            f"在 1 处，乘积的二阶导数为 0+2×{a}-1={u}，幂函数项贡献 {b}×{c}×{c - 1}={v}",
            [v, u + v + 1, 1 + b * c],
        )
    if key == "c06":
        b, n, a = number(2, 14), number(2, 5), number(2, 10)
        end = a * a + b
        val = F(end ** (n + 1) - b ** (n + 1), 2 * n + 2)
        return (
            (b, n, a),
            val,
            f"令 u=x^2+{b}，du=2x dx。上下限变为 {end} 和 {b}，积分为 ({end}^{n + 1}-{b}^{n + 1})/{2 * n + 2}",
            [2 * val, F(end ** (n + 1), 2 * n + 2), val / (n + 1)],
        )
    if key == "c07":
        a, b, c, x, y = series(5, 10, 2)
        k = a * x * x + b * x * y + c * y * y
        u, v = 2 * a * x + b * y, b * x + 2 * c * y
        return (
            (a, b, c, k, x, y),
            F(-u, v),
            f"两边对 x 求导，在 ({x},{y}) 处得 {u}+{v}y'=0，解得 y'=-{u}/{v}",
            [F(u, v), F(-v, u), F(-a * x, c * y)],
        )
    if key == "c08":
        p, q = ratio()
        val = F(p * q, (q - p) ** 2)
        return (
            (p, q),
            val,
            f"几何级数在收敛区间内逐项求导后乘公比 r，得 r/(1-r)^2。代入 r={p}/{q} 得 {p * q}/{(q - p) ** 2}",
            [F(p, q - p), F(q * q, (q - p) ** 2), F(p * p, (q - p) ** 2)],
        )
    if key == "c09":
        a, b, c = series(3, 13, 2)
        u, v = -a * c, b + a * a * c
        return (
            (a, b, c),
            -a * v,
            f"代入初值得 y'(0)={u}，求导得 y''(0)={b}-{a}×({u})={v}，再求导为 -{a}×{v}",
            [a * v, -(a**3) * c, v],
        )
    if key == "c10":
        a, b = series(2, 22, 2)
        k = a**3 * b**2
        return (
            (a, b),
            F(k, 60),
            f"令 x={a}u，y={b}v，含雅可比的系数为 {k}。单位三角形上先积 v 再积 u 得 (1/3-1/2+1/5)/2=1/60",
            [F(k, 30), F(k, 6), F(k, 60 * a * b)],
        )
    if key == "c11":
        a = number(4, 25)
        b = number(1, a - 1)
        s, u = F(a**3, 3) - a * b * b, F(2 * b**3, 3)
        return (
            (a, b * b),
            s + 2 * u,
            f"零点为 {b}，全区间有向积分为 {s}。左段在轴下，面积为 {u}，故总面积为 ({s})+2×({u})",
            [abs(s), s + u, u],
        )
    if key == "c12":
        a, b, n = series(3, 8, 2)
        val = sum(factorial(n) // factorial(k) * a**k * b ** (n - k) for k in range(n + 1))
        return (
            (a, b, n),
            val,
            f"展开指数函数与几何级数并提取 x^{n} 项，乘 {n}! 后得到 ∑(k=0 至 {n}) {n}!·{a}^k·{b}^({n}-k)/k!",
            [F(val, factorial(n)), (a + b) ** n, val - a**n],
        )
    if key == "l01":
        a, b, c, d = series(4)
        return (
            (a, b, c, d),
            a * d - b * c,
            f"主对角线乘积减去副对角线乘积，得 {a}×{d}-{b}×{c}",
            [b * c - a * d, a * d + b * c, a * d],
        )
    if key == "l02":
        a, b, c, u, v, w = series(6, 12, -12)
        val = a * u + b * v + c * w
        return (
            (a, b, c, u, v, w),
            val,
            f"对应坐标乘积依次为 {a * u}、{b * v}、{c * w}，三项相加",
            [val - a * u, val - b * v, val - c * w],
        )
    if key == "l03":
        a, b, c, d, e, f, g, h = series(8)
        return (
            (a, b, c, d, e, f, g, h),
            a * f + b * h,
            f"取 A 第一行与 B 第二列作内积，得 {a}×{f}+{b}×{h}",
            [a * e + b * g, e * b + f * d, c * f + d * h],
        )
    if key == "l04":
        a, b, c, d, e, f = series(6)
        return (
            (a, b, c, d, e, f),
            a * a + d * d + f * f,
            f"上三角矩阵相乘时对角元对应相乘，迹为 {a}^2+{d}^2+{f}^2",
            [(a + d + f) ** 2, a + d + f, a * a + d * d + f * f + b * b + c * c + e * e],
        )
    if key == "l05":
        a, b, c, d, e, f = series(6, 16, 2)
        u, v = c * e - b * f, a * e - b * d
        if not u * v:
            return
        return (
            (a, b, c, d, e, f),
            F(u, v),
            f"用克拉默法则，系数行列式为 {v}，把第一列换成右端后为 {u}，所求为 ({u})/({v})",
            [F(-u, v), F(a * f - c * d, v), F(v, u)],
        )
    if key == "l06":
        a, b, c, u, v, w = series(6, 9)
        s, t = a * u + b * v + c * w, u * u + v * v + w * w
        return (
            (a, b, c, u, v, w),
            F(s * s, t),
            f"两向量内积为 {s}，方向向量长度平方为 {t}，投影长度平方为 {s}^2/{t}",
            [F(s, t), F(s * s, t * t), F(s * s, a * a + b * b + c * c)],
        )
    if key == "l07":
        a, b, c, d, e, f, g, h, i = series(9, 9)
        det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
        cofactor = c * d - a * f
        if not det * cofactor:
            return
        return (
            (a, b, c, d, e, f, g, h, i),
            F(cofactor, det),
            f"行列式沿第一行展开为 {det}，第 3 行第 2 列的代数余子式为 {c}×{d}-{a}×{f}={cofactor}，将代数余子式除以行列式",
            [F(-cofactor, det), F(g * b - a * h, det), cofactor],
        )
    if key == "l08":
        p, q, k = series(3, 16)
        a, b, c = p * p + k, p * q, q * q + k
        val = k + p * p + q * q
        return (
            (a, b, b, c),
            val,
            f"特征方程为 λ^2-{a + c}λ+{a * c - b * b}=0，因式分解为 (λ-{k})(λ-{val})=0，取较大根",
            [k, a + c, max(a, c)],
        )
    if key == "l09":
        b, c, d, e, f, g, h, i = series(8, 10)
        target = number(2, 70)
        u, v = e * i - f * h, c * (d * h - e * g) - b * (d * i - f * g)
        if not u or v == target:
            return
        return (
            (b, c, d, e, f, g, h, i, target),
            F(target - v, u),
            f"沿第一行展开给出 ({u})t+({v})={target}，故 t=({target - v})/({u})",
            [F(target + v, u), F(target, u), F(v - target, u)],
        )
    if key == "l10":
        c, a, b = series(3, 17, 2)
        return (
            (c, a, b),
            F(c * c * a * b, a + b),
            f"柯西不等式给出下界 {c}^2/(1/{a}+1/{b})，在 {a}x={b}y 时达到",
            [F(c * c * (a + b), 4), F(a * b * c, a + b), F(c * c, a + b)],
        )
    if key == "l11":
        a, d = rng.sample(range(2, 10), 2)
        b, n = series(2, 9, 2)
        val = b * (a**n - d**n) // (a - d)
        return (
            (a, b, d, n),
            val,
            f"上三角矩阵幂的右上角是等比和 {b}×({a}^{n}-{d}^{n})/({a}-{d})",
            [val // b, b**n, val - b * d ** (n - 1)],
        )
    if key == "l12":
        a, b, u, v, w = series(5, 11)
        s, t = w - a * u - b * v, a * a + b * b + 1
        if not s:
            return
        return (
            (a, b, u, v, w),
            F(s * s, t),
            f"列空间的法向量为 (-{a},-{b},1)，与 b 的内积为 {s}。最小残差平方为 ({s})^2/{t}",
            [s * s, F(s * s, t * t), F(s * s, t - 1)],
        )
    if key == "s01":
        n, m, u, v = series(4, 42, 2)
        total = n * m + u + v
        return (
            (n, m, u, v),
            F(total, n + 2),
            f"原总和为 {n * m}，新总和为 {total}，除以新容量 {n + 2}",
            [F(total, n + 1), F(m + u + v, 3), F(total, n)],
        )
    if key == "s02":
        a, b = series(2, 38, 2)
        n = a + b
        return (
            (a, b),
            F(a * b, comb(n, 2)),
            f"不计顺序，共 C({n},2)={comb(n, 2)} 种球对，异色有 {a}×{b}={a * b} 种",
            [F(2 * a * b, n * n), F(a * b, n * (n - 1)), 1 - F(a * b, comb(n, 2))],
        )
    if key == "s03":
        u, v, a, b = series(4, 10, 2)
        return (
            (u * u, v * v, a, b),
            (a * u) ** 2 + (b * v) ** 2,
            f"独立时协方差为零，方差为 {a}^2×{u * u}+{b}^2×{v * v}",
            [(a * u + b * v) ** 2, a * u * u + b * v * v, (a * u) ** 2],
        )
    if key == "s04":
        n = number(5, 45)
        s = number(2, 2 * n)
        k = n - abs(s - n - 1)
        return (
            (n, s),
            F(k, n * n),
            f"第一枚点数从 {max(1, s - n)} 到 {min(n, s - 1)}，共 {k} 种满足条件的有序对，样本空间大小为 {n * n}",
            [F(k + 1, n * n), F(k - 1, n * n), F(1, 2 * n - 1)],
        )
    if key == "s05":
        a, b, c = series(3, 9, 2)
        u, v, w = sorted(rng.sample(range(1, 16), 3))
        n = a + b + c
        mean = F(a * u + b * v + c * w, n)
        moment = F(a * u * u + b * v * v + c * w * w, n)
        val = moment - mean**2
        return (
            (a, u, b, v, c, w),
            val,
            f"总数为 {n}，均值为 {mean}，平方的均值为 {moment}，总体方差为 ({moment})-({mean})^2",
            [val * n / (n - 1), moment, mean],
        )
    if key == "s06":
        a, b, c, d = series(4, 16)
        x, y = F(a, a + b), F(c, c + d)
        return (
            (a, b, c, d),
            x / (x + y),
            f"两袋取红球的概率为 {x}、{y}，先验相同，后验为 ({x})/(({x})+({y}))",
            [y / (x + y), F(a, a + c), x],
        )
    if key == "s07":
        n = number(4, 10)
        p, q = sorted(rng.sample(range(1, 9), 2))
        if gcd(p, q) != 1:
            return
        k = number(1, n - 1)
        one = F(p**k * (q - p) ** (n - k), q**n)
        return (
            (n, p, q, k),
            comb(n, k) * one,
            f"单个满足条件的成功序列概率为 {one}，共有 C({n},{k})={comb(n, k)} 个这样的序列，两者相乘",
            [one, comb(n, k - 1) * one, comb(n, k) * F((q - p) ** k * p ** (n - k), q**n)],
        )
    if key == "s08":
        a, b, c, d = series(4, 45)
        val = F(-3 * a - b + c + 3 * d, 10)
        return (
            (a, b, c, d),
            val,
            f"横坐标均值为 5/2，离差平方和为 5，离差乘积和为 {5 * val}，斜率为 ({5 * val})/5",
            [F(d - a, 3), F(a + 2 * b + 3 * c + 4 * d, 30), 2 * val],
        )
    if key == "s09":
        n, k = number(3, 21), number(2, 8)
        tail = sum(i**k for i in range(n))
        return (
            (n, k),
            n - F(tail, n**k),
            f"由尾和公式，期望为 ∑(i=0 至 {n - 1}) [1-(i/{n})^{k}]={n}-{tail}/{n**k}",
            [F(n + 1, 2), F(tail, n**k), F(k * n, k + 1)],
        )
    if key == "s10":
        p, q = ratio()
        r = F(p, q)
        return (
            (p, q),
            (1 + r) / (r * r),
            f"令 p={r}，从空状态和已有一次成功状态起的期望为 E、H。由 E=1+(1-p)E+pH、H=1+(1-p)E，得 E=(1+p)/p^2",
            [2 / r, 1 / (r * r), 2 / (r * r)],
        )
    if key == "s11":
        a, b = series(2, 20)
        m2, m3 = a * a + a, a**3 + 3 * a * a + a
        val = m3 - 3 * b * m2 + 3 * b * b * a - b**3
        return (
            (a, b),
            val,
            f"泊松分布的前三阶原点矩为 {a}、{m2}、{m3}。展开后期望为 {m3}-3×{b}×{m2}+3×{b}^2×{a}-{b}^3",
            [(a - b) ** 3, val - a, m3 - b**3],
        )
    if key == "s12":
        n = number(5, 23)
        k = number(1, n - 2)
        m = n - k
        derange = sum((-1) ** i * (factorial(m) // factorial(i)) for i in range(m + 1))
        val = F(comb(n, k) * derange, factorial(n))
        return (
            (n, k),
            val,
            f"先选 {k} 个固定点，其余 {m} 个须错排。容斥求得错排数 ∑(i=0 至 {m}) (-1)^i·{m}!/i!={derange}，所求为 C({n},{k})×{derange}/{n}!",
            [F(1, factorial(k)), F(derange, factorial(n)), val * k],
        )
    raise KeyError(key)
