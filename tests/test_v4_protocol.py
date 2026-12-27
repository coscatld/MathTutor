"""Smoke checks that need no model, API keys, or private benchmark directory."""
from collections import Counter
import json

import pytest

from benchmarks.v4.data import PLAN, blinded
from benchmarks.v4.evidence import check_routes
from benchmarks.v4.run import jobs, validate_wave, verify_inputs
from benchmarks.v4.runtime import choose, extract
from mathtutor.application.reasoning_contract import REQUEST, final_choice, prompt_for


def test_prompt_is_blind_and_request_scope_stays_explicit():
    row = dict(id="q", question="计算 22+22。", choices=["40","42","44","46"])
    safe = blinded(row)
    assert set(safe) == {"id", "text"}
    assert safe == blinded(dict(row, family="never", difficulty=2, answer="C"))
    assert prompt_for(safe["text"]) == "计算 22+22。\nA. 40\nB. 42\nC. 44\nD. 46\n" + REQUEST
    with pytest.raises(ValueError):
        prompt_for("请给我一点提示")


@pytest.mark.parametrize(("text","mode","cap","choice"), [
    ("答案：A",False,False,"A"), ("答案：A",True,False,""),
    ("答案：A</think>最终结果。答案：B",True,False,"B"),
    ("<think>答案：A</think>\n答案：C",True,False,"C"),
    ("未完成</think>\nD",True,True,""),
    ("</think>A</think>B",True,False,""),
    ("B和C",False,False,""), ("答案：A，答案：D",False,False,""),
    ("<think>\nB",False,False,""), ("\n",False,False,""),
])
def test_grade_only_the_final_channel(text,mode,cap,choice):
    assert extract(text,mode,cap) == choice
    assert not final_choice("<think>答案：B</think>")


def test_design_rotates_system_order_and_measures_every_trial_once():
    plan = json.loads(PLAN.read_text(encoding="utf8"))
    for split,n in [("dev",3456),("test",1152)]:
        schedule = list(jobs(split, n, plan))
        assert len(set((b,arm) for b,arm,_,_ in schedule)) == len(schedule)
        counts = Counter((index,arm) for _,arm,part,_ in schedule
                         for index in range(part.start,part.stop))
        arms = plan[split]["arms"]
        assert counts == Counter((k,a) for k in range(n) for a in arms)
        assert len(set(Counter(job[1] for job in schedule[::len(arms)]).values())) == 1
        tasks = [{"id":str(i),"text":"task"} for i in range(n)]
        verify_inputs(split,tasks,plan)
        tasks[-1]["answer"] = "B"
        with pytest.raises(ValueError):
            verify_inputs(split,tasks,plan)


def test_no_hidden_tool_calls_or_output_imputation():
    row = dict(id="q", question="计算样例", choices=["1","2","3","4"])
    text = blinded(row)["text"]
    for arm in ("think", "fast"):
        assert choose(text,arm,None)==(arm,"")
    with pytest.raises(ValueError):
        choose(text,"adaptive",None)
    full = dict(id="q",arm="adaptive",mode="tool",input_tokens=0,output_tokens=0,capped=False,
                prediction="C",batch_ms=40.0,latency_ms=0.1)
    validate_wave([full], [row], "adaptive")
    for change in (dict(output_tokens=1),dict(capped=True),dict(latency_ms=50),dict(prediction="A/B")):
        with pytest.raises(ValueError):
            validate_wave([dict(full,**change)],[row],"adaptive")
    with pytest.raises(ValueError):
        validate_wave([full], [row], "fast")
    with pytest.raises(ValueError):
        check_routes([dict(full,group="other",domain="algebra")],
                     [dict(row,family="expected",domain="algebra")],None)
