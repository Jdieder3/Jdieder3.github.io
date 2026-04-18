// Minimal dependency-free SVG chart utilities used by both index & cluster pages.

export function sparkline(values, { width = 160, height = 28, stroke = "var(--accent-2)" } = {}) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "chart");
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("preserveAspectRatio", "none");

  if (!values || values.length < 2) {
    const text = document.createElementNS("http://www.w3.org/2000/svg", "text");
    text.setAttribute("x", 0);
    text.setAttribute("y", height / 2 + 3);
    text.textContent = "— building history —";
    svg.appendChild(text);
    return svg;
  }

  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  const stepX = width / (values.length - 1);

  const points = values.map((v, i) => {
    const x = i * stepX;
    const y = height - ((v - min) / range) * height;
    return [x, y];
  });

  const d = points.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const area = `${d} L${width},${height} L0,${height} Z`;

  const areaPath = document.createElementNS("http://www.w3.org/2000/svg", "path");
  areaPath.setAttribute("class", "area");
  areaPath.setAttribute("d", area);
  svg.appendChild(areaPath);

  const linePath = document.createElementNS("http://www.w3.org/2000/svg", "path");
  linePath.setAttribute("class", "line");
  linePath.setAttribute("stroke", stroke);
  linePath.setAttribute("d", d);
  svg.appendChild(linePath);

  return svg;
}

export function radar(categories, values, { size = 220, maxValue = 1 } = {}) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "chart");
  svg.setAttribute("viewBox", `0 0 ${size} ${size}`);

  const cx = size / 2;
  const cy = size / 2;
  const radius = size / 2 - 28;
  const n = categories.length;
  if (n < 3) return svg;

  // Axis rings.
  [0.25, 0.5, 0.75, 1].forEach((r) => {
    const ring = ringPath(cx, cy, radius * r, n);
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", ring);
    path.setAttribute("class", "axis");
    svg.appendChild(path);
  });

  // Axis spokes + labels.
  categories.forEach((label, i) => {
    const angle = (Math.PI * 2 * i) / n - Math.PI / 2;
    const x = cx + Math.cos(angle) * radius;
    const y = cy + Math.sin(angle) * radius;
    const spoke = document.createElementNS("http://www.w3.org/2000/svg", "line");
    spoke.setAttribute("x1", cx);
    spoke.setAttribute("y1", cy);
    spoke.setAttribute("x2", x);
    spoke.setAttribute("y2", y);
    spoke.setAttribute("class", "axis");
    svg.appendChild(spoke);

    const lx = cx + Math.cos(angle) * (radius + 14);
    const ly = cy + Math.sin(angle) * (radius + 14);
    const text = document.createElementNS("http://www.w3.org/2000/svg", "text");
    text.setAttribute("x", lx);
    text.setAttribute("y", ly);
    text.setAttribute("text-anchor", "middle");
    text.setAttribute("dominant-baseline", "middle");
    text.textContent = label;
    svg.appendChild(text);
  });

  // Data polygon.
  const points = values.map((v, i) => {
    const angle = (Math.PI * 2 * i) / n - Math.PI / 2;
    const r = Math.max(0, Math.min(1, v / maxValue)) * radius;
    return [cx + Math.cos(angle) * r, cy + Math.sin(angle) * r];
  });
  const d = points.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ") + " Z";

  const fill = document.createElementNS("http://www.w3.org/2000/svg", "path");
  fill.setAttribute("class", "radar-fill");
  fill.setAttribute("d", d);
  svg.appendChild(fill);

  const stroke = document.createElementNS("http://www.w3.org/2000/svg", "path");
  stroke.setAttribute("class", "radar-stroke");
  stroke.setAttribute("d", d);
  svg.appendChild(stroke);

  return svg;
}

function ringPath(cx, cy, r, n) {
  const pts = [];
  for (let i = 0; i < n; i++) {
    const angle = (Math.PI * 2 * i) / n - Math.PI / 2;
    pts.push([cx + Math.cos(angle) * r, cy + Math.sin(angle) * r]);
  }
  return pts.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ") + " Z";
}

export function scatter(points, highlightIds = new Set(), { size = 220 } = {}) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "chart");
  svg.setAttribute("viewBox", `0 0 ${size} ${size}`);
  if (!points.length) return svg;

  const xs = points.map((p) => p.x);
  const ys = points.map((p) => p.y);
  const minX = Math.min(...xs), maxX = Math.max(...xs);
  const minY = Math.min(...ys), maxY = Math.max(...ys);
  const rangeX = maxX - minX || 1;
  const rangeY = maxY - minY || 1;
  const pad = 10;

  points.forEach((p) => {
    const x = pad + ((p.x - minX) / rangeX) * (size - 2 * pad);
    const y = pad + ((p.y - minY) / rangeY) * (size - 2 * pad);
    const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    circle.setAttribute("cx", x.toFixed(1));
    circle.setAttribute("cy", y.toFixed(1));
    circle.setAttribute("r", highlightIds.has(p.id) ? 4 : 2);
    circle.setAttribute("class", "scatter-dot" + (highlightIds.has(p.id) ? " member" : ""));
    svg.appendChild(circle);
  });

  return svg;
}
