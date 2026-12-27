"""New families and out-of-domain controls. No examination item text."""
from math import comb
from fractions import Fraction

import pytest

from mathtutor.application.constraint_layer import boundary_response, evaluate_constraints
from mathtutor.application.highschool import teach
from mathtutor.application.message_intent import classify_user_message, ConversationIntent
from mathtutor.application.school_exercises import exercise_prompt
from test_tutor_p0 import client_at, send, count


@pytest.mark.parametrize('curve,point,line', [
    (r'4\ln(x)-2', '(1,-2)', '4x-6'),
    (r'\frac{3x+2}{2x-1}', '(1,5)', '-7x+12'),
    ('x³-2x+1', '(2,5)', '10x-15'),
    ('(x+1)^2', '(-1,0)', '0'),
    ('1/x', '(-1,-1)', '−x-2'),
    ('x²', '(1/2,1/4)', 'x-1/4'),
])
def test_curve_family(curve,point,line):
    prompt = f'7. （6 分) 曲线 $y={curve}$ 在点 {point} 处的切线方程为'
    assert exercise_prompt(prompt) and not boundary_response(evaluate_constraints(prompt))
    assert '切线方程 y=' not in teach(prompt, '', 'hint')
    assert f'切线方程 y={line}。' in teach(prompt,'','solution')
    assert '精确数值核对' in teach(prompt, 'y='+line, 'check')
    assert '不一致' in teach(prompt,'y=99x', 'check')


def test_point_and_domain_are_not_inferred():
    assert '原分母' in teach('y=(x²-1)/(x+1) 在点(-1,-2)处的切线', '', 'solution')
    assert '纵坐标' in teach('函数y=x²在点(3,0)处的切线', '', 'solution')
    assert '定义域' in teach('函数y=ln x在点(0,0)处的切线', '', 'solution')
    assert '截距' in teach('函数y=x²在点(2,4)处的切线','y=4x+1','check')
    for q in ['曲线 y=x^99 在点 (1,1) 处的切线','曲线 y=x² 过点(2,0)的切线', '曲线 y=x²+ax 在点(0,0)处的切线']:
        assert teach(q,'','solution') is None


@pytest.mark.parametrize('size,good',[(2,28),(3,56),(4,12),(5,0),(8,0)])
def test_vertex_samples(size,good):
    question=f'从长方体的8个顶点中任取{size}个，求这些点共面的概率'
    assert classify_user_message(question).intent == ConversationIntent.MATH_PROBLEM
    result=teach(question, '', 'solution')
    assert f'化为 {Fraction(good,comb(8,size))}。' in result
    assert '化为' not in teach(question,'','hint')
    assert not teach(question+'，且至少有一个指定顶点', '', 'solution')


@pytest.mark.parametrize('msg', ['1. 记得打扫房间','今天去哪里玩','2. 我的任务是写报告','如何配置模型？','我想了解概率的历史'])
def test_normal_chat_stays_chat(msg):
    assert not exercise_prompt(msg)
    assert classify_user_message(msg).intent == ConversationIntent.GENERAL_CHAT


def test_unclosed_equation_cannot_be_repaired_by_number():
    assert boundary_response(evaluate_constraints('1. 已知函数 f(x)=(x+1，求导数'))


def test_ws_revision_and_mode_do_not_award_mastery(tmp_path):
    question = r'3. (6 分）函数 $y=\frac{x+1}{x-1}$ 在点 $(2,3)$ 处的切线方程为'
    db=tmp_path/'worksheet.db'
    def read(ws, command, key, data=None):
        frames=send(ws, command, key, data or {})
        return next(f for f in frames if f['event_type']=='assistant_complete')
    with client_at(db) as c, c.websocket_connect('/api/v2/math-tutor/ws') as ws:
        original=read(ws,'send_message','start',dict(text=question))
        assert original['problem_context']['display_text']==question
        assert '商法则' in read(ws,'request_hint','hint')['payload']['final_text']
    with client_at(db) as c, c.websocket_connect('/api/v2/math-tutor/ws') as ws:
        full=read(ws,'request_solution','solve')
        assert 'y=-2x+7' in full['payload']['final_text']
        assert full['problem_context']['solution_seen']
        assert not count(db,'attempt_assessments') and not count(db,'learning_events')


@pytest.mark.parametrize("suffix,expected", [
    ("给出完整解答", True), ("请直接解答。", True), ("只给提示，别直接解答", False),
    ("只给提示，给出完整解答", False), ("老师写了“给出完整解答”", False),
    ("不要给出完整解答", False), ("可以解释直接解答的意思吗", False),
])
def test_disclosure_requires_a_current_imperative(suffix, expected):
    from mathtutor.application.teaching_intent import explicit_solution_request
    assert explicit_solution_request("求切线方程，" + suffix) is expected


def test_direct_solution_without_button(tmp_path):
    text = "曲线 y=x² 在点 (1,1) 处的切线方程，给出完整解答"
    with client_at(tmp_path / 'direct.db') as c, c.websocket_connect('/api/v2/math-tutor/ws') as ws:
        frames = send(ws, "send_message", "direct-tangent", {"text": text})
        end = next(f for f in frames if f["event_type"] == "assistant_complete")
        assert "y=2x-1" in end["payload"]["final_text"]
        assert end["problem_context"]["solution_seen"]
