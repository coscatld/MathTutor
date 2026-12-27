"""Independent algebraic controls, with the erroneous line varied systematically."""
import json
from benchmarks.v3.freeze import ROOT, dump, rank
from benchmarks.highschool.compare import digest


def pairs():
    for i in range(30):
        a, b, c = i+3, i+5, i+7
        x = i-14
        stmt = f"解方程 {a}x+{b}={a*x+b}"
        yield stmt, [f"{a}x={a*x}", f"x={x}"], [f"{a}x={a*x+1}", f"x={x+1}"]
        stmt = f"求 f(x)={a}x^3+{b}x^2+{c} 的导数"
        yield (stmt, [f"f'(x)=3*{a}x^2+2*{b}x", f"f'(x)={3*a}x^2+{2*b}x"],
               [f"f'(x)=3*{a}x^2+{b}x", f"f'(x)={3*a}x^2+{2*b}x+{c}"])
        stmt = f"展开 (x+{b})^2"
        yield (stmt, [f"=x^2+2*{b}x+{b}^2", f"=x^2+{2*b}x+{b*b}"],
               [f"=x^2+{b}x+{b}^2", f"=x^2+{2*b}x-{b*b}"])


def controls():
    result, keys = [], {}
    for i, (stem, good, bad) in enumerate(pairs()):
        index = i % 2
        for label in [index+1, 0]:
            lines = good.copy()
            if label:
                lines[index:] = bad[index:]
            text = stem+"\n"+"\n".join(f"第{k}步：{t}" for k,t in enumerate(lines, 1))
            text += "\n请只返回首个错误步骤编号，全部正确返回0"
            key = digest(text)[:20]
            result.append(dict(id=key, task="steps", group=digest(stem), text=text))
            keys[key] = str(label)
    return sorted(result, key=lambda x: rank(x["id"])), keys


if __name__ == "__main__":
    rows, keys = controls()
    dump("controls.json", rows)
    dump("controls.keys", keys)
    dump("steps.json", [t for t in json.loads((ROOT/"external.json").read_text(encoding="utf8")) if t["task"]=="steps"])
