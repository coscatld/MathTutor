"""Metamorphic tests for the school tools, independent of the lesson UI."""
from itertools import product
from math import isclose
import pytest

from mathtutor.application.highschool import teach
from mathtutor.application.solid_math import Plane, dihedral, dot, length, line_angle, sub, tetra_volume
from mathtutor.infrastructure import local_ocr
from test_tutor_p0 import client_at


@pytest.mark.parametrize("u,v,h,expected", [(2,2,3,"√17"),(3,4,12,"13"),(6,8,24,"26")])
def test_box_projection_changes_with_dimensions(u, v, h, expected):
    q = f"长方体 ABCD-A1B1C1D1 中，AB={u}，AD={v}，AA1={h}，求直线 AC1 与平面 ABCD 所成角。"
    answer = teach(q, "", "solution")
    assert f"AC₁={expected}" in answer and "向量法" in answer
    hint = teach(q, "", "hint")
    assert "投影" in hint and "sin" not in hint and "AC₁=" not in hint


@pytest.mark.parametrize("offset,k", [((0,0,0),1), ((100,-2,7),4), ((1,-5,3),.15)])
def test_projection_section_volume_and_oriented_angles(offset, k):
    def p(x,y,z):
        return offset[0]-k*z, offset[1]+k*y, offset[2]+k*x
    a,b,c,d=p(0,0,0),p(1,0,0),p(0,1,0),p(0,0,1)
    base=Plane.through(a,b,c)
    assert base.line(a,b)==("contained",0)
    assert base.line(d,p(1,0,1))==("parallel",0)
    assert base.line(d,a)==pytest.approx(("intersects",90))
    assert base.project(p(1,0,3))==pytest.approx(b)
    assert isclose(tetra_volume(a,b,c,d), k**3/6)
    assert isclose(dihedral(a,b,c,p(0,-1,1)),135)
    assert isclose(line_angle(sub(b,a),sub(c,d)),90)
    pts=[p(*t) for t in product([0,1], repeat=3)]
    edges=[(i,j) for i in pts for j in pts if i<j and isclose(length(sub(i,j)),k)]
    plane=Plane.through(p(1,.5,0),p(0,1,.5),p(.5,0,1))
    cut=plane.section(edges)
    assert len(cut)==6
    assert all(isclose(length(sub(q,cut[i-1])),k/2**.5) for i,q in enumerate(cut))
    assert all(abs(dot(sub(q,plane.origin),plane.normal))<1e-8 for q in cut)
    with pytest.raises(ValueError):
        Plane.through(a,b,p(2,0,0))


def test_parameter_and_logarithm_domains():
    for coefficient,root in [(3,"√a"),(6,"√(2a)"), (5,"√(5a/3)")]:
        p = f"讨论 f(x)=x³−{coefficient}ax 的极值点个数，a 是实数"
        result = teach(p,"","solution")
        assert "a=0" in result and f"−{root} 为极大值点" in result
        assert "驻点" in teach(p,"a=0 时 f′(0)=0，所以 0 是极值点","check")
        assert root not in teach(p,"","hint")
    assert "1/e" in teach(r"求 $\frac{\ln x}{x}$ 在 [1,e²] 上的最大值", "", "solution")
    assert "定义域" in teach("求 ln(x)/x 在 [-2,-1] 上的最大值", "", "solution")
    assert not teach("求 f(x)=x³−3ax² 的极值", "", "solution")
    assert not teach("求 f(x)=x³−3ax 在 [1,3] 的最大值", "", "solution")


def test_transient_ocr_failure_is_not_a_guess(tmp_path, monkeypatch):
    def unavailable():
        raise RuntimeError("本机识别不可用")
    monkeypatch.setattr(local_ocr,"_engine", unavailable)
    with client_at(tmp_path/"transcription.db") as client:
        path="/api/v2/math-tutor/image-transcription"
        bad=client.post(path, files={"file": ("s.png", b"not an image", "image/png")})
        assert bad.status_code==400
        import struct
        header = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
        for side in (9000, 4500):
            invalid = header + struct.pack(">II", side, side) + bytes(9)
            assert client.post(path, files={"file": ("s.png", invalid, "image/png")}).status_code == 400
        normal = header + struct.pack(">II", 1, 1) + bytes(9)
        missing=client.post(path, files={"file": ("s.png", normal, "image/png")})
        assert missing.status_code==503 and "lines" not in missing.json()


def test_metric_compatibility_does_not_hide_invalid_outputs():
    from benchmarks.highschool.public import step_scores, evaluate
    stats = step_scores([(0,""),(2,"step 2"),(1,"2"),(0,"0")])
    assert stats["f1_micro"] == .75
    assert stats["f1_macro"] == pytest.approx((1+2/3)/3)
    assert stats["unparsable"] == 2 and stats["first_error"] == [0,2]
    with pytest.raises(ValueError):
        evaluate("steps",[{"group":"A","split":"test"},{"group":"A","split":"dev"}],{})


@pytest.mark.parametrize("interval,peak,trough", [
    ("[1,2]", "f(2)=ln(2)/2", "x=1"),
    ("[2,4]", "f(e)=1/e", "x=2、4"),
    ("[2,5]", "f(e)=1/e", "x=5"),
    ("[4,9]", "f(4)=ln(4)/4", "x=9"),
])
def test_log_endpoints_not_just_global_extrema(interval,peak,trough):
    result=teach("求 (ln x)/x 在 "+interval+" 上的最大值和最小值", "", "solution")
    assert peak in result and trough in result


def test_non_unit_radical_and_contradictory_cube_dimensions():
    assert "1/(3√2)" in teach("长方体 AB=1，AD=4，AA1=1，求 AC1 与底面所成角。", "", "solution")
    assert "请确认" in teach("正方体 AB=2，AD=4，求 AC1 与底面所成角。", "", "solution")
    assert "必须为正" in teach("正方体棱长为0，求 AA1 与底面所成角。", "", "solution")
    assert "f(2)" in teach("求 (ln x)/x 在 [1,02] 上的最大值", "", "solution")
