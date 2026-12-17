// 題目配圖：把模型給的結構化 figure 畫成 inline SVG；座標、顏色與文字都不寫死在資料裡。
// 座標慣例 x 向右、y 向下（SVG）；直角記號依水平／垂直自動偵測，不要求模型標。

const FIGURE_SVG_NS = 'http://www.w3.org/2000/svg';
const FIGURE_PADDING = 64;
const FIGURE_TARGET_SPAN = 200;
const FIGURE_RIGHT_ANGLE_SIZE = 8;
const FIGURE_VERTEX_OFFSET = 16;
const FIGURE_LABEL_OFFSET = 24;
const FIGURE_LABEL_BOX_MIN_WIDTH = 26;
const FIGURE_LABEL_BOX_CHAR_WIDTH = 8;
const FIGURE_LABEL_BOX_HEIGHT = 22;
const FIGURE_AXIS_EPSILON = 1e-4;

let figurePatternSeq = 0;

function figureSvgElement(tag) {
  return document.createElementNS(FIGURE_SVG_NS, tag);
}

function figurePointsMap(figure) {
  const map = new Map();
  figure.points.forEach((point) => map.set(point.id, point));
  return map;
}

function figureCentroid(figure) {
  let sumX = 0;
  let sumY = 0;
  figure.points.forEach((point) => {
    sumX += point.x;
    sumY += point.y;
  });
  return { x: sumX / figure.points.length, y: sumY / figure.points.length };
}

function figureGeometry(figure) {
  const xs = figure.points.map((point) => point.x);
  const ys = figure.points.map((point) => point.y);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  const span = Math.max(maxX - minX, maxY - minY, 1e-6);
  const scale = FIGURE_TARGET_SPAN / span;
  const toX = (x) => (x - minX) * scale + FIGURE_PADDING;
  const toY = (y) => (y - minY) * scale + FIGURE_PADDING;
  return {
    toX,
    toY,
    width: (maxX - minX) * scale + FIGURE_PADDING * 2,
    height: (maxY - minY) * scale + FIGURE_PADDING * 2,
  };
}

function figurePointCoordinates(figure, ids, geometry) {
  const points = figurePointsMap(figure);
  return ids.map((id) => {
    const point = points.get(id);
    return `${geometry.toX(point.x)},${geometry.toY(point.y)}`;
  });
}

// pattern id 每張圖唯一，避免同一頁多張圖的 defs 撞 id。
function createHatchPattern() {
  figurePatternSeq += 1;
  const pattern = figureSvgElement('pattern');
  pattern.setAttribute('id', `figure-hatch-${figurePatternSeq}`);
  pattern.setAttribute('width', '7');
  pattern.setAttribute('height', '7');
  pattern.setAttribute('patternUnits', 'userSpaceOnUse');
  pattern.setAttribute('patternTransform', 'rotate(45)');

  const background = figureSvgElement('rect');
  background.setAttribute('width', '7');
  background.setAttribute('height', '7');
  background.setAttribute('class', 'figure-hatch-bg');
  pattern.appendChild(background);

  const line = figureSvgElement('line');
  line.setAttribute('x1', '0');
  line.setAttribute('y1', '0');
  line.setAttribute('x2', '0');
  line.setAttribute('y2', '7');
  line.setAttribute('class', 'figure-hatch-line');
  pattern.appendChild(line);
  return pattern;
}

// 只有外框相鄰兩邊一邊水平、一邊垂直時才畫小正方形；座標已等比縮放，方向不變。
function appendRightAngleMarks(svg, figure, geometry) {
  const outline = figure.polygons.find((polygon) => polygon.style === 'outline');
  if (!outline || outline.points.length < 3) return;
  const points = figurePointsMap(figure);
  const ids = outline.points;
  ids.forEach((id, index) => {
    const prev = points.get(ids[(index - 1 + ids.length) % ids.length]);
    const current = points.get(id);
    const next = points.get(ids[(index + 1) % ids.length]);
    const vx1 = geometry.toX(prev.x) - geometry.toX(current.x);
    const vy1 = geometry.toY(prev.y) - geometry.toY(current.y);
    const vx2 = geometry.toX(next.x) - geometry.toX(current.x);
    const vy2 = geometry.toY(next.y) - geometry.toY(current.y);
    const horizontalVertical =
      (Math.abs(vy1) < FIGURE_AXIS_EPSILON && Math.abs(vx2) < FIGURE_AXIS_EPSILON) ||
      (Math.abs(vx1) < FIGURE_AXIS_EPSILON && Math.abs(vy2) < FIGURE_AXIS_EPSILON);
    if (!horizontalVertical) return;
    const len1 = Math.hypot(vx1, vy1);
    const len2 = Math.hypot(vx2, vy2);
    if (!len1 || !len2) return;
    const size = Math.min(FIGURE_RIGHT_ANGLE_SIZE, len1 * 0.45, len2 * 0.45);
    const ux1 = vx1 / len1;
    const uy1 = vy1 / len1;
    const ux2 = vx2 / len2;
    const uy2 = vy2 / len2;
    const cx = geometry.toX(current.x);
    const cy = geometry.toY(current.y);
    const mark = figureSvgElement('path');
    mark.setAttribute(
      'd',
      [
        `M ${cx + ux1 * size} ${cy + uy1 * size}`,
        `L ${cx + (ux1 + ux2) * size} ${cy + (uy1 + uy2) * size}`,
        `L ${cx + ux2 * size} ${cy + uy2 * size}`,
      ].join(' '),
    );
    mark.setAttribute('class', 'figure-angle-mark');
    svg.appendChild(mark);
  });
}

function appendVertexLabels(svg, figure, geometry) {
  const centroid = figureCentroid(figure);
  const cx = geometry.toX(centroid.x);
  const cy = geometry.toY(centroid.y);
  figure.points.forEach((point) => {
    const px = geometry.toX(point.x);
    const py = geometry.toY(point.y);
    let dx = px - cx;
    let dy = py - cy;
    const length = Math.hypot(dx, dy);
    if (length < 1e-6) {
      dx = 0;
      dy = -1;
    } else {
      dx /= length;
      dy /= length;
    }
    const label = figureSvgElement('text');
    label.setAttribute('x', String(px + dx * FIGURE_VERTEX_OFFSET));
    label.setAttribute('y', String(py + dy * FIGURE_VERTEX_OFFSET));
    label.setAttribute('text-anchor', 'middle');
    label.setAttribute('dominant-baseline', 'central');
    label.setAttribute('class', 'figure-vertex-label');
    label.textContent = point.id;
    svg.appendChild(label);
  });
}

function appendEdgeLabels(svg, figure, geometry) {
  const points = figurePointsMap(figure);
  const centroid = figureCentroid(figure);
  const cx = geometry.toX(centroid.x);
  const cy = geometry.toY(centroid.y);
  figure.edge_labels.forEach((edge) => {
    const from = points.get(edge.from);
    const to = points.get(edge.to);
    if (!from || !to) return;
    const fromX = geometry.toX(from.x);
    const fromY = geometry.toY(from.y);
    const toX = geometry.toX(to.x);
    const toY = geometry.toY(to.y);
    const midX = (fromX + toX) / 2;
    const midY = (fromY + toY) / 2;
    const ex = toX - fromX;
    const ey = toY - fromY;
    const edgeLength = Math.hypot(ex, ey);
    if (!edgeLength) return;
    // 沿邊的中垂線往外放，凹多邊形也不會把標籤推去撞頂點字母或壓在邊上。
    let nx = -ey / edgeLength;
    let ny = ex / edgeLength;
    if ((midX - cx) * nx + (midY - cy) * ny < 0) {
      nx = -nx;
      ny = -ny;
    }
    const labelWidth = Math.max(
      FIGURE_LABEL_BOX_MIN_WIDTH,
      FIGURE_LABEL_BOX_CHAR_WIDTH * edge.text.length + FIGURE_LABEL_BOX_HEIGHT / 2,
    );
    // 標籤盒沿法線的支撐半徑；偏移再加固定留白，短邊的標籤才不會壓到端點字母。
    const labelHalfExtent =
      (Math.abs(nx) * labelWidth + Math.abs(ny) * FIGURE_LABEL_BOX_HEIGHT) / 2;
    const labelOffset = FIGURE_LABEL_OFFSET + labelHalfExtent;
    const labelX = midX + nx * labelOffset;
    const labelY = midY + ny * labelOffset;
    const foreign = figureSvgElement('foreignObject');
    foreign.setAttribute('x', String(labelX - labelWidth / 2));
    foreign.setAttribute('y', String(labelY - FIGURE_LABEL_BOX_HEIGHT / 2));
    foreign.setAttribute('width', String(labelWidth));
    foreign.setAttribute('height', String(FIGURE_LABEL_BOX_HEIGHT));
    foreign.setAttribute('class', 'figure-edge-foreign');
    const textBox = document.createElement('div');
    textBox.className = 'figure-edge-label';
    renderRichText(textBox, edge.text);
    foreign.appendChild(textBox);
    svg.appendChild(foreign);
  });
}

function renderFigure(figure) {
  if (!figure || !Array.isArray(figure.points) || figure.points.length === 0) return null;
  const geometry = figureGeometry(figure);
  const svg = figureSvgElement('svg');
  svg.setAttribute('viewBox', `0 0 ${geometry.width} ${geometry.height}`);
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', '幾何圖形');
  svg.setAttribute('class', 'figure-svg');

  const hasHatch = figure.polygons.some((polygon) => polygon.style === 'hatch');
  let hatchId = null;
  if (hasHatch) {
    const pattern = createHatchPattern();
    hatchId = pattern.getAttribute('id');
    const defs = figureSvgElement('defs');
    defs.appendChild(pattern);
    svg.appendChild(defs);
  }

  const styleOrder = { fill: 0, hatch: 1, outline: 2 };
  const polygons = [...figure.polygons].sort(
    (left, right) => styleOrder[left.style] - styleOrder[right.style],
  );
  polygons.forEach((polygon) => {
    const node = figureSvgElement('polygon');
    node.setAttribute('points', figurePointCoordinates(figure, polygon.points, geometry).join(' '));
    node.setAttribute('class', `figure-polygon figure-polygon--${polygon.style}`);
    if (polygon.style === 'hatch' && hatchId) {
      // 用 style 而不是 fill 屬性：CSS 的 .figure-polygon--hatch fill 會蓋過屬性。
      node.style.fill = `url(#${hatchId})`;
    }
    svg.appendChild(node);
  });

  appendRightAngleMarks(svg, figure, geometry);
  appendVertexLabels(svg, figure, geometry);
  appendEdgeLabels(svg, figure, geometry);
  return svg;
}

window.renderFigure = renderFigure;
