// An OCR retry only replaces a highlighted passage. A collapsed caret means
// a fresh transcription of the entire draft. Confidence refers to the crop.
export function applyTranscription(draft:string, start:number, end:number, lines:{text:string;confidence:number|null}[]) {
  const partial = start >= 0 && start < end && end <= draft.length;
  const prefix = partial ? draft.slice(0,start) : "";
  const suffix = partial ? draft.slice(end) : "";
  const offset = prefix.split("\n").length;
  return {
    text:prefix + lines.map(line=>line.text).join("\n") + suffix,
    uncertain:lines.flatMap((line,i)=>line.confidence == null || line.confidence < .9 ? [offset+i] : []),
  };
}
