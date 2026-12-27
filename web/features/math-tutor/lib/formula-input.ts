export const formulaKeys = [
  { symbol: "( )", label: "括号", insert: "()" },
  { symbol: "a/b", label: "分数", insert: "/" },
  { symbol: "x²", label: "平方", insert: "^2" },
  { symbol: "≤", label: "小于等于", insert: "<=" },
  { symbol: "≥", label: "大于等于", insert: ">=" },
  { symbol: "√", label: "根式", insert: "√()" },
  { symbol: "xⁿ", label: "幂", insert: "^()" },
  { symbol: "f′", label: "导数", insert: "f′()" },
  { symbol: "ln", label: "自然对数", insert: "ln()" },
  { symbol: "→", label: "向量", insert: "\\vec{}" },
  { symbol: "⊥", label: "垂直", insert: "⊥" },
  { symbol: "∥", label: "平行", insert: "∥" },
  { symbol: "↵", label: "下一行", insert: "\n" },
] as const;

export function insertFormula(text: string, start: number, end: number, token: typeof formulaKeys[number]["insert"]) {
  const selection = text.slice(start, end);
  let replacement: string = token;
  let cursor = start + token.length;
  if (token === "^()") {
    replacement = selection ? "("+selection+")^()" : token;
    cursor = start + replacement.length - 1;
  } else if (token.endsWith("()") && token !== "()" || token.endsWith("{}")) {
    replacement = token.slice(0,-1) + selection + token.slice(-1);
    cursor = start + replacement.length - Number(!selection);
  } else if (token === "()") {
    replacement = "(" + selection + ")";
    cursor = start + (selection ? replacement.length : 1);
  } else if (selection && (token === "/" || token === "^2")) {
    replacement = "(" + selection + ")" + token;
    cursor = start + replacement.length;
  } else if ((token === "/" || token === "^2") && !/[\w)\]]\s*$/.test(text.slice(0, start))) {
    replacement = token === "/" ? "()/()" : "()^2";
    cursor = start + 1;
  }
  return { text: text.slice(0, start) + replacement + text.slice(end), cursor };
}

export function formulaRange(text:string, start:number, end:number) {
  for (const m of text.matchAll(/\$([^$\n]+)\$/g)) {
    const left = m.index!, right = left + m[0].length;
    if (start === end ? left < start && start < right : left <= start && end <= right) return {start:left, end:right, initial:m[1]};
  }
  return {start,end,initial:text.slice(start,end)};
}

export function rootChoices(text:string) {
  const m = /√([a-zA-Z0-9²³]+)([+-][a-zA-Z0-9²³]+)/.exec(text);
  if (!m) return null;
  return {start:m.index, end:m.index+m[0].length, choices:[`√(${m[1]})${m[2]}`,`√(${m[1]}${m[2]})`]};
}
