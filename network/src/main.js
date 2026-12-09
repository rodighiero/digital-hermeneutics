// Playground: balanced groups, their links and the layout are recomputed live in the browser
// from the chapters' similarity matrix (public/sims/, built by export_sims.py).
import './style.css';
import * as d3 from 'd3-force';
import { computeNetwork, cohesion } from './engine.js';

const NS = 'http://www.w3.org/2000/svg';
const COLORS = ['#3a6ea5', '#c4572d', '#4f8a4b', '#8e5aa8', '#b28a1c', '#2d8b8b', '#b0466c', '#7d7d55',
                '#5a7fb0', '#a8653a', '#6a9a5c', '#9a6fb5'];
const DEFAULTS = { groups: 8 };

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
const color = c => COLORS[c % COLORS.length];

// ── state <-> URL hash ──
function readHash() {
  const h = new URLSearchParams(location.hash.slice(1));
  for (const k in DEFAULTS) if (h.has(k)) state[k] = +h.get(k);
}
function writeHash() {
  const h = new URLSearchParams();
  for (const k in state) h.set(k, state[k]);
  history.replaceState(null, '', '#' + h.toString());
}

// ── group labels ──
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
let raf = 0;
function update() {
  cancelAnimationFrame(raf);
  raf = requestAnimationFrame(render);
}
function render() {
  writeHash();
  const n = sim.length;
  // The engine forms the groups and derives the links from them.
  const t0 = performance.now();
  const out = computeNetwork({
    nodes: chapters.map(c => ({ slug: c.slug })), similarity: sim, params: { groups: state.groups },
  }, d3, { seed: 7 });
  const ms = performance.now() - t0;
  const groups = out.groups.map(g => g.members);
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
    return el('line', { x1: a.x, y1: a.y, x2: b.x, y2: b.y, class: 'link' + (l.bridge ? ' bridge' : '') }, gl);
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
  const brn = out.links.filter(l => l.bridge).length;
  const mean = coh.reduce((a, b) => a + b, 0) / coh.length;
  $('stats').textContent = `${out.links.length} links (${brn} between groups) · ${groups.length} groups, ` +
    `mean sim ${mean.toFixed(2)} (min ${Math.min(...coh).toFixed(2)}) · layout ${Math.round(ms)} ms`;
}

// ── controls ──
function sync() {
  $('groups').value = state.groups;
  $('groups-out').textContent = state.groups;
}
async function init() {
  // Embedding: gte-base-en-v1.5, full text in 512-token chunks (see embed.py).
  [chapters, sim] = await Promise.all([
    fetch('chapters.json').then(r => r.json()),
    fetch('sims/gte-base-en-v1-5-512.json').then(r => r.json()),
  ]);
  readHash();
  $('groups').addEventListener('input', e => { state.groups = +e.target.value; sync(); update(); });
  sync();
  update();
}
init();
