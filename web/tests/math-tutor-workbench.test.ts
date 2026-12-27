import assert from "node:assert/strict";
import test from "node:test";
import {formulaRange, insertFormula, rootChoices} from "../features/math-tutor/lib/formula-input";
import {projectProblemContext} from "../features/math-tutor/lib/teaching-contract";

test("mixed text retains Chinese and coordinates outside one edited field",()=>{
  assert.deepEqual(formulaRange("给$x^2$和$y$求导",4,4),{start:1,end:6,initial:"x^2"});
  assert.equal(insertFormula("求x+1的值",1,4,"√()").text,"求√(x+1)的值");
  assert.equal(insertFormula("取AB",1,3,"\\vec{}").text,"取\\vec{AB}");
  assert.deepEqual(rootChoices("求√x+1的值")?.choices,["√(x)+1","√(x+1)"]);
});

test("restart projection whitelists line status without hidden evidence",()=>{
  const raw={problem_id:"p",help_mode:"hint",solution_seen:false,working_feedback:{
    text:"2x=10\n\nx=2",revision:4,answer:"secret",
    lines:[{line:1,status:"refuted",verified_claims:["secret"]},{line:3,previous_line:1,status:"verified_final"},{line:7,status:"unknown"}]
  }};
  const result=projectProblemContext(raw);
  assert.equal(result?.help_mode,"hint");
  assert.deepEqual(result?.working_feedback?.lines.map(l=>[l.line,l.status]),[[1,"refuted"],[3,"verified_final"]]);
  assert.doesNotMatch(JSON.stringify(result),/secret|verified_claims/);
});

test("a caret next to a field inserts rather than replaces it",()=>{
  assert.deepEqual(formulaRange("$x$",3,3),{start:3,end:3,initial:""});
  assert.deepEqual(formulaRange("$x$",0,0),{start:0,end:0,initial:""});
  assert.deepEqual(formulaRange("$x$",1,1),{start:0,end:3,initial:"x"});
});

import {applyTranscription} from "../features/math-tutor/lib/transcription";

test("local OCR retry preserves reviewed text and offsets the uncertain line numbers",()=>{
  const rows = [{text:"A₁",confidence:.95},{text:"B",confidence:null}];
  assert.deepEqual(applyTranscription("已知\n错点，证明",3,5,rows),{text:"已知\nA₁\nB，证明",uncertain:[3]});
  assert.deepEqual(applyTranscription("旧稿",2,2,rows),{text:"A₁\nB",uncertain:[2]});
});
