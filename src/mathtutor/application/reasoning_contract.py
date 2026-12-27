"""One question and one final option, shared by the product and the V4 benchmark."""
import re

from .choice_math import is_choice_request

FAST_TOKENS = 512
THINK_TOKENS = 2048
TEMP = 0.6
TOP_P = 0.95
TOP_K = 20
REQUEST = "请独立计算，用不超过 45 个汉字或一行算式说明关键步骤。最后单独一行写“答案：”和一个大写选项字母。不要复述题目。"
_ANSWER = re.compile(r"(?:答案\s*(?:是|为)?|answer(?:\s+is)?)\s*[：:]", re.I)


def prompt_for(text: str) -> str:
    if not is_choice_request(text):
        raise ValueError("Expected an explicit four-option question")
    question = text.rstrip().rsplit("\n", 1)[0].rstrip()
    return question + "\n" + REQUEST


def final_choice(value: str) -> str:
    """Only grade the final answer. Callers separate any reasoning channel first."""
    if not isinstance(value, str) or not value.strip() or re.search(r"</?think\b", value, re.I):
        return ""
    matches = list(_ANSWER.finditer(value))
    if len(matches) > 1:
        return ""
    end = value[matches[0].end():].strip() if matches else value.strip().splitlines()[-1]
    end = re.sub(r"\s+|\*|\$|\\[()]", "", end)
    end = re.sub(r"\\(?:boxed|text)\{([ABCD])\}", r"\1", end)
    match = re.fullmatch(r"(?:答案(?:是|为)?|Answeris)?([ABCD])[。.！!]?", end)
    return match[1] if match else ""
