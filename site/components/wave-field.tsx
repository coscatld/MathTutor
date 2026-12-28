'use client';

import { useEffect, useRef, useState } from 'react';
import { Pause, Play } from 'lucide-react';
import type { Locale } from '@/lib/site';

// Each section is a travelling sine wave. Superimpose a slower swell and
// small ripples at different angles, then project the field back to front.
function render(canvas: HTMLCanvasElement, k: number, t: number) {
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const w = canvas.clientWidth, h = canvas.clientHeight;
  const scale = Math.min(2, devicePixelRatio, 2300 / w);
  if (!w || !h) return;
  if (canvas.width !== Math.round(w * scale) || canvas.height !== Math.round(h * scale)) {
    canvas.width = Math.round(w * scale);
    canvas.height = Math.round(h * scale);
  }
  ctx.setTransform(scale, 0, 0, scale, 0, 0);
  ctx.clearRect(0, 0, w, h);
  const rows = w < 620 ? 124 : 178;
  const columns = Math.ceil(w / 4);
  const y = new Float32Array(columns + 1);
  let seed = 456;
  function random() {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  }

  for (let i = 0; i <= rows; i++) {
    const d = i / rows;
    const offset = 0.42 + 0.63 * d;
    const z = d * 9;
    const phase = z - 0.52 * t;
    const amplitude = 0.21 - 0.045 * d;
    const depth = 1 - d;
    const line = new Path2D();
    for (let j = 0; j <= columns; j++) {
      const x = (j / columns - .5) * (w < 620 ? 5 : 7.7);
      const swell = Math.sin(k * x + phase - 1.3);
      const crest = .46 * Math.sin(1.49 * x - 1.05 * z + .31 * t + .65);
      const ripple = .09 * Math.sin(3.1 * x + 2.1 * z + .27 * t)
        + .031 * Math.sin(7.2 * x - 3.8 * z + .68 * t);
      const height = offset - amplitude * (swell + crest + ripple);
      y[j] = h * height;
      line.lineTo(j * w / columns, y[j]);
    }

    // Fade the far folds into the horizon. The bright lines and point samples
    // follow the same coordinates as the water, even while the slider moves.
    const fill = ctx.createLinearGradient(0, h * (offset - .27), 0, h * (offset + .22));
    fill.addColorStop(0, `hsl(${192 + d * 16} 97% ${72 - d * 23}%)`);
    fill.addColorStop(.28, `hsl(${207 + d * 12} 95% ${62 - d * 24}%)`);
    fill.addColorStop(.66, `hsl(225 90% ${58 - d * 30}%)`);
    fill.addColorStop(1, `hsl(233 85% ${36 - d * 18}%)`);
    ctx.fillStyle = fill;
    const fold = new Path2D(line);
    fold.lineTo(w, h);
    fold.lineTo(0, h);
    fold.closePath();
    ctx.globalAlpha = .035 + d * .12;
    ctx.fill(fold);
    ctx.globalAlpha = .22 + .54 * depth;
    ctx.strokeStyle = i % 9 === 0 ? '#fff' : '#b8f8ff';
    ctx.lineWidth = i % 9 === 0 ? .95 : .48;
    ctx.stroke(line);
    ctx.fillStyle = '#fff';
    for (let n = 0; n < w / 9; n++) {
      const j = random() * columns;
      const index = Math.floor(j);
      const py = y[index] + (y[index + 1] - y[index]) * (j - index);
      const size = .45 + 1.7 * random() ** 6;
      const lift = random() ** 7 * 60 * depth;
      ctx.fillRect(j * w / columns, py - lift + 2 * Math.sin(phase + j), size, size);
    }
  }
  ctx.globalAlpha = 1;
}

export function WaveField({ locale }: { locale: Locale }) {
  const zh = locale === 'zh';
  const canvas = useRef<HTMLCanvasElement>(null);
  const time = useRef(0);
  const [k, setK] = useState(1.2);
  const [playing, play] = useState(false);

  useEffect(() => {
    const media = matchMedia('(prefers-reduced-motion: reduce)');
    const update = () => play(!media.matches);
    update();
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, []);

  useEffect(() => {
    const el = canvas.current!;
    let frame = 0, previous = 0, visible = false;
    function animate(now: number) {
      if (!previous || now - previous > 1000 / 30 - 1) {
        if (previous) time.current += Math.min(now - previous, 100) / 1000;
        previous = now;
        render(el, k, time.current);
      }
      frame = requestAnimationFrame(animate);
    }
    function sync() {
      cancelAnimationFrame(frame);
      previous = 0;
      if (!visible || document.hidden) return;
      if (playing) frame = requestAnimationFrame(animate);
      else render(el, k, time.current);
    }
    const intersection = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      sync();
    });
    const size = new ResizeObserver(sync);
    intersection.observe(el);
    size.observe(el);
    document.addEventListener('visibilitychange', sync);
    return () => {
      intersection.disconnect();
      size.disconnect();
      cancelAnimationFrame(frame);
      document.removeEventListener('visibilitychange', sync);
    };
  }, [playing, k]);

  const label = playing ? (zh ? '暂停波形' : 'Pause waves') : (zh ? '播放波形' : 'Play waves');
  return <>
    <canvas className="wave-canvas" ref={canvas} aria-hidden="true" />
    <div className="wave-controls">
      <label>
        <span className="wave-name">{zh ? '正弦波叠加' : 'Sine waves'}</span>
        <span className="sr-only">{zh ? '主波波数' : 'Primary wavenumber'}</span>
        <span className="wave-value">k = {k.toFixed(1)}</span>
        <input type="range" min=".5" max="3" step=".1" value={k}
          onChange={event => setK(event.target.valueAsNumber)} />
      </label>
      <button type="button" aria-label={label} title={label} onClick={() => play(!playing)}>
        {playing ? <Pause size={16} fill="currentColor" /> : <Play size={16} fill="currentColor" />}
      </button>
    </div>
  </>;
}
