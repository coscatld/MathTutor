"""Second solver. Takes only published stems, never draw(), keys or explanations."""

import re
from fractions import Fraction as F
from math import comb, factorial, isqrt

from .templates import TEMPLATES

PATTERNS = {
    key: re.compile(r"(-?\d+)".join(re.escape(x) for x in template.split("{}")))
    for key, (_, template) in TEMPLATES.items()
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def dot(x, y):
    return sum(a * b for a, b in zip(x, y, strict=True))


def norm2(x):
    return dot(x, x)


def polarization(x, y):
    return (norm2([a + b for a, b in zip(x, y)]) - norm2(x) - norm2(y)) * F(1, 2)


def cross(x, y):
    a, b, c = x
    d, e, f = y
    return b * f - c * e, c * d - a * f, a * e - b * d


def simpson(f, l, h):
    return F(h - l, 6) * (f(l) + 4 * f(F(l + h, 2)) + f(h))


def matrix3(params):
    return [params[i : i + 3] for i in (0, 3, 6)]


def reduce_rows(matrix, rhs=None):
    """Gauss-Jordan determinant and optional solution, including zero pivots."""
    rows = [list(map(F, r)) for r in matrix]
    n = len(rows)
    if rhs is not None:
        for r, y in zip(rows, rhs, strict=True):
            r.append(F(y))
    det = F(1)
    for i in range(n):
        j = next((j for j in range(i, n) if rows[j][i]), None)
        if j is None:
            require(rhs is None, "singular system")
            return F(0), None
        if i != j:
            rows[i], rows[j] = rows[j], rows[i]
            det *= -1
        t = rows[i][i]
        det *= t
        rows[i] = [a / t for a in rows[i]]
        for j in range(n):
            if j != i:
                factor = rows[j][i]
                rows[j] = [b - factor * a for a, b in zip(rows[i], rows[j])]
    return det, [r[-1] for r in rows] if rhs is not None else None


def solve(key, question):
    match = PATTERNS[key].fullmatch(question)
    require(match is not None, f"malformed question in {key}")
    params = tuple(map(int, match.groups()))
    require(TEMPLATES[key][1].format(*params) == question, "noncanonical question")
    return F(alternate(key, params))


def alternate(key, data):
    if key == "h01":
        a, d, n = data
        return sum(range(a, a + n * d, d))
    if key == "h02":
        u, v = data[:2], data[2:]
        return norm2(u) + norm2(v) - 2 * dot(u, v)
    if key == "h03":
        a, b, c, t = data

        def f(x):
            return ((a * x - b) * x + c) * x

        return F(f(t - 2) - 8 * f(t - 1) + 8 * f(t + 1) - f(t + 2), 12)
    if key == "h04":
        p, q = data
        disc = p * p - 4 * q
        require(disc > 0, "non-real or repeated roots")
        return F(p * p + disc, 2)
    if key == "h05":
        a, b, k = data
        return sum(comb(a, k - i) * comb(b, i) for i in range(1, k + 1))
    if key == "h06":
        a, b, c = data
        diag = (a, b, c)
        proj = (a, b, 0)
        return 1 - F(dot(diag, proj) ** 2, norm2(diag) * norm2(proj))
    if key == "h07":
        a, b = data
        sin2 = 1 / (1 + F(b, a) ** 2)
        return 1 - 2 * sin2
    if key == "h08":
        a, b = data
        # At the stationary point x^2=b/a, limits at both endpoints are +∞.
        z = F(b, a)
        return a * a * z + 2 * a * b + b * b / z
    if key == "h09":
        a, b, c = data
        n = cross((a, 0, -c), (0, b, -c))
        return F(dot((0, 0, c), n) ** 2, norm2(n))
    if key == "h10":
        a, b = data
        # Positive discriminant; subtract 1 to exclude a repeated root at equality.
        largest = isqrt((4 * b**3 - 1) // (27 * a))
        return 2 * largest + 1
    if key == "h11":
        a2, b, d = data
        a = isqrt(a2)
        require(a * a == a2, "non-square axis")
        p, q, r2 = d, d + 2 * a, 4 * (a2 + b)
        area2 = F(4 * p * p * q * q - (p * p + q * q - r2) ** 2, 16)
        require(area2 > 0, "impossible focal triangle")
        return area2
    if key == "h12":
        a, b, n, target = data
        poly = {0: 1}
        for _ in range(n):
            nxt = {}
            for exponent, v in poly.items():
                for e, c in [(2, a), (-1, b)]:
                    nxt[exponent + e] = nxt.get(exponent + e, 0) + v * c
            poly = nxt
        return poly[target]
    if key == "c01":
        a, n, b, x = data
        require(a == x and b == a**n, "inconsistent power limit")
        return sum(a**k * x ** (n - 1 - k) for k in range(n))
    if key == "c02":
        a, b, c, d, x = data
        # Split into a constant and a shifted reciprocal.
        remainder = b - F(a * d, c)
        return -remainder / c / (x + F(d, c)) ** 2
    if key == "c03":
        a, b, l, h = data
        return simpson(lambda x: (a * x + b) * x, l, h)
    if key == "c04":
        a, b, x, y = data

        def f(t):
            return t * y * (a * t + b * y)

        return F(f(x + 1) - f(x - 1), 2)
    if key == "c05":
        a, b, c = data
        return 2 * (comb(a, 1) - F(1, 2) + b * comb(c, 2))
    if key == "c06":
        b, n, a = data
        return sum(F(comb(n, i) * b ** (n - i) * a ** (2 * i + 2), 2 * i + 2) for i in range(n + 1))
    if key == "c07":
        a, b, c, k, x, y = data

        def f(i, j):
            return a * i * i + b * i * j + c * j * j

        require(f(x, y) == k, "point off curve")
        return F(f(x - 1, y) - f(x + 1, y), f(x, y + 1) - f(x, y - 1))
    if key == "c08":
        p, q = data
        r = F(p, q)
        require(0 < r < 1, "divergent series")
        # Subtract the shifted series. The remaining terms form a geometric sum.
        geometric = 1 / (1 - r) - 1
        return geometric / (1 - r)
    if key == "c09":
        a, b, c = data
        # Particular linear solution plus homogeneous exponential.
        intercept = -F(b, a * a)
        return (c - intercept) * (-a) ** 3
    if key == "c10":
        a, b = data
        # Integrate x first at fixed y, then expand y*(a-a*y/b)^3/3.
        return sum(
            F(comb(3, j) * (-1) ** j * a**3, 3 * b**j) * F(b ** (j + 2), j + 2) for j in range(4)
        )
    if key == "c11":
        a, k = data
        r = isqrt(k)
        require(r * r == k and 0 < r < a, "invalid crossing")

        def height(x):
            return abs(x * x - k)

        return simpson(height, 0, r) + simpson(height, r, a)
    if key == "c12":
        a, b, n = data
        # Differentiate (1-bx)f=exp(ax) recursively.
        d = 1
        for k in range(1, n + 1):
            d = a**k + b * k * d
        return d
    if key == "l01":
        a, b, c, d = data
        return reduce_rows([[a, b], [c, d]])[0]
    if key == "l02":
        return polarization(data[:3], data[3:])
    if key == "l03":
        a, b, c, d, e, f, _g, h = data
        # Strassen's product M3+M5 independently reconstructs the upper-right entry.
        m3 = a * (f - h)
        m5 = (a + b) * h
        return m3 + m5
    if key == "l04":
        a, b, c, d, e, f = data
        m = [[a, b, c], [0, d, e], [0, 0, f]]
        return sum(dot(row, col) for row, col in zip(m, zip(*m)))
    if key == "l05":
        a, b, c, d, e, f = data
        return reduce_rows([[a, b], [d, e]], [c, f])[1][0]
    if key == "l06":
        u, v = data[:3], data[3:]
        return norm2(u) - F(norm2(cross(u, v)), norm2(v))
    if key == "l07":
        return reduce_rows(matrix3(data), [0, 0, 1])[1][1]
    if key == "l08":
        a, b, c, d = data
        require(b == c, "matrix is not symmetric")
        # The generator uses a shifted rank-one matrix. Here solve its
        # characteristic polynomial using only the published entries.
        trace = a + d
        det = reduce_rows([[a, b], [c, d]])[0]
        discriminant = trace * trace - 4 * det
        root = isqrt(int(discriminant))
        require(root * root == discriminant, "non-square spectral discriminant")
        return F(trace + root, 2)
    if key == "l09":

        def det(x):
            return reduce_rows(matrix3((x,) + data[:-1]))[0]

        intercept = det(0)
        return (data[-1] - intercept) / (det(1) - intercept)
    if key == "l10":
        c, a, b = data
        x = F(c * b, a + b)
        return a * x * x + b * (c - x) ** 2
    if key == "l11":
        a, b, d, n = data
        v = (0, 1)
        for _ in range(n):
            v = dot((a, b), v), dot((0, d), v)
        return v[0]
    if key == "l12":
        a, b, u, v, w = data
        _, (x, y) = reduce_rows([[1 + a * a, a * b], [a * b, 1 + b * b]], [u + a * w, v + b * w])
        return norm2((x - u, y - v, a * x + b * y - w))
    if key == "s01":
        n, m, u, v = data
        return m + F((u - m) + (v - m), n + 2)
    if key == "s02":
        a, b = data
        n = a + b
        return F(a, n) * F(b, n - 1) + F(b, n) * F(a, n - 1)
    if key == "s03":
        s, t, a, b = data
        u, v = isqrt(s), isqrt(t)
        require((u * u, v * v) == (s, t), "invalid sign surrogate")
        return F(sum((a * x + b * y) ** 2 for x in (-u, u) for y in (-v, v)), 4)
    if key == "s04":
        n, t = data
        faces = range(1, n + 1)
        return F(sum(x + y == t for x in faces for y in faces), n * n)
    if key == "s05":
        a, u, b, v, c, w = data
        sample = [u] * a + [v] * b + [w] * c
        mean = F(sum(sample), len(sample))
        return sum((x - mean) ** 2 for x in sample) / len(sample)
    if key == "s06":
        a, b, c, d = data
        # Equalize bag sizes by replicating all balls, preserving conditional draws.
        red_a, red_b = a * (c + d), c * (a + b)
        return F(red_a, red_a + red_b)
    if key == "s07":
        n, p, q, k = data
        require(0 < p < q, "invalid Bernoulli probability")
        dp = [1] + [0] * n
        for _ in range(n):
            dp = [v * (q - p) + (dp[i - 1] * p if i else 0) for i, v in enumerate(dp)]
        return F(dp[k], q**n)
    if key == "s08":
        pairs = [(i - j, data[i] - data[j]) for i in range(4) for j in range(i)]
        return F(sum(x * y for x, y in pairs), sum(x * x for x, y in pairs))
    if key == "s09":
        n, k = data
        return F(sum(i * (i**k - (i - 1) ** k) for i in range(1, n + 1)), n**k)
    if key == "s10":
        p, q = data
        r = F(p, q)
        require(0 < r < 1, "invalid success probability")
        # Renewal blocks end at F, SF, or SS; only SS terminates the process.
        fail = (1 - r) + r * (1 - r)
        cost = (1 - r) + 2 * r * (1 - r) + 2 * r * r
        return cost / (1 - fail)
    if key == "s11":
        a, b = data
        delta = a - b
        return a + 3 * a * delta + delta**3
    if key == "s12":
        n, k = data
        require(1 <= k <= n - 2, "invalid number of fixed points")
        old, current = 1, 0
        for j in range(2, n - k + 1):
            old, current = current, (j - 1) * (current + old)
        return F(current, factorial(k) * factorial(n - k))
    raise KeyError(key)
