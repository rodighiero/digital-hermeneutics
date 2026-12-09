// Playground: the balanced groups and the layout for each group count on
// offer are precomputed by layouts.js (public/layouts.json); the similarity matrix
// (public/sims/, built by export_sims.py) gives each chapter's most similar chapters.
import './style.css';

const NS = 'http://www.w3.org/2000/svg';
const COLORS = ['#3a6ea5', '#c4572d', '#4f8a4b', '#8e5aa8', '#b28a1c', '#2d8b8b', '#b0466c', '#7d7d55',
                '#5a7fb0', '#a8653a', '#6a9a5c', '#9a6fb5'];

const $ = id => document.getElementById(id);
const svg = $('net'), info = $('info'), legend = $('legend');
let groupCount = +new URLSearchParams(location.hash.slice(1)).get('groups') || 8;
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

// ── network ──
function render() {
  history.replaceState(null, '', '#groups=' + groupCount);
  const out = layouts[groupCount];
  const groups = out.groups.map(g => g.members);
  const coh = out.groups.map(g => g.cohesion);
  const cluster = [];
  groups.forEach((g, ci) => g.forEach(i => { cluster[i] = ci; }));
  const nodes = chapters.map((c, i) => ({ ...c, x: out.positions[i][0], y: out.positions[i][1], cluster: cluster[i] }));

  svg.innerHTML = '';
  svg.setAttribute('viewBox', `0 0 ${out.canvas.w} ${out.canvas.h}`);
  const gn = el('g', {}, svg);
  const marks = nodes.map((nd, i) => {
    const g = el('g', { class: 'node', tabindex: 0 }, gn);
    el('circle', { cx: nd.x, cy: nd.y, r: 3 + Math.sqrt(nd.words) / 60, fill: color(nd.cluster) }, g);
    const t = el('text', { x: nd.x + 6, y: nd.y + 3 }, g);
    t.textContent = surname(nd);
    el('title', {}, g).textContent = nd.title;
    ['mouseenter', 'focus', 'click'].forEach(ev => g.addEventListener(ev, () => select(i)));
    return g;
  });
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
  // One radio per precomputed group count, with the mean within-group similarity.
  const counts = Object.keys(layouts).map(Number);
  if (!layouts[groupCount]) groupCount = counts.reduce((a, b) => Math.abs(b - groupCount) < Math.abs(a - groupCount) ? b : a);
  for (const k of counts) {
    const coh = layouts[k].groups.map(g => g.cohesion);
    const label = document.createElement('label');
    const r = document.createElement('input');
    r.type = 'radio'; r.name = 'groups'; r.value = k; r.checked = k === groupCount;
    r.addEventListener('change', () => { groupCount = k; render(); });
    const s = document.createElement('span'); s.className = 'sim';
    s.textContent = (coh.reduce((a, b) => a + b, 0) / coh.length).toFixed(2);
    label.append(r, `${k} clusters`, s);
    $('groups').appendChild(label);
  }
  render();
}
init();
