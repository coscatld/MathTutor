'use client';

import { useState } from 'react';
import { ArrowRight, RotateCcw } from 'lucide-react';
import { checkPractice, practiceExamples } from '@/lib/practice';
import type { Locale } from '@/lib/site';

export function StepExample({ locale }: { locale: Locale }) {
  const zh = locale === 'zh';
  const [value, setValue] = useState('10');
  const [checked, setChecked] = useState(true);
  const result = checkPractice('2x=' + value, practiceExamples[0])[0]?.status;
  const ok = result === 'equivalent';
  const feedback = {
    equivalent: zh ? '这一步成立。两边再除以 2，就得到 x = 2。' : 'This step works. Divide both sides by 2 to get x = 2.',
    changed: zh ? '这一步改变了方程的解。试试两边同时减去 3。' : 'The solution changed here. Try subtracting 3 from both sides.',
    unreadable: zh ? '请填入等号右边的数或一次式。' : 'Enter a number or a linear expression on the right.',
    solved: zh ? '请保留左边的 2x。' : 'Keep 2x on the left.',
  };
  return <form className="step-sheet" onSubmit={event => { event.preventDefault(); setChecked(true); }}>
    <div className="step-top">
      <span>{zh ? '订正练习' : 'Correct a step'}</span>
      <button type="button" aria-label={zh ? '重置例题' : 'Reset example'}
        onClick={() => { setValue('10'); setChecked(true); }}><RotateCcw size={17}/></button>
    </div>
    <div className="step-math">
      <p>2<i>x</i> + 3 = 7</p>
      <label>2<i>x</i> = <input aria-label={zh ? '等号右边的式子' : 'Right-hand expression'}
        value={value} autoComplete="off" spellCheck={false} maxLength={40} aria-describedby="step-feedback"
        aria-invalid={checked ? !ok : undefined} onChange={e => { setValue(e.target.value); setChecked(false); }}/></label>
      <p><i>x</i> = 2</p>
    </div>
    <div id="step-feedback" role="status" data-valid={checked && ok}>
      {checked ? feedback[result ?? 'unreadable'] : zh ? '改好后，再检查一次。' : 'Check your revised step.'}
    </div>
    <button className="launch-button" disabled={!value.trim()} type="submit">
      {zh ? '核验这一步' : 'Check step'} <ArrowRight size={16} />
    </button>
  </form>;
}
