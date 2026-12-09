/*
 * Network engine shared by layouts.js (playground) and layout.cjs (→ build.py).
 *
 * Two levels. The chapters are split into equal-size groups that maximise within-group
 * similarity (balancedGroups). The groups are then placed by their similarity to each
 * other: the distances between group centroids are drawn as faithfully as two dimensions
 * allow (classical MDS as the start, then stress minimisation), so groups that sit side
 * by side are the most similar ones. The chapters of
 * a group settle around its centre with d3-force, and whole groups are finally slid
 * apart, rigidly, until they no longer touch. The same similarity matrix and params
 * always give the same picture.
 */

const NODE_RADIUS = 3;
// Collide radius = NODE_RADIUS + NODE_SPACING: how close two chapter dots may come.
const NODE_SPACING = 10;
// Pull of each chapter towards its group's centre, and the rest length of the pairs
// inside a group: LINK_DIST_BASE + (1 − sim) · LINK_DIST_SPAN.
const CENTRE_PULL = 0.4;
const LINK_DIST_BASE = 10;
const LINK_DIST_SPAN = 38;
const LAYOUT_TICKS = 400;
// Closest dots of two different groups are slid at least this far apart (rigid moves
// only: shapes and the MDS arrangement are kept, empty space is redistributed).
const GROUP_SPREAD = 44;
const GROUP_SPREAD_PASSES = 300;
// Canonical square stage, and the margin kept clear on every side.
const CANVAS_W = 564;
const CANVAS_H = 564;
const FIT_MARGIN = 40;
// Room kept around each group centre when the MDS map is fitted to the stage.
const GROUP_PAD = 26;

function mulberry32(a) {
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/**
 * Lay out the chapters. `sim` is the similarity matrix (diagonal ignored); `params` =
 * {groups = 11, group_seed = 1, seed = 7}; `d3` provides forceSimulation & co.
 * Returns {canvas, params, groups, positions, fidelity}: `fidelity` is the correlation
 * between the distances of the drawn group centres and the distances of the group
 * centroids in embedding space (1 = the map keeps every pairwise relation).
 */
export function computeNetwork(sim, d3, params = {}) {
  const P = { groups: 11, group_seed: 1, seed: 7, ...params };
  const random = mulberry32(P.seed);
  const N = sim.length;
  const groups = balancedGroups(sim, P.groups, P.group_seed);
  const c = groups.length;
  const comp = new Array(N);
  groups.forEach(function (g, k) { g.forEach(function (i) { comp[i] = k; }); });

  // ── Group geometry ──
  // Mean similarity between two groups, counting a chapter with itself as 1: for unit
  // vectors this is the dot product of the two group centroids, so
  // D2[a][b] = S[a][a] + S[b][b] − 2 S[a][b] is their exact squared distance.
  const S = groups.map(function (ga) {
    return groups.map(function (gb) {
      let t = 0;
      ga.forEach(function (i) { gb.forEach(function (j) { t += i === j ? 1 : sim[i][j]; }); });
      return t / (ga.length * gb.length);
    });
  });
  const D2 = S.map(function (row, a) { return row.map(function (v, b) { return Math.max(0, S[a][a] + S[b][b] - 2 * v); }); });
  const centres = fitToStage(stress(D2.map(function (r) { return r.map(Math.sqrt); }), mds2(D2)));

  // ── Chapters around their group's centre ──
  const nodes = Array.from({ length: N }, function (_, i) {
    const k = comp[i];
    return { i: i, x: centres[k][0] + (random() - 0.5) * 20, y: centres[k][1] + (random() - 0.5) * 20, vx: 0, vy: 0 };
  });
  const pairs = [];
  groups.forEach(function (g) {
    for (let a = 0; a < g.length; a++)
      for (let b = a + 1; b < g.length; b++) pairs.push({ source: g[a], target: g[b], value: sim[g[a]][g[b]] });
  });
  const simulation = d3.forceSimulation(nodes)
    .force('link', d3.forceLink(pairs).id(function (d) { return d.i; })
      .distance(function (d) { return LINK_DIST_BASE + (1 - d.value) * LINK_DIST_SPAN; })
      .strength(function (d) { return 0.5 + d.value * 0.5; }))
    .force('x', d3.forceX(function (d) { return centres[comp[d.i]][0]; }).strength(CENTRE_PULL))
    .force('y', d3.forceY(function (d) { return centres[comp[d.i]][1]; }).strength(CENTRE_PULL))
    .force('collide', d3.forceCollide().radius(NODE_RADIUS + NODE_SPACING))
    .stop();
  for (let t = 0; t < LAYOUT_TICKS; t++) simulation.tick();
  spreadGroups(nodes);

  // How well the drawn arrangement keeps the similarity between groups.
  const drawn = groups.map(function (g) {
    let x = 0, y = 0;
    g.forEach(function (i) { x += nodes[i].x; y += nodes[i].y; });
    return [x / g.length, y / g.length];
  });
  const dDrawn = [], dTrue = [];
  for (let a = 0; a < c; a++) for (let b = a + 1; b < c; b++) {
    dDrawn.push(Math.hypot(drawn[a][0] - drawn[b][0], drawn[a][1] - drawn[b][1]));
    dTrue.push(Math.sqrt(D2[a][b]));
  }

  return {
    canvas: { w: CANVAS_W, h: CANVAS_H },
    params: P,
    /* The groups, strongest first, each with its mean similarity. */
    groups: groups.map(function (g) { return { members: g, cohesion: cohesion(sim, g) }; }),
    positions: nodes.map(function (n) { return [Math.round(n.x * 100) / 100, Math.round(n.y * 100) / 100]; }),
    fidelity: Math.round(pearson(dDrawn, dTrue) * 1000) / 1000,
  };

  // Uniform scale + centring of the MDS map into the stage, keeping GROUP_PAD around
  // every centre inside the margin.
  function fitToStage(pts) {
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    pts.forEach(function (p) { x0 = Math.min(x0, p[0]); x1 = Math.max(x1, p[0]); y0 = Math.min(y0, p[1]); y1 = Math.max(y1, p[1]); });
    const inner = Math.min(CANVAS_W, CANVAS_H) - 2 * (FIT_MARGIN + GROUP_PAD);
    const s = inner / Math.max(1e-9, x1 - x0, y1 - y0);
    const ox = (CANVAS_W - (x1 - x0) * s) / 2, oy = (CANVAS_H - (y1 - y0) * s) / 2;
    return pts.map(function (p) { return [ox + (p[0] - x0) * s, oy + (p[1] - y0) * s]; });
  }

  // Rigid spreading of whole groups (see GROUP_SPREAD); the smaller group moves more.
  function spreadGroups(nodes) {
    const members = groups.map(function (g) { return g.map(function (i) { return nodes[i]; }); });
    for (let pass = 0; pass < GROUP_SPREAD_PASSES; pass++) {
      const closest = new Map();
      for (let i = 0; i < N; i++) {
        for (let j = i + 1; j < N; j++) {
          const ci = comp[i], cj = comp[j];
          if (ci === cj) continue;
          const dx = nodes[j].x - nodes[i].x, dy = nodes[j].y - nodes[i].y;
          const d = Math.sqrt(dx * dx + dy * dy);
          const key = ci < cj ? ci + ':' + cj : cj + ':' + ci;
          const cur = closest.get(key);
          if (!cur || d < cur.d) closest.set(key, { d: d, a: ci, b: cj, dx: dx, dy: dy });
        }
      }
      const shift = Array.from({ length: c }, function () { return [0, 0]; });
      let moved = 0;
      closest.forEach(function (p) {
        if (p.d >= GROUP_SPREAD) return;
        if (p.d < 1e-6) { p.dx = 1; p.dy = 0; p.d = 1; }
        const push = (GROUP_SPREAD - p.d) * 0.25 / p.d;
        const wa = groups[p.b].length / (groups[p.a].length + groups[p.b].length), wb = 1 - wa;
        shift[p.a][0] -= p.dx * push * wa; shift[p.a][1] -= p.dy * push * wa;
        shift[p.b][0] += p.dx * push * wb; shift[p.b][1] += p.dy * push * wb;
        moved++;
      });
      if (!moved) break;
      members.forEach(function (ms, k) {
        let sx = shift[k][0], sy = shift[k][1];
        let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
        ms.forEach(function (n) { x0 = Math.min(x0, n.x); x1 = Math.max(x1, n.x); y0 = Math.min(y0, n.y); y1 = Math.max(y1, n.y); });
        sx = Math.max(FIT_MARGIN - x0, Math.min(CANVAS_W - FIT_MARGIN - x1, sx));
        sy = Math.max(FIT_MARGIN - y0, Math.min(CANVAS_H - FIT_MARGIN - y1, sy));
        ms.forEach(function (n) { n.x += sx; n.y += sy; });
      });
    }
  }
}


// ── Helpers ──

/** Classical MDS to 2-D from squared distances: double centring, then the two leading
 *  eigenvectors by power iteration (deterministic start, sign fixed). */
function mds2(D2) {
  const n = D2.length;
  const rm = D2.map(function (r) { return r.reduce(function (a, b) { return a + b; }, 0) / n; });
  const gm = rm.reduce(function (a, b) { return a + b; }, 0) / n;
  const B = D2.map(function (r, i) { return r.map(function (v, j) { return -0.5 * (v - rm[i] - rm[j] + gm); }); });
  const out = Array.from({ length: n }, function () { return [0, 0]; });
  for (let dim = 0; dim < 2; dim++) {
    let v = Array.from({ length: n }, function (_, i) { return 1 + i / n + (dim ? (i % 2) : 0); });
    let lambda = 0;
    for (let it = 0; it < 500; it++) {
      const w = B.map(function (r) { return r.reduce(function (a, x, j) { return a + x * v[j]; }, 0); });
      const norm = Math.sqrt(w.reduce(function (a, x) { return a + x * x; }, 0)) || 1;
      lambda = norm;
      v = w.map(function (x) { return x / norm; });
    }
    let big = 0;
    v.forEach(function (x) { if (Math.abs(x) > Math.abs(big)) big = x; });
    if (big < 0) v = v.map(function (x) { return -x; });
    const s = Math.sqrt(Math.max(0, lambda));
    v.forEach(function (x, i) { out[i][dim] = x * s; });
    // deflate
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) B[i][j] -= lambda * v[i] * v[j];
  }
  return out;
}

/** Metric stress minimisation (SMACOF, equal weights) of 2-D points `X` towards the
 *  distances `D`: each Guttman transform can only lower the stress. Starting from MDS
 *  it keeps the overall arrangement and pulls close pairs closer to their distance,
 *  which MDS (fitting the largest distances first) tends to blur. */
function stress(D, X, iterations = 2000) {
  const n = D.length;
  for (let it = 0; it < iterations; it++) {
    const Y = Array.from({ length: n }, function () { return [0, 0]; });
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) {
        if (i === j) continue;
        const e = Math.hypot(X[i][0] - X[j][0], X[i][1] - X[j][1]);
        const b = e > 1e-12 ? D[i][j] / e : 0;
        Y[i][0] += b * (X[i][0] - X[j][0]); Y[i][1] += b * (X[i][1] - X[j][1]);
      }
      Y[i][0] /= n; Y[i][1] /= n;
    }
    X = Y;
  }
  return X;
}

function pearson(a, b) {
  const n = a.length, ma = a.reduce(function (s, x) { return s + x; }, 0) / n, mb = b.reduce(function (s, x) { return s + x; }, 0) / n;
  let sab = 0, saa = 0, sbb = 0;
  for (let i = 0; i < n; i++) { sab += (a[i] - ma) * (b[i] - mb); saa += (a[i] - ma) ** 2; sbb += (b[i] - mb) ** 2; }
  return sab / Math.sqrt(saa * sbb || 1);
}

/** Mean pairwise similarity within a group (1 for a single chapter). */
function cohesion(sim, g) {
  if (g.length < 2) return 1;
  let t = 0;
  for (let a = 0; a < g.length; a++) for (let b = a + 1; b < g.length; b++) t += sim[g[a]][g[b]];
  return t / (g.length * (g.length - 1) / 2);
}

/** Balanced partition: every chapter in exactly one of `nGroups` groups of ⌊n/g⌋ or
 *  ⌈n/g⌉ members, maximising the total within-group similarity. Pairwise-swap local
 *  search from `restarts` seeded random starts, keeping the best; a swap's gain is
 *  read off G[v][x], the summed similarity of v to the members of group x. Groups are
 *  returned strongest first (mean similarity), members in index order. */
function balancedGroups(sim, nGroups, seed = 1, restarts = 30) {
  const n = sim.length;
  const g = Math.max(1, Math.min(n, Math.round(nGroups)));
  const rnd = mulberry32(seed);
  let best = null, bestScore = -Infinity;
  for (let r = 0; r < restarts; r++) {
    const lab = Array.from({ length: n }, function (_, i) { return i % g; });
    for (let i = n - 1; i > 0; i--) {
      const j = Math.floor(rnd() * (i + 1));
      const t = lab[i]; lab[i] = lab[j]; lab[j] = t;
    }
    const G = Array.from({ length: n }, function () { return new Float64Array(g); });
    for (let v = 0; v < n; v++) for (let u = 0; u < n; u++) if (u !== v) G[v][lab[u]] += sim[v][u];
    let improved = true;
    while (improved) {
      improved = false;
      for (let i = 0; i < n; i++) {
        for (let j = i + 1; j < n; j++) {
          const A = lab[i], B = lab[j];
          if (A === B) continue;
          const gain = G[i][B] - G[i][A] + G[j][A] - G[j][B] - 2 * sim[i][j];
          if (gain <= 1e-12) continue;
          for (let v = 0; v < n; v++) {
            if (v !== i) { G[v][A] -= sim[v][i]; G[v][B] += sim[v][i]; }
            if (v !== j) { G[v][B] -= sim[v][j]; G[v][A] += sim[v][j]; }
          }
          lab[i] = B; lab[j] = A;
          improved = true;
        }
      }
    }
    let score = 0;
    for (let v = 0; v < n; v++) score += G[v][lab[v]];
    if (score > bestScore + 1e-9) { bestScore = score; best = lab.slice(); }
  }
  const groups = Array.from({ length: g }, function () { return []; });
  best.forEach(function (x, i) { groups[x].push(i); });
  return groups.map(function (m) { return [cohesion(sim, m), m]; })
    .sort(function (a, b) { return b[0] - a[0] || a[1][0] - b[1][0]; })
    .map(function (x) { return x[1]; });
}
