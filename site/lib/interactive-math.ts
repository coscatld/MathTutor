// The browser lab has two bounded examples. Neither reads or sends learner records.
export function cubic(a: number) {
  const root = Math.sqrt(Math.max(a, 0));
  const stationary = a > 0 ? [-root, root] : a === 0 ? [0] : [];
  return {
    value: (x: number) => x ** 3 - 3 * a * x,
    slope: (x: number) => 3 * (x * x - a),
    stationary,
    signs: a > 0 ? ['+', '−', '+'] : a === 0 ? ['+', '+'] : ['+'],
  };
}

export function diagonal(h: number) {
  const square = 8 + h * h;
  const length = Math.sqrt(square);
  let factor = Math.floor(length);
  while (factor > 1 && square % (factor * factor)) factor--;
  const remainder = square / (factor * factor);
  function radical(n: number) {
    if (remainder === 1) return String(n);
    return (n === 1 ? '' : n) + '√' + remainder;
  }
  let divisor = Math.min(h, factor);
  while (divisor > 1 && (h % divisor || factor % divisor)) divisor--;
  const bottom = radical(factor / divisor);
  const ratio = (h / divisor) + '/' + (factor > divisor && remainder !== 1 ? '(' + bottom + ')' : bottom);
  return {
    length, sine: h / length, angle: Math.atan2(h, Math.sqrt(8)) * 180 / Math.PI,
    exactLength: radical(factor), ratio,
  };
}

// Orthographic view of a 2 × 2 × h box. Rotate the camera, never the measurements.
export function boxView(h: number, degrees: number) {
  const radians = degrees * Math.PI / 180;
  const elevation = 0.43;
  const scale = Math.min(103, 326 / (Math.SQRT2 * 2 * Math.sin(elevation) + h * Math.cos(elevation)));
  return Array.from({ length: 8 }, (_, i) => {
    const x = [1, 2].includes(i % 4) ? 1 : -1;
    const y = i % 4 < 2 ? -1 : 1;
    const z = (i < 4 ? -h : h) / 2;
    const u = x * Math.cos(radians) + y * Math.sin(radians);
    const v = y * Math.cos(radians) - x * Math.sin(radians);
    return {
      x: 270 + scale * u,
      y: 205 - scale * (z * Math.cos(elevation) + v * Math.sin(elevation)),
      depth: z * Math.sin(elevation) - v * Math.cos(elevation),
    };
  });
}
