// Parameter playground: links, groups and layout are recomputed live in the browser
// from the chapters' similarity matrix (public/sims/, built by export_sims.py).
import './style.css';
import * as d3 from 'd3-force';
import { computeNetwork, buildLinks, components, linkageGroups, cohesion } from './engine.js';

const NS = 'http://www.w3.org/2000/svg';
const COLORS = ['#3a6ea5', '#c4572d', '#4f8a4b', '#8e5aa8', '#b28a1c', '#2d8b8b', '#b0466c', '#7d7d55',
                '#5a7fb0', '#a8653a', '#6a9a5c', '#9a6fb5'];
const NONE = '#9a9a9f';
const K_MAX = 8, S_MIN = 0.55, S_MAX = 0.85, S_STEP = 0.01;
const METRICS = [['unlinked', 'chapters without links'], ['groups', 'groups'], ['largest', 'largest group'], ['links', 'links']];
const DEFAULTS = { k: 3, s: 0.711, fbon: 1, fb: 0.62, rule: 'balanced', groups: 8, min: 3, max: 3, cs: 0.70, metric: 'unlinked' };

const $ = id => document.getElementById(id);
const svg = $('net'), info = $('info'), legend = $('legend');
const state = { ...DEFAULTS };
let chapters = [], sim = null;

function el(tag, attrs, parent) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(e);
  return e;
}
const surname = n => n.apa.split(',')[0] + (n.apa.includes('&') ? ' et al.' : '');
const color = c => (c == null ? NONE : COLORS[c % COLORS.length]);
const fmt = v => (+v).toFixed(3).replace(/0$/, '');

// ── state <-> URL hash ──
function readHash() {
  const h = new URLSearchParams(location.hash.slice(1));
  for (const k in DEFAULTS) if (h.has(k)) state[k] = typeof DEFAULTS[k] === 'number' ? +h.get(k) : h.get(k);
}
function writeHash() {
  const h = new URLSearchParams();
  for (const k in state) h.set(k, state[k]);
  history.replaceState(null, '', '#' + h.toString());
}

// ── groups for the current parameters ──
function groupsFor(links) {
  const n = sim.length;
  const g = state.rule === 'linkage'
    ? linkageGroups(sim, state.max, state.cs)
    : components(n, links.filter(l => !l.fb));
  return g.filter(x => x.length >= state.min);
}
function labelFor(group) {
  const count = new Map();
  group.forEach(i => chapters[i].keywords.forEach((w, r) => {
    const c = count.get(w) || { n: 0, rank: 0 };
    c.n++; c.rank += r; count.set(w, c);
  }));
  return [...count].filter(([, c]) => c.n >= 2 || group.length === 1)
    .sort((a, b) => b[1].n - a[1].n || a[1].rank - b[1].rank).slice(0, 3).map(([w]) => w);
}

// ── matrix of k × strong ──
function metricFor(k, s) {
  const links = buildLinks(sim, k, s, state.fbon ? state.fb : 2);
  const n = sim.length;
  if (state.metric === 'links') return links.length;
  if (state.metric === 'unlinked') {
    const deg = new Array(n).fill(0);
    links.forEach(l => { deg[l.source]++; deg[l.target]++; });
    return deg.filter(d => d === 0).length;
  }
  const comps = components(n, links.filter(l => !l.fb)).filter(g => g.length >= state.min);
  if (state.metric === 'groups') return comps.length;
  return comps.length ? comps[0].length : 0;
}
function drawMatrix() {
  const m = $('matrix');
  m.innerHTML = '';
  const cols = Math.round((S_MAX - S_MIN) / S_STEP) + 1;
  m.style.gridTemplateColumns = `repeat(${cols}, 1fr)`;
  const vals = [];
  for (let k = 1; k <= K_MAX; k++)
    for (let c = 0; c < cols; c++) vals.push([k, +(S_MIN + c * S_STEP).toFixed(2), 0]);
  vals.forEach(v => { v[2] = metricFor(v[0], v[1]); });
  const hi = Math.max(1, ...vals.map(v => v[2]));
  const curCol = Math.round((state.s - S_MIN) / S_STEP);
  vals.forEach(([k, s, val]) => {
    const d = document.createElement('button');
    d.type = 'button';
    d.className = 'cell' + (k === state.k && Math.round((s - S_MIN) / S_STEP) === curCol ? ' cur' : '');
    d.style.setProperty('--a', (0.08 + 0.92 * val / hi).toFixed(3));
    d.title = `k = ${k}, strong ≥ ${s.toFixed(2)}: ${val} ${METRICS.find(x => x[0] === state.metric)[1]}`;
    d.addEventListener('click', () => { state.k = k; state.s = s; sync(); update(); });
    m.appendChild(d);
  });
}

// ── network ──
let raf = 0;
function update() {
  cancelAnimationFrame(raf);
  raf = requestAnimationFrame(render);
}
function render() {
  writeHash();
  const balanced = state.rule === 'balanced';
  if (!balanced) drawMatrix();
  const n = sim.length;
  // Balanced: the engine forms the groups and derives the links from them.
  let groups = balanced ? [] : groupsFor(buildLinks(sim, state.k, state.s, state.fbon ? state.fb : 2));
  const t0 = performance.now();
  const out = computeNetwork({
    nodes: chapters.map(c => ({ slug: c.slug })), similarity: sim,
    params: balanced ? { rule: 'balanced', groups: state.groups }
      : { mutual_k: state.k, strong_sim: state.s, fallback_sim: state.fbon ? state.fb : 2 },
    groups: state.rule === 'linkage' ? groups : [],
  }, d3, { seed: 7 });
  const ms = performance.now() - t0;
  if (balanced) groups = out.groups.map(g => g.members);
  const coh = groups.map(g => cohesion(sim, g));
  const cluster = new Array(n).fill(null);
  groups.forEach((g, ci) => g.forEach(i => { cluster[i] = ci; }));
  const nodes = chapters.map((c, i) => ({ ...c, x: out.positions[i][0], y: out.positions[i][1], cluster: cluster[i] }));

  svg.innerHTML = '';
  svg.setAttribute('viewBox', `0 0 ${out.canvas.w} ${out.canvas.h}`);
  const gl = el('g', {}, svg), gn = el('g', {}, svg);
  const adj = nodes.map(() => new Set());
  const lines = out.links.map(l => {
    adj[l.source].add(l.target); adj[l.target].add(l.source);
    const a = nodes[l.source], b = nodes[l.target];
    return el('line', { x1: a.x, y1: a.y, x2: b.x, y2: b.y, class: 'link' + (l.fb ? ' fb' : '') + (l.bridge ? ' bridge' : '') }, gl);
  });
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
    marks.forEach((m, j) => m.classList.toggle('dim', j !== i && !adj[i].has(j)));
    out.links.forEach((l, k) => {
      const on = l.source === i || l.target === i;
      lines[k].classList.toggle('on', on);
      lines[k].classList.toggle('dim', !on);
    });
    const rel = sim[i].map((v, j) => [v, j]).filter(([, j]) => j !== i).sort((a, b) => b[0] - a[0]).slice(0, 3);
    info.innerHTML = '';
    const h = document.createElement('h2'); h.textContent = nd.title; info.appendChild(h);
    const p = document.createElement('p'); p.className = 'authors'; p.textContent = nd.authors; info.appendChild(p);
    const s = document.createElement('p'); s.className = 'hint'; s.textContent = 'Most similar chapters'; info.appendChild(s);
    const ol = document.createElement('ol');
    rel.forEach(([v, j]) => {
      const li = document.createElement('li');
      li.textContent = `${surname(nodes[j])} – ${nodes[j].title} `;
      const sp = document.createElement('span'); sp.className = 'sim'; sp.textContent = v.toFixed(2);
      li.appendChild(sp); ol.appendChild(li);
    });
    info.appendChild(ol);
  }
  const clear = () => { marks.forEach(m => m.classList.remove('dim')); lines.forEach(l => l.classList.remove('on', 'dim')); };
  svg.onmouseleave = clear;

  legend.innerHTML = '';
  groups.forEach((g, ci) => {
    const li = document.createElement('li');
    const sw = document.createElement('span'); sw.className = 'sw'; sw.style.background = color(ci);
    li.appendChild(sw);
    li.appendChild(document.createTextNode(`${labelFor(g).join(', ') || g.map(i => surname(nodes[i])).join(', ')} (${g.length} · ${coh[ci].toFixed(2)})`));
    li.addEventListener('mouseenter', () => marks.forEach((m, j) => m.classList.toggle('dim', nodes[j].cluster !== ci)));
    li.addEventListener('mouseleave', clear);
    legend.appendChild(li);
  });
  const deg = new Array(n).fill(0);
  out.links.forEach(l => { deg[l.source]++; deg[l.target]++; });
  const fbn = out.links.filter(l => l.fb).length, brn = out.links.filter(l => l.bridge).length;
  const mean = coh.length ? coh.reduce((a, b) => a + b, 0) / coh.length : 0;
  $('stats').textContent = (balanced ? `${out.links.length} links (${brn} between groups)`
    : `${out.links.length} links (${fbn} fallback) · ${deg.filter(d => !d).length} without links`) +
    ` · ${groups.length} groups` + (coh.length ? `, mean sim ${mean.toFixed(2)} (min ${Math.min(...coh).toFixed(2)})` : '') +
    ` · layout ${Math.round(ms)} ms`;
}

// ── controls ──
function sync() {
  $('rule').querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.v === state.rule));
  for (const [id, key] of [['k', 'k'], ['s', 's'], ['fb', 'fb'], ['min', 'min'], ['max', 'max'], ['cs', 'cs'], ['groups', 'groups']]) {
    $(id).value = state[key];
    $(id + '-out').textContent = ['k', 'min', 'max', 'groups'].includes(id) ? state[key] : fmt(state[key]);
  }
  $('fb-on').checked = !!state.fbon;
  $('fb').disabled = !state.fbon;
  $('linkage-opts').hidden = state.rule !== 'linkage';
  const balanced = state.rule === 'balanced';
  $('balanced-opts').hidden = !balanced;
  $('min-label').hidden = balanced;
  $('links-box').hidden = balanced;
  $('matrix-box').hidden = balanced;
  $('metric').value = state.metric;
}
function segmented(id, options, key, onChange) {
  options.forEach(([v, label]) => {
    const b = document.createElement('button');
    b.type = 'button'; b.dataset.v = v; b.textContent = label;
    b.addEventListener('click', () => { state[key] = v; sync(); onChange(); });
    $(id).appendChild(b);
  });
}
async function init() {
  // Embedding: gte-base-en-v1.5, full text in 512-token chunks (see embed.py).
  [chapters, sim] = await Promise.all([
    fetch('chapters.json').then(r => r.json()),
    fetch('sims/gte-base-en-v1-5-512.json').then(r => r.json()),
  ]);
  readHash();
  segmented('rule', [['balanced', 'balanced'], ['components', 'linked'], ['linkage', 'similar']], 'rule', update);
  METRICS.forEach(([v, l]) => { const o = document.createElement('option'); o.value = v; o.textContent = l; $('metric').appendChild(o); });
  $('metric').addEventListener('change', e => { state.metric = e.target.value; update(); });
  $('fb-on').addEventListener('change', e => { state.fbon = e.target.checked ? 1 : 0; sync(); update(); });
  for (const id of ['k', 's', 'fb', 'min', 'max', 'cs', 'groups'])
    $(id).addEventListener('input', e => { state[id] = +e.target.value; sync(); update(); });
  sync();
  update();
}
init();
