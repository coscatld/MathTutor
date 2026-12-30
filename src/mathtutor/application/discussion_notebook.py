"""Durable original question and discussion notes, never assessment evidence."""
from __future__ import annotations
import re

SCHEMA = "mt-discussion-v1"
FOLLOWUP = re.compile(r"^(?:为什么|为啥|怎么|我(?:还是|又|真)?(?:看不懂|没看懂|不懂|不会|觉得|认为)|看不懂|还是|这(?:一步|个|是|题)|那|刚才|然后|所以|能不能|不用|继续|换(?:个|一种)说法)")


def starts_new_question(text: str) -> bool:
    """A student's short formula is usually a step, not a replacement task."""
    text = text.strip()
    if text.startswith(("检查我的步骤", "核对我的步骤")):
        return False
    if re.match(r"^(?:换题[：:]?|新题[：:]?|下一题[：:]?|讨论|已知|若)", text) or school_task(text):
        return True
    if FOLLOWUP.match(text):
        return False
    if (re.search(r"为什么|为何|看不懂|不明白|怎么想到|怎么算", text)
            and not re.match(r"^(?:换题|新题|下一题|已知|若)", text)):
        return False
    return bool(re.match(r"^(?:换题[：:]?|新题[：:]?|下一题[：:]?|已知|若|求|计算|化简|证明|解(?:方程|不等式)|函数|数列|(?:solve|calculate|differentiate|find)\b)", text, re.I)
                or re.search(r"_{3,}|（\s*）|\(\s*\)", text))


def public_discussion(context):
    if not context or context.get("schema_version") != SCHEMA:
        return None
    return {"problem_id": context["problem_id"], "display_text": context["display_text"],
            "skill_ids": [], "lifecycle": "discussion", "graphable": False,
            "help_mode": context.get("help_mode", "explore"),
            "solution_seen": bool(context.get("solution_seen")),
            "diagnostic_probe": context.get("diagnostic_probe", ""),
            "current_subgoal": {"id": "discussion-focus", "prompt_target": context.get("student_focus", ""), "status": "discussion"}}


async def record_solution(teaching, owner_id, cycle_id, problem_id, turn_id):
    """Record a published answer once, on the original discussion only."""
    context = await teaching.load(owner_id, cycle_id)
    if not public_discussion(context) or context["problem_id"] != problem_id or context.get("solution_seen"):
        return
    context.update(solution_seen=True, solution_turn_id=turn_id)
    context.pop("diagnostic_probe", None)
    await teaching.save(owner_id, cycle_id, context)


def model_context(context):
    if not public_discussion(context):
        return None
    result = {"original_question": context["display_text"], "student_focus": context.get("student_focus", ""),
            "recent_explanations": context.get("discussed", []), "assessment_status": "not_machine_verified"}
    if context.get("capability_boundary"):
        result["capability_boundary"] = context["capability_boundary"]
    if context.get("math_receipt"):
        result["math_receipt"] = context["math_receipt"]
    return result


def new_notebook(problem: str, *, images=(), constraint=None, receipt=None) -> dict:
    from uuid import uuid4

    result = {"schema_version": SCHEMA, "problem_id": f"discussion-{uuid4()}",
              "display_text": problem or "图片中的数学题（原图已保存在本会话）",
              "original_image_ids": [image["id"] for image in images or ()],
              "skill_ids": [], "lifecycle": "discussion", "student_focus": "",
              "discussed": [], "assessments": [], "help_mode": "explore"}
    if constraint:
        # Historical name retained for old sessions. Describes tool scope only.
        result["capability_boundary"] = constraint.reason
    if receipt:
        result["math_receipt"] = receipt
    return result


def teaching_mode(text: str, *, follow_up=False) -> str:
    """The same disclosure rules apply on first contact, recovery and follow-ups."""
    from mathtutor.application.teaching_intent import current_request_text, negates_solution, rule_teaching_intent

    intent = rule_teaching_intent(text, context={}).intent
    if intent == "solution":
        return "solution"
    if intent in {"hint", "example"} or negates_solution(text):
        return "hint"
    request = current_request_text(text)
    if re.search(r"画图|作图|探索|图像|\b(?:draw|plot)\b", request, re.I):
        return "explore"
    if re.search(r"检查|核对|批改|作答|推导对|算得|答案是|所以|是否正确", request):
        return "check"
    return "check" if follow_up else "explore"


def school_task(text: str) -> bool:
    """A concrete geometric configuration may contain no arithmetic symbols."""
    from mathtutor.application.school_exercises import exercise_prompt
    if exercise_prompt(text):
        return True
    if not text.strip() or text.lstrip().startswith(">"):
        return False
    return bool(
        re.search(r"(?:如图|下图|图中).{0,24}(?:角|长|面积|体积|平行|垂直)", text)
        or re.search(r"(?:正方体|长方体|棱柱|棱锥|四面体|线面角|二面角|向量|空间几何|垂直于平面|异面直线|球面|球的?半径)", text)
        and re.search(r"[A-Z0-9]|已知|若|求|证明|计算|为什么|对吗|是否|所以|如何", text)
        or re.search(r"[fghFGH]\s*[（(]\s*x\s*[)）]\s*[=＝]|(?:ln|log)\s*\(?x", text)
        and re.search(r"讨论|求|导数|极[大值小]|最[大值小]|单调|函数|切线|零点|画|绘制", text)
    )


def probe_count(context: dict) -> int:
    """Include both counters from notebooks saved before the shared budget."""
    return context.get("probe_count", 0) + context.get("argument_round", 0)


def correction_probe(context: dict, text: str) -> str | None:
    """A reversible hypothesis for the current problem, never a grade."""
    problem = context["display_text"]
    prior = context.get("diagnostic_probe")
    if prior and re.search(r"跳过|停止|暂不|不做|我懂了|不变号|没有变号|需要变号|不一定|相交的两条|两条相交", text):
        context.pop("diagnostic_probe", None)
        if re.fullmatch(r"跳过[。！!]?", text.strip()):
            return "已跳过这次追问。可以继续写你的推导。"
        return None
    from mathtutor.learning.diagnostic_probes import MAX_DIAGNOSTIC_QUESTIONS
    if probe_count(context) >= MAX_DIAGNOSTIC_QUESTIONS:
        return None
    if re.search(r"导数|极值|驻点|[fgh]\(x\)", problem) and re.search(
        r"(?:导数(?:为|等于|是|=)零|导数(?:为|等于|是|=)0|驻点|[fgh][′'’]\([^)]*\)\s*=\s*0)"
        r".{0,16}(?:所以|一定|必[是然]|就是|即为).{0,10}极[大小值]", re.sub(r"\s", "", text)
    ) and not re.search(r"不一定|不是|未必|不能|并非|不必然", text):
        probe = "驻点两侧的导数是否变号？"
    elif re.search(r"平面|[棱锥柱]|正方体|长方体", problem) and re.search(
        r"(?:垂直于?一条|⊥[A-Z]{2}).{0,15}(?:所以|必然|一定|就).{0,8}(?:垂直于?|⊥)平面", text
    ) and not re.search(r"不一定|不是|未必|不能|并非|不必然", text):
        probe = "桌面上一条边垂直于相邻的边，它也垂直于桌面吗？再找一条与已知直线相交的面内直线试试。"
    elif prior and re.search(r"不懂|不会|不明白|再提示", text):
        probe = ("试试比较函数 x² 和 x³ 在原点左右的导数符号。" if "驻点" in prior
                 else "在纸面上画两条互相垂直的直线，看看能否由此推出其中一条垂直于纸面。")
    else:
        return None
    context["diagnostic_probe"] = probe
    context["probe_count"] = context.get("probe_count", 0) + 1
    return probe


def safe_hint(text: str) -> str:
    """Withhold explicit final answers in model hint mode, including previews."""
    first_step = "先列出已知条件和待求量，写出连接它们的第一步关系。"
    if re.search(r"(?:最终|正确)?答案(?:是|为|[:：])|最终结果(?:是|为|[:：])|故答案|完整解(?:答|法)[:：]|"
                 r"\b(?:final\s+answer|answer\s+is|solution\s+is)\b", text, re.I):
        return first_step
    # A suggested calculation is not evidence the student performed it.
    # Keep the preceding hint, without attributing more work to the student.
    attribution = re.search(
        r"(?:^|(?<=[。！？\n]))\s*你(?:已经|已)(?:正确地?)?"
        r"(?:求出|求导|计算出|算出|得到|解出|完成|写出|证明|找到|找出|列出|推导出)", text
    )
    if attribution:
        preceding = text[:attribution.start()].strip()
        if not preceding and re.search(r"求导|导数|临界点|驻点", text):
            return "请先写出导数和求驻点的方程，我们逐步核对。"
        return preceding or first_step
    return text


def offline_step(problem: str, mode: str) -> str | None:
    """An honest local starting point when no complete derivation is available."""
    if mode == "check":
        return "这一步暂时无法核验。请把要检查的等式和它所依据的条件分行写出；本次不计分。"
    if re.search(r"导数|极值|最[大小]值|单调|驻点|求导", problem):
        step = "先确定定义域，列出导数为零或不存在的点。在这些点两侧分别判断导数的符号，并单独检查区间端点。"
    elif re.search(r"垂直|投影|二面角|平面|棱柱|棱锥|正方体|长方体", problem):
        step = "先在图上标出已知的垂直和平行关系，再选取坐标轴，写出有关直线的方向向量或平面的法向量。"
    elif re.search(r"球的?半径|球面", problem):
        step = "先把球的半径记作 r。球面面积与半径的平方成正比，球的体积与半径的立方成正比。"
    elif re.search(r"积分|∫|\\int", problem):
        step = "先找被积函数中的复合结构，考察能否换元；得到原函数后还要反向求导检验。"
    elif re.search(r"参数|[a-z]x", problem):
        step = "先检查最高次项系数能否为零，分开讨论方程降次和不降次时的解。"
    elif re.search(r"sin|cos|tan", problem):
        step = "先在一个周期内找出满足条件的角，再按周期平移，并用原题的区间筛选。"
    elif re.search(r"函数|零点|定义域", problem):
        step = "先写出函数的定义域，再将零点条件转成函数图像与横轴的交点问题。"
    elif re.search(r"[=＝]", problem):
        step = "先列出原题对未知数的限制。做等价变形后，把候选解代回原式并逐项检查条件。"
    else:
        return None
    return step + (" 这道题的后续推导尚无离线解答，可配置模型继续。" if mode == "solution" else "")


def retain_checks(context: dict, checked, mode: str, turn_id: str, request: str) -> None:
    """Record scoped checks for audit only. No claim is fed back as an axiom."""
    from mathtutor.domain.hashing import content_hash

    context["checks"] = [*context.get("checks", []), {
        "turn_id": turn_id, "mode": mode,
        "problem_revision": content_hash({"problem": context["display_text"],
                                          "images": context.get("original_image_ids", [])}),
        "condition_revision": content_hash({"request": request}),
        "claims": checked.claims, "skipped": checked.skipped, "counts": checked.counts(),
    }][-6:]


def line_explanation(view: dict, request: str) -> str | None:
    """Explain the verified state of one selected line without computing ahead."""
    match = re.fullmatch(r"第\s*(\d{1,4})\s*行\s*「(.*?)」\s*为什么[？?]?", request.strip())
    if not match:
        return None
    number = int(match[1])
    row = next((row for row in view.get("lines", ()) if row["line"] == number), None)
    lines = view.get("text", "").splitlines()
    if not row or not 1 <= number <= len(lines) or lines[number-1].strip() != match[2].strip():
        return "这一行与上次提交的版本不一致。请先提交修改后的步骤，我再按新版本解释。"
    previous = f"第 {row['previous_line']} 行" if row["previous_line"] else "原题"
    if row["status"] == "verified_final":
        return f"第 {number} 行的答案单独代回原题成立。这只能说明结果满足原题，不能证明前面的每一步等价。"
    if row["status"] == "verified":
        return f"第 {number} 行通过了对照核验。比较它和{previous}，看看两边同时做了什么运算，是否保留了原有的解。"
    if row["status"] == "refuted":
        return f"第 {number} 行与{previous}的解集不同。试着把移项还原成等式或不等式两边同时进行的运算，检查符号。"
    return f"第 {number} 行{row['hint']}。先把要检查的这一步写成完整的数学关系。"



def initial_exercise_request(text: str, command: str) -> str | None:
    """Strip only a standalone teaching request, never a mathematical clause."""
    from mathtutor.application.constraint_layer import ConstraintStatus, evaluate_constraints

    if command not in {"request_hint", "request_solution"}:
        return None
    pieces = re.split(r"[,，。；;：:\n]", text.strip().rstrip("。.!！"), maxsplit=1)
    if len(pieces) != 2:
        return None
    marker = re.compile(r"(?:请|直接|只|先|我想|给我|提供|给出|要|看|一个|一点|完整|详细|的|一下)*"
                        r"(?:答案|解答|解析|解法|提示|提示一下)")
    for instruction, expression in (pieces, pieces[::-1]):
        if marker.fullmatch(instruction.strip()) and evaluate_constraints(expression).status in {
            ConstraintStatus.PASS, ConstraintStatus.REPAIRED
        }:
            return expression.strip()
    return None
