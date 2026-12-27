"""Independent checks for the authored high-school exercise extension.

The equations below are second transcriptions of the printed givens. They
do not call author-side computations. Stem and explanation revisions are
frozen separately so edits require reviewing the actual text again.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import unicodedata

from sympy import (
    E, Expr, Matrix, Rational as R, acos, cos, diff, exp, factor, limit, log,
    pi, prod, simplify, sin, solve, sqrt, symbols,
)
from mathtutor.question_bank.highschool import FAMILIES, grade, questions

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "docs" / "HIGHSCHOOL_BANK_AUDIT.json"
x, t, a, b = symbols("x t a b", real=True)


def derivative_checks():
    def slope(expr, point):
        return diff(expr, x).subs(x, point)

    def tangent(expr, point):
        return expr.subs(x, point) + slope(expr, point)*(x-point)

    def extrema(expr):
        # For a polynomial derivative, a real root changes sign iff its
        # multiplicity is odd. No finite sampling for an interval proof.
        from sympy import roots
        return [v for v, m in roots(expr, x).items() if v.is_real and m % 2]

    def peak(expr):
        return [v for v in solve(diff(expr, x), x) if v.is_positive][0]

    def closed(expr, left, right):
        points = [left, right] + [p for p in solve(diff(expr, x), x) if left < p < right]
        return [expr.subs(x, p) for p in points]

    car = x**2+3*x
    # Represent a differentiable function locally by its linear part; the
    # residual o(h) vanishes on dividing each fixed multiple of h by h.
    yield "d01", [
        (3, limit(4*3*x/(2*x), x, 0)),
        (car.subs(x, 2), limit((car.subs(x, 2+t)-car.subs(x, 2))/t, t, 0)),
        (2-(-3), limit((-2*(2*x)+2*(-3*x))/x, x, 0)),
        (R(-4, 3), solve(-4*a/3-8, a)[0]),
        (limit((x*x-1)/(x-1), x, 1), limit(5*(x*x-x)/(x-1), x, 1)),
    ]
    # Hermite interpolation realizes all four prescribed values and slopes.
    c, d = symbols("c d")
    f = a*x**3+b*x**2+c*x+d
    f = f.subs(solve([f.subs(x, 1)-5, f.subs(x, 2)-1, slope(f,1)-4, slope(f,2)+3], [a,b,c,d]))
    g = f.subs(x, f)
    yield "d02", [
        (2+1, slope((2*x+1)**4, 1)), (sqrt(3+1), slope(sqrt(3*x+1), 1)),
        (cos(pi/3), slope(sin(pi*x/3), 1)/pi), (5, solve(slope(log(x*x+a*x+5), 0)-2, a)[0]),
        (slope(g, 2), slope(g**2, 2)),
    ]
    f, g = 2+a*x, 4+b*x
    z = solve([slope(f*g,0)-10, slope(f/g,0)-R(1,8)], [a,b])
    yield "d03", [
        (slope(x*x, 2), slope(x*x*(x+1),2)), ((1+3)**2, slope((2*x+1)/(x+3),1)),
        (log(1), slope(x*x*log(x),1)), (slope((x-1)**2,1), solve(slope((x-1)*(a+b*(x-1)),1)-7,a)[0]),
        ((4*a-2*b).subs(z), z[a]),
    ]
    p = x*x+2*x
    contact = solve(slope(p,t)-8,t)[0]
    line = tangent(x**3,-1)
    external = -tangent(x*x, t).subs(x, 1)-3
    yield "d04", [
        (slope(x*x+1,2), tangent(x*x+1,2).subs(x,0)),
        (contact, p.subs(x,contact)), (-1/R(-1,6), solve(-slope(x*x,t)/6+1,t)[0]),
        (line.subs(x,0), abs(solve(line,x)[0]*line.subs(x,0))/2),
        (external.expand().coeff(t,1), prod(solve(external,t))),
    ]
    e = x**4-8*x*x+3
    minimums = [v for v in extrema(diff(e, x)) if diff(e,x,2).subs(x,v)>0]
    da = (x-a)*(x-1)*(x+2)
    yield "d05", [
        (min(solve((x-2)*(x+3),x)), max(solve((x-2)*(x+3),x))),
        (solve(-(x-4)**2,x)[0], len(extrema(-(x-4)**2))),
        (len(solve((x+1)**2*(x-3)**3,x)), len(extrema((x+1)**2*(x-3)**3))),
        (max(minimums), sum(e.subs(x,v) for v in minimums)),
        (len(extrema(da.subs(a,0))), sum(len(extrema(da.subs(a,v)))==1 for v in {1,-2})),
    ]
    cubic = x**3-3*a*x
    z = solve([cubic-16,diff(cubic,x)], [x,a],dict=True)[0]
    h = cubic.subs(a,4)
    r = solve([cubic+16,diff(cubic,x)], [x,a],dict=True)[0]
    from sympy import discriminant
    from sympy import oo, Integers
    count = solve(discriminant(h+b,x)>0,b)
    assert count.as_set().inf != -oo and count.as_set().sup != oo
    yield "d06", [
        (z[x], z[a]), (len(solve(diff(x**3,x),x)), len(extrema(diff(x**3,x)))),
        (h.subs(x,-2), len(count.as_set().intersect(Integers))),
        (solve(slope(cubic,3), a)[0], (cubic.subs(x,-3)-cubic.subs(x,3)).subs(a,9)),
        (r[x], r[x]+r[a]),
    ]
    h = x**3-3*x
    vals = closed(x+9/x,1,6)
    yield "d07", [
        (peak(x*x-6*x+4), min(closed(x*x-6*x+4,1,4))),
        (h.subs(x,1), max(closed(h,0,3))), (peak(x+9/x), max(vals)-min(vals)),
        (solve(x-2,x)[0], min(abs(i-2)-R(i,2) for i in [0,2,5])),
        (peak(h), max(solve(h-2,x))),
    ]
    # For x>0 the denominators of the following derivatives are
    # positive. Factorizations verify the sign changes and boundary cases.
    assert simplify(diff(x-1-log(x),x)-(x-1)/x) == 0
    assert simplify(diff(x**3-1-3*log(x),x) - 3*(x-1)*(x*x+x+1)/x) == 0
    k = log(x)-x/2
    yield "d08", [
        (peak(x-log(x)), 2*(x-log(x)).subs(x,peak(x-log(x)))),
        (log(1), E*(log(x)/x).subs(x,peak(log(x)/x))),
        (log(1), (1+log(x)).subs(x,1)),
        (1**3-1, limit((x**3-1)/log(x),x,1,dir="+")),
        (peak(k), k.subs(x, peak(k))-log(2)),
    ]
    e = exp(x)-2*x
    h = exp(x)-x-2
    assert solve(diff(h,x),x)==[0] and limit(h,x,-oo)==limit(h,x,oo)==oo
    yield "d09", [
        (slope((x+3)*exp(x),0), solve(diff((x+3)*exp(x),x),x)[0]),
        (2*exp(0), ((2-x)*exp(x)).subs(x,peak((2-x)*exp(x)))/E),
        (slope(e,0), e.subs(x,peak(e))+2*log(2)),
        (slope(x**2*exp(-x),1).as_numer_denom()[0], len(extrema(x*(2-x)))),
        (h.subs(x,0), 2*int(bool(h.subs(x,0)<0))),
    ]
    rect, fence = x*(14-x), x*(24-2*x)
    box, profit = x*x+4*x*32/x**2, (60-2*x)*x-8*x-20
    r = peak(x*x+2*x*(27/x**2))
    yield "d10", [
        (28//2, rect.subs(x,peak(rect))), (peak(fence),fence.subs(x,peak(fence))),
        (peak(box),32/peak(box)**2), (peak(profit),profit.subs(x,peak(profit))), (r**3,r),
    ]
    c = solve([a+b-1, slope(a*x+b-x*x,1)],[a,b])
    d = solve([a+b, slope(a*x*x+b-log(x),1)],[a,b])
    yield "d11", [
        (slope(2*x+b,0), limit(x*x+3,x,0)), (c[a], c[b]),
        (exp(0),slope(exp(3*x),0)), (min(solve(x*x-4,x)),len(extrema(x*x-4))), (d[a],d[a]*d[b]),
    ]
    y = (x*x+1)/(x-1)
    h = (x**3-8)/(x-2)
    yield "d12", [
        (2,slope((x*x-4)/(x-2),0)), (1,solve(diff(simplify((x**3-1)/(x-1)),x),x)[0]),
        (1,len(set(solve(diff(simplify((x**3-3*x+2)/(x-1)),x)-3,x))-{1})),
        (1,len(extrema(factor(diff(y,x)).as_numer_denom()[0]))),
        (limit(h,x,2),limit((h-12)/(x-2),x,2)),
    ]


def solid_checks():
    def v(*xyz):
        return Matrix(xyz)

    u, w = v(1,2,2),v(2,1,-1)
    yield "s01", [
        (2-4,v(2,-1,3).dot(v(1,4,-2))), (4-6,solve(v(1,a,-3).dot(v(4,2,2)),a)[0]),
        (3**2+4**2,R(3**2+4**2-5**2,2)),
        (3**2,(2*v(2,0,0)-v(R(1,2),sqrt(35)/2,0)).dot(v(2,0,0)+v(R(1,2),sqrt(35)/2,0))),
        (u.dot(w),solve(diff((w-a*u).dot(w-a*u),a),a)[0]),
    ]
    m = (v(2,-4,1)+v(6,2,5))/2
    p = (v(0,1,-1)+2*v(9,4,5))/3
    c = 3*v(2,0,1)-v(1,1,1)-v(-1,2,3)
    yield "s02", [(m[0],sum(m)),(R(2,3),p[2]),(c[0],c[0]*c[1]),(2,2*v(1,4,8).norm()/3),(R(3,4),R(3*8,4))]
    z = v(1+t,2*t,2*t)
    yield "s03", [
        (v(3,4).norm(),v(3,4,12).norm()), (13**2-3**2-4**2,prod(solve(v(3,4,t).dot(v(3,4,t))-169,t))),
        (v(0,1,4).dot(v(0,1,4)),solve(9+t*t-1-(4-t)**2,t)[0]),(-1,v(3,4,12).norm()),
        (z.dot(z).expand().coeff(t,2),z.dot(z).subs(t,solve(diff(z.dot(z),t),t)[0])),
    ]
    n = v(1,2,2)
    e = v(1,1,1)
    p = v(4,2,0)
    k = v(1,1,4)
    yield "s04", [
        (n.norm(),(n.dot(v(3,2,1))-3)/n.norm()), (e.dot(p),(p-e.dot(p)*e/e.dot(e))[0]),
        (30//2,(15-6)/v(2,-1,2).norm()), (v(2,2,1).norm(),sum(solve((t+6)**2-36,t))),
        ((n.dot(k)-2)/n.norm(),(k-2*(n.dot(k)-2)*n/n.dot(n))[2]),
    ]
    tx = solve(1+t+2*t+3*t-13,t)[0]
    eq = solve([a-2,a+4+3-b],[a,b])
    yield "s05", [
        (tx,3*tx), (n.dot(v(0,0,1)),solve(n.dot(v(2,a,1)),a)[0]), (eq[a],eq[b]),
        (solve(3-t,t)[0],(2+2*t).subs(t,solve(3-t,t)[0])),
        (-1,len(range(0,3+2+2))),
    ]
    vertices = [v(3,0,0),v(0,3,0),v(0,0,6)]
    A,B,C = vertices
    areas = [A.cross(B).norm()/2,B.cross(C).norm()/2,C.cross(A).norm()/2,(B-A).cross(C-A).norm()/2]
    assert sorted(areas) == [R(9,2),9,9,R(27,2)]
    yield "s06", [
        (6**2,6**2*5//3),(2*3//2,v(2,0,0).cross(v(0,3,0)).dot(v(0,0,7))/6),
        (5*4//2,R(3*30,10)),(R(1,2)**2,96*R(1,2)**2),
        (sum(areas),A.cross(B).dot(C)/(2*sum(areas))),
    ]
    d = v(3,4,12)
    u,w = v(2,1,2),v(1,-2,2)
    yield "s07", [
        (v(3,4).norm(), d[2]/d.norm()), (v(2,2).norm()**2, R(2,1)**2/v(2,2).norm()**2),
        (v(6,8).norm(), v(6,8).norm()*R(3,2)), (d.norm(),d[1]/d.norm()),(u.dot(w),u.dot(w)/u.norm()/w.norm()),
    ]
    u,w = v(1,2,2),v(2,-2,1)
    cosine = v(1,1,0).dot(v(1,0,1))/v(1,1,0).norm()/v(1,0,1).norm()
    yield "s08", [
        (v(3,4).norm(),3/v(3,4).norm()), (v(-3,4).norm(),-3/v(-3,4).norm()),
        (u.dot(w),180*acos(u.dot(w)/u.norm()/w.norm())/pi),
        (v(4,4).norm()**2,R(4,4)),(cosine,180*(pi-acos(cosine))/pi),
    ]
    yield "s09", [
        (sqrt(25-9),25-9), (R(12,2),sqrt(36+64)),(v(3,3,3).norm()**2,v(3,3,3).norm()**2/9),
        (4**2+6**2,14**2-4**2-6**2),(sqrt(25-9),(sqrt(25-9)-sqrt(25-16))*(sqrt(25-9)+sqrt(25-16))),
    ]
    import itertools
    hexagon = [v(*p) for p in itertools.product(range(3),repeat=3) if sum(p)==3 and len(set(p)&{0,2})==2]
    sides = [(p-q).norm() for p,q in itertools.combinations(hexagon,2) if (p-q).norm()==sqrt(2)]
    assert len(sides)==6
    yield "s10", [
        (v(3,3).norm()**2,v(3,3,0).cross(v(0,0,3)).norm()**2),
        (v(3,4).norm(),2*(v(3,4).norm()+6)), (v(-2,2,0).norm()**2,v(-2,2,0).cross(v(-2,0,2)).norm()**2/4),
        (R(2,3),45*R(2,3)**2), (len(hexagon),sum(sides)**2),
    ]
    p,q = v(1,2,2),v(2,-1,-2)
    n = v(1,0,1).cross(v(0,1,1))
    yield "s11", [
        (180*acos(0)/pi,v(0,5,0).norm()),(v(1,1,0).dot(v(-1,1,0)),180*acos(0)/pi),
        (p.dot(q),abs(p.dot(q))/p.norm()/q.norm()),(3*4//2,v(3,4,0).cross(v(3,0,0)).norm()/v(3,4).norm()),
        (n.dot(n),n.dot(v(0,0,6))**2/n.dot(n)),
    ]
    yield "s12", [
        (sqrt(169-25),25*sqrt(169-25)/3), (sqrt(36+64),6*sqrt(36+64)),
        (R(3,12),360*R(3,12)), (3,R(4**2*3,3**2*4)), (R(2,3)**3,R(3,2)**3-1),
    ]


def audit():
    from mathtutor.question_bank.highschool import PACK_SHA256
    rows = {k: v for k, v in questions().items() if v["source"] != "MathTutor-HighSchool-32.json"}
    verified = {}
    for key, pairs in [*derivative_checks(), *solid_checks()]:
        assert len(pairs) == 5
        for index, values in enumerate(pairs,1):
            q = rows[f"hs-{key}-{index}"]
            for field, value in zip(("checkpoint_answer", "reference_answer"), values, strict=True):
                assert isinstance(value,(int,Expr)) and not isinstance(value, float)
                assert simplify(R(q[field])-value)==0, (q["id"],field,value,q[field])
                assert grade(q[field],str(value))=="verified" and grade(q[field],str(value+1))=="refuted"
            verified[q["id"]] = {"revision":q["revision"], "checkpoint":str(values[0]), "answer":str(values[1])}
    assert len(verified)==120 and len(FAMILIES)==24
    assert set(verified)=={q["id"] for q in rows.values() if q["scope"]=="numeric"}
    normalize = lambda s: re.sub(r"\s+","",unicodedata.normalize("NFKC",s).replace("−","-"))
    assert len({normalize(q["text"]) for q in rows.values()})==len(rows)
    points = Counter(rows[k]["point"] for k in verified)
    return {"counts": {"families":len(FAMILIES), "numeric":len(verified), "points":dict(points),
                      "difficulty":dict(Counter(str(rows[k]["difficulty"]) for k in verified)),
                      "references":len(rows)-len(verified), "unique_stems":len(rows)},
            "checks":verified,
            "pack_sha256":PACK_SHA256}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,help="Export the new candidate for separate review")
    args = parser.parse_args()
    report = audit()
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    elif report != json.loads(SNAPSHOT.read_text(encoding="utf-8")):
        raise SystemExit("Changed content or review evidence. Review the candidate before replacing the snapshot.")
    print(json.dumps(report["counts"],ensure_ascii=False))
