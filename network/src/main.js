// Draws network.json (built by build.py) as plain SVG: positions are precomputed.
import './style.css';
import base from '../network.json';
import k3s069 from '../network-k3-069.json';
import k4 from '../network-k4.json';
import k5 from '../network-k5.json';
import k6 from '../network-k6.json';

// Variants shown by the buttons in the panel.
const VARIANTS = [
  { key: 'base', label: 'k = 3 + fallback', data: base },
  { key: 'k3s069', label: 'k = 3, ≥ 0.69', data: k3s069 },
  { key: 'k4', label: 'k = 4', data: k4 },
  { key: 'k5', label: 'k = 5', data: k5 },
  { key: 'k6', label: 'k = 6', data: k6 },
];

  const NS = 'http://www.w3.org/2000/svg';
  const COLORS = ['#3a6ea5', '#c4572d', '#4f8a4b', '#8e5aa8', '#b28a1c', '#2d8b8b', '#b0466c', '#6b6b6b'];
  const NONE = '#9a9a9f';
  const svg = document.getElementById('net');
  const info = document.getElementById('info');

  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  const surname = n => n.apa.split(',')[0] + (n.apa.includes('&') ? ' et al.' : '');
  const color = c => (c == null ? NONE : COLORS[c % COLORS.length]);

const legend = document.getElementById('legend');

function render(data) {
    svg.innerHTML = '';
    legend.innerHTML = '';
    info.innerHTML = '<p class="hint">Hover or tap a chapter.</p>';
    const nodes = data.nodes, bySlug = {};
    nodes.forEach((n, i) => { bySlug[n.slug] = i; });
    svg.setAttribute('viewBox', `0 0 ${data.canvas.w} ${data.canvas.h}`);
    const gl = el('g', {}, svg), gn = el('g', {}, svg);
    const adj = nodes.map(() => new Set());
    const lines = data.links.map(function (l) {
      adj[l.source].add(l.target); adj[l.target].add(l.source);
      const a = nodes[l.source], b = nodes[l.target];
      return el('line', { x1: a.x, y1: a.y, x2: b.x, y2: b.y, class: 'link' + (l.fb ? ' fb' : '') }, gl);
    });
    const marks = nodes.map(function (n, i) {
      const g = el('g', { class: 'node', tabindex: 0 }, gn);
      el('circle', { cx: n.x, cy: n.y, r: 3 + Math.sqrt(n.words) / 60, fill: color(n.cluster) }, g);
      const t = el('text', { x: n.x + 6, y: n.y + 3 }, g);
      t.textContent = surname(n);
      const title = el('title', {}, g); title.textContent = n.title;
      g.addEventListener('mouseenter', () => select(i));
      g.addEventListener('focus', () => select(i));
      g.addEventListener('click', () => select(i));
      return g;
    });

    function select(i) {
      const n = nodes[i];
      marks.forEach((m, j) => m.classList.toggle('dim', j !== i && !adj[i].has(j)));
      data.links.forEach((l, k) => {
        const on = l.source === i || l.target === i;
        lines[k].classList.toggle('on', on);
        lines[k].classList.toggle('dim', !on);
      });
      info.innerHTML = '';
      const h = document.createElement('h2'); h.textContent = n.title; info.appendChild(h);
      const p = document.createElement('p'); p.className = 'authors'; p.textContent = n.authors; info.appendChild(p);
      const s = document.createElement('p'); s.className = 'hint'; s.textContent = 'Most similar chapters'; info.appendChild(s);
      const ol = document.createElement('ol');
      n.related.forEach(function (r) {
        const m = nodes[bySlug[r.slug]];
        const li = document.createElement('li');
        li.textContent = `${surname(m)} – ${m.title} `;
        const sp = document.createElement('span'); sp.className = 'sim'; sp.textContent = r.sim.toFixed(2);
        li.appendChild(sp); ol.appendChild(li);
      });
      info.appendChild(ol);
    }
    function clear() {
      marks.forEach(m => m.classList.remove('dim'));
      lines.forEach(l => l.classList.remove('on', 'dim'));
    }
    svg.onmouseleave = clear;

  // Float the panel over the emptiest corner of the network (header holds the top-left).
  const W = data.canvas.w, H = data.canvas.h;
  const corners = { 'bottom-right': [1, 1], 'bottom-left': [0, 1], 'top-right': [1, 0] };
  let best = null, bestCount = Infinity;
  for (const k in corners) {
    const [cx, cy] = corners[k];
    const count = nodes.filter(n => (cx ? n.x > W * 0.58 : n.x < W * 0.42) && (cy ? n.y > H * 0.52 : n.y < H * 0.48)).length;
    if (count < bestCount) { best = k; bestCount = count; }
  }
  document.getElementById('panel').dataset.corner = best;

    data.clusters.forEach(function (c) {
      const li = document.createElement('li');
      const sw = document.createElement('span'); sw.className = 'sw'; sw.style.background = color(c.id);
      li.appendChild(sw);
      li.appendChild(document.createTextNode(`${c.terms.join(', ')} (${c.size})`));
      li.addEventListener('mouseenter', () => marks.forEach((m, j) => m.classList.toggle('dim', nodes[j].cluster !== c.id)));
      li.addEventListener('mouseleave', clear);
      legend.appendChild(li);
    });
    const P = data.params;
    document.getElementById('params').textContent =
      `${nodes.length} chapters. A link joins two chapters that are among each other's ${P.mutual_k} most similar ` +
      `(cosine ≥ ${P.strong_sim})` +
      (data.links.some(l => l.fb) ? '; dashed links connect a chapter otherwise left alone to its closest match. ' : '; no fallback links. ') +
      `Embeddings: ${P.model}, full text in ${P.chunk}-token chunks.`;
}

const buttons = document.getElementById('variants');
VARIANTS.forEach(function (v, i) {
  const b = document.createElement('button');
  b.type = 'button';
  b.textContent = v.label;
  b.addEventListener('click', function () {
    buttons.querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b));
    render(v.data);
  });
  buttons.appendChild(b);
  if (i === 0) b.click();
});
