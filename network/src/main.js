// Playground: the 11 balanced groups and their layout are precomputed by layouts.js
// (public/layouts.json); the similarity matrix
// (public/sims/, built by export_sims.py) gives each chapter's most similar chapters.
import './style.css';
import { Delaunay } from 'd3-delaunay';

const NS = 'http://www.w3.org/2000/svg';
const COLORS = ['#3a6ea5', '#c4572d', '#4f8a4b', '#8e5aa8', '#b28a1c', '#2d8b8b', '#b0466c', '#7d7d55',
                '#5a7fb0', '#a8653a', '#6a9a5c', '#9a6fb5'];

const $ = id => document.getElementById(id);
const svg = $('net'), info = $('info'), legend = $('legend');
const GROUPS = 11;
let chapters = [], layouts = {}, related = [], labels = { keywords: {}, titles: [] };

function el(tag, attrs, parent) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(e);
  return e;
}
const surname = n => n.apa.split(',')[0] + (n.apa.includes('&') ? ' et al.' : '');
const color = c => COLORS[c % COLORS.length];

// ── group labels ──
// Hand-written title (public/labels.json, keyed by the group's chapters), else a keyword vote.
const titleFor = group => {
  const key = group.map(i => chapters[i].slug).sort().join('|');
  const t = labels.titles.find(t => t.members.join('|') === key);
  return t ? t.title : labelFor(group).join(', ');
};
function labelFor(group) {
  const count = new Map();
  group.forEach(i => chapters[i].keywords.forEach((w, r) => {
    const c = count.get(w) || { n: 0, rank: 0 };
    c.n++; c.rank += r; count.set(w, c);
  }));
  return [...count].filter(([, c]) => c.n >= 2 || group.length === 1)
    .sort((a, b) => b[1].n - a[1].n || a[1].rank - b[1].rank).slice(0, 3).map(([w]) => w);
}

// ── labels ──
// Each surname goes right, left, above or below its dot, whichever overlaps the fewest
// dots and already placed labels (measured text widths; ties keep the earlier side).
function placeLabels(nodes, radius, texts) {
  const boxes = nodes.map((n, i) => [n.x - radius[i] - 1, n.y - radius[i] - 1, n.x + radius[i] + 1, n.y + radius[i] + 1]);
  const overlap = b => boxes.reduce((t, o) => {
    const dx = Math.min(b[2], o[2]) - Math.max(b[0], o[0]), dy = Math.min(b[3], o[3]) - Math.max(b[1], o[1]);
    return t + (dx > 0 && dy > 0 ? dx * dy : 0);
  }, 0);
  // Most crowded first, so they get the free sides.
  const crowd = i => nodes.reduce((t, n, j) => t + (j !== i && Math.hypot(n.x - nodes[i].x, n.y - nodes[i].y) < 60), 0);
  const order = nodes.map((_, i) => i).sort((a, b) => crowd(b) - crowd(a) || a - b);
  for (const i of order) {
    const n = nodes[i], r = radius[i], t = texts[i];
    const w = t.getComputedTextLength(), h = 8;
    const cands = [
      [n.x + r + 2, n.y + 3, 'start', [n.x + r + 2, n.y - h / 2 - 1, n.x + r + 2 + w, n.y + h / 2]],
      [n.x - r - 2, n.y + 3, 'end', [n.x - r - 2 - w, n.y - h / 2 - 1, n.x - r - 2, n.y + h / 2]],
      [n.x, n.y - r - 3, 'middle', [n.x - w / 2, n.y - r - 3 - h, n.x + w / 2, n.y - r - 2]],
      [n.x, n.y + r + 9, 'middle', [n.x - w / 2, n.y + r + 1, n.x + w / 2, n.y + r + 10]],
    ];
    const best = cands.reduce((a, c, k) => (overlap(c[3]) + k * 0.5 < overlap(a[3]) + cands.indexOf(a) * 0.5 ? c : a));
    t.setAttribute('x', best[0]); t.setAttribute('y', best[1]); t.setAttribute('text-anchor', best[2]);
    boxes.push(best[3]);
  }
}

// ── network ──
function render() {
  const out = layouts[GROUPS];
  const groups = out.groups.map(g => g.members);
  const coh = out.groups.map(g => g.cohesion);
  const cluster = [];
  groups.forEach((g, ci) => g.forEach(i => { cluster[i] = ci; }));
  const nodes = chapters.map((c, i) => ({ ...c, x: out.positions[i][0], y: out.positions[i][1], cluster: cluster[i] }));

  svg.innerHTML = '';
  svg.setAttribute('viewBox', `0 0 ${out.canvas.w} ${out.canvas.h}`);
  // Borders between clusters: the Voronoi cells of the chapters, bounded a little beyond
  // the outermost dots; only the edges shared by two chapters of different clusters are drawn.
  const gb = el('g', { class: 'borders' }, svg);
  const PAD = 30;
  const xs = nodes.map(n => n.x), ys = nodes.map(n => n.y);
  const vor = Delaunay.from(nodes, n => n.x, n => n.y)
    .voronoi([Math.min(...xs) - PAD, Math.min(...ys) - PAD, Math.max(...xs) + PAD, Math.max(...ys) + PAD]);
  const same = (p, q) => Math.abs(p[0] - q[0]) < 1e-6 && Math.abs(p[1] - q[1]) < 1e-6;
  nodes.forEach((n, i) => {
    const cell = vor.cellPolygon(i);
    for (const j of vor.neighbors(i)) {
      if (j < i || nodes[j].cluster === n.cluster) continue;
      const other = vor.cellPolygon(j);
      const shared = cell.slice(0, -1).filter(p => other.some(q => same(p, q)));
      if (shared.length === 2)
        el('line', { x1: shared[0][0], y1: shared[0][1], x2: shared[1][0], y2: shared[1][1] }, gb);
    }
  });
  const gn = el('g', {}, svg);
  const radius = nodes.map(nd => 3 + Math.sqrt(nd.words) / 60);
  const marks = nodes.map((nd, i) => {
    const g = el('g', { class: 'node', tabindex: 0 }, gn);
    el('circle', { cx: nd.x, cy: nd.y, r: radius[i], fill: color(nd.cluster) }, g);
    el('text', {}, g).textContent = surname(nd);
    el('title', {}, g).textContent = nd.title;
    ['mouseenter', 'focus', 'click'].forEach(ev => g.addEventListener(ev, () => select(i)));
    return g;
  });
  placeLabels(nodes, radius, marks.map(m => m.querySelector('text')));
  function select(i) {
    const nd = nodes[i];
    // The chapter and its most similar chapters stay lit.
    marks.forEach((m, j) => m.classList.toggle('dim', j !== i && !related[i].some(([, r]) => r === j)));
    info.innerHTML = '';
    const h = document.createElement('h2'); h.textContent = nd.title; info.appendChild(h);
    const p = document.createElement('p'); p.className = 'authors'; p.textContent = nd.authors; info.appendChild(p);
    const kw = labels.keywords[nd.slug];
    if (kw) { const k = document.createElement('p'); k.className = 'keywords'; k.textContent = kw.join(' · '); info.appendChild(k); }
    const s = document.createElement('p'); s.className = 'hint'; s.textContent = 'Most similar chapters'; info.appendChild(s);
    const ol = document.createElement('ol');
    related[i].forEach(([v, j]) => {
      const li = document.createElement('li');
      li.textContent = `${surname(nodes[j])} – ${nodes[j].title} `;
      const sp = document.createElement('span'); sp.className = 'sim'; sp.textContent = v.toFixed(2);
      li.appendChild(sp); ol.appendChild(li);
    });
    info.appendChild(ol);
  }
  const clear = () => marks.forEach(m => m.classList.remove('dim'));
  svg.onmouseleave = clear;

  legend.innerHTML = '';
  groups.forEach((g, ci) => {
    const li = document.createElement('li');
    const sw = document.createElement('span'); sw.className = 'sw'; sw.style.background = color(ci);
    li.appendChild(sw);
    const name = document.createElement('span'); name.className = 'name';
    name.textContent = name.title = titleFor(g) || g.map(i => surname(nodes[i])).join(', ');
    const num = document.createElement('span'); num.className = 'num';
    num.textContent = `${g.length} · ${coh[ci].toFixed(2)}`;
    li.append(name, num);
    li.addEventListener('mouseenter', () => marks.forEach((m, j) => m.classList.toggle('dim', nodes[j].cluster !== ci)));
    li.addEventListener('mouseleave', clear);
    legend.appendChild(li);
  });
}

async function init() {
  // Embedding: gte-base-en-v1.5, full text in 512-token chunks (see embed.py).
  let sim;
  [chapters, sim, layouts] = await Promise.all([
    fetch('chapters.json').then(r => r.json()),
    fetch('sims/gte-base-en-v1-5-512.json').then(r => r.json()),
    fetch('layouts.json').then(r => r.json()),
  ]);
  labels = await fetch('labels.json').then(r => r.ok ? r.json() : labels).catch(() => labels);
  // Most similar chapters, per chapter (the matrix never changes).
  related = sim.map((row, i) => row.map((v, j) => [v, j]).filter(([, j]) => j !== i).sort((a, b) => b[0] - a[0]).slice(0, 3));
  render();
}
init();
