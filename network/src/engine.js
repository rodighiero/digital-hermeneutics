/*
 * Network engine shared by the browser (src/main.js) and Node (layout.cjs → build.py).
 * Adapted from rodighiero/scripts/layout-network.js.
 *
 * The chapters are split into equal-size groups that maximise within-group similarity
 * (balancedGroups); the links follow the groups (linksFromGroups); d3-force lays them
 * out from a seeded scatter, and the settled cloud is fitted to the canvas with a
 * uniform margin. The same similarity matrix and params always give the same picture.
 */

// d3-force is passed in by the caller (npm package in the browser, vendored copy in Node).
let d3 = null;
let random = Math.random;   // reseeded per call

// ── Layout constants ──
const NODE_RADIUS = 3;
// Collide radius = NODE_RADIUS + NODE_SPACING. Labels render only on hover (one
// at a time, plus a selection's neighbors), so this spacing governs marker and
// click separation, not label legibility.
//
// It has to stay below the rest lengths forceLink asks for, or it becomes the
// binding constraint and the arrangement stops meaning anything. At 18 it was:
// 67 equal disks of radius 21, pressed into one gravity well, jam the way hard
// spheres always do — into hexagonal close packing. Every node then sat 59px
// from its neighbours (measured hexagonal order 0.99 out of 1) and every edge
// was drawn at that one length, so a linked pair looked exactly like an
// unlinked one: a crystal with the graph written on top of it. At 10 the
// collide radius is 13, under the 10–48 band the link force works in, so
// charge and link set the spacing instead and the packing comes out amorphous
// (order ~0.1) with the knots visibly tighter than the gaps between them.
const NODE_SPACING = 10;
// Node–edge clearance. A marker is filled with the page background and drawn
// over the link layer, so a node resting on an edge knocks that line out on
// both sides — which is exactly what a junction looks like, and the node then
// reads as connected to two publications it has no edge to. So no marker may
// come within EDGE_CLEARANCE of a segment it does not end: the marker itself
// plus its hover ring (NODE_RADIUS + 2), plus room to read as clear of it.
// The clearance is held twice — as a force during the simulation, which lets
// the arrangement settle around it, and as a deterministic pass afterwards,
// which guarantees it (see below: the pass runs after the fit, since a uniform
// scale under 1 shrinks every gap the force had won).
const EDGE_CLEARANCE = NODE_RADIUS + 6;
const EDGE_CLEAR_STRENGTH = 0.4;   // share of the shortfall applied per tick
const EDGE_CLEAR_PASSES = 60;      // cap on the sweeps that finish the job
// Overshoot of each repair, in px: a sweep that moves a node to exactly the
// clearance leaves it on the boundary, where float noise re-reports it as an
// incidence and the sweeps trade it back and forth until the cap. A hair past
// converges instead, and survives the 2-decimal rounding of the output.
const EDGE_CLEAR_EPSILON = 0.05;
// Edge crossings. Two edges that cross read as a junction — the same misreading
// EDGE_CLEARANCE exists to stop when a node comes to rest on a stranger's line —
// but unlike the clearance there is nothing to repair locally: uncrossing two
// edges means walking whole components past each other, which no nudge can do
// without wrecking the arrangement it moves through. So crossings are handled by
// selection instead of repair. The scatter is random and every bake is therefore
// an independent sample, so the layout is baked up to this many times and the
// cleanest sample kept; the loop stops early the moment one comes out perfect.
// This is a check, not a guarantee: a graph that genuinely cannot be drawn flat
// reports what is left rather than being distorted until it looks flat.
const LAYOUT_ATTEMPTS = 12;
// Floor on centre-to-centre distance in those sweeps: nudging a node off an
// edge must not park it on another node. Far below the simulation's collide
// radius (NODE_RADIUS + NODE_SPACING) — this is the marker-overlap floor, not
// the spacing that shapes the cloud.
const MIN_NODE_GAP = 2 * NODE_RADIUS + 4;
// Gap between islands. Two nodes of *different* groups keep at least this far apart
// while the simulation runs, so a group reads as its own island rather than one knot
// in an even field; nodes of the same group only answer to collide and link, so a
// group's own shape is untouched.
const GROUP_GAP = 90;
const GROUP_GAP_STRENGTH = 0.3;   // share of the shortfall applied per tick
// Then, once the cloud is fitted, whole islands are slid apart as rigid pieces until
// the closest dots of two groups are GROUP_SPREAD apart, or the stage runs out of
// room. A deliberate, cartographic step rather than part of the measurement: a
// rigid move keeps every edge length and every shape the similarity produced, and
// only redistributes the empty space between islands, which carries no meaning.
// The smaller of two groups moves more, so the large clusters hold their place.
const GROUP_SPREAD = 80;
const GROUP_SPREAD_PASSES = 300;
const CHARGE_STRENGTH = -280;
// Pull toward the shared centre. Strong enough to hold the groups together and weak
// enough that a link can still win locally and
// draw its pair closer than the crowd. At 0.9 it won everywhere: the cloud was
// pressed until collide jammed it (see NODE_SPACING), and lowering the collide
// radius alone only traded the crystal for an evenly spread blob, since edge
// length stayed pinned to the spacing. At 0.45 edge lengths spread with
// similarity while the outermost node still sits about 1.3× the median radius
// from the centre, so no node is exiled to a perimeter halo.
const GRAVITY = 0.45;
const LAYOUT_TICKS = 1400;
// Link-distance shaping (forceLink): distance = LINK_DIST_BASE + (1−sim)*LINK_DIST_SPAN.
const LINK_DIST_BASE = 10;
const LINK_DIST_SPAN = 38;
const CHARGE_DISTANCE_MAX = 520;
// Bridges between groups: rest length past GROUP_GAP, low strength.
const BRIDGE_DIST = GROUP_GAP + 20;
const BRIDGE_STRENGTH = 0.05;
// Canonical square stage the layout is baked into.
const CANVAS_W = 564;
const CANVAS_H = 564;
// Uniform margin kept clear on every side when the settled layout is
// normalized to fit the canvas.
const FIT_MARGIN = 40;

function mulberry32(a) {
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/**
 * Lay out the chapters. `sim` is the similarity matrix; `params` = {groups = 8,
 * group_seed = 1, seed = 7}; `d3lib` provides forceSimulation & co.
 * Returns {clearance, crossings, attempts, canvas, params, groups, positions, links}.
 */
export function computeNetwork(sim, d3lib, params = {}) {
  d3 = d3lib;
  const P = { groups: 8, group_seed: 1, seed: 7, ...params };
  random = mulberry32(P.seed);
  const N = sim.length;
  // The groups come first (equal sizes, see balancedGroups); the visible links follow
  // them (see linksFromGroups) and `bridge` marks a link between two groups.
  const groups = balancedGroups(sim, P.groups, P.group_seed);
  const links = linksFromGroups(sim, groups);
  const comp = new Array(N);
  groups.forEach(function (g, k) { g.forEach(function (i) { comp[i] = k; }); });
  const c = groups.length;
  const cx0 = CANVAS_W / 2, cy0 = CANVAS_H * 0.45;
  // What the simulation pulls: every pair inside a group (so each group settles as one
  // island) plus the bridges, which only orient two islands towards each other.
  const simPairs = [];
  groups.forEach(function (g) {
    for (let a = 0; a < g.length; a++)
      for (let b = a + 1; b < g.length; b++) simPairs.push({ source: g[a], target: g[b] });
  });
  links.forEach(function (l) { if (l.bridge) simPairs.push({ source: l.source, target: l.target, bridge: true }); });

  // ── Node–edge incidences ──
  // Walk every (node, edge) pair where the node is not one of the edge's two
  // ends and lies closer to it than EDGE_CLEARANCE, calling `visit` with the
  // unit vector pointing off the segment and the shortfall to make up. Returns
  // the count, so the same walk both measures and repairs. Reads the array it
  // is handed, live, which is what lets the repair pass re-check its own work.
  function edgeIncidences(nodes, visit) {
    let count = 0;
    for (let k = 0; k < links.length; k++) {
      const si = links[k].source, ti = links[k].target;
      const a = nodes[si], b = nodes[ti];
      const dx = b.x - a.x, dy = b.y - a.y;
      const len2 = dx * dx + dy * dy;
      if (len2 < 1e-9) continue;               // degenerate segment: nothing to clear
      for (let i = 0; i < N; i++) {
        if (i === si || i === ti) continue;
        const n = nodes[i];
        const t = ((n.x - a.x) * dx + (n.y - a.y) * dy) / len2;
        if (t < 0 || t > 1) continue;          // off the end: collide governs there
        let ox = n.x - (a.x + t * dx), oy = n.y - (a.y + t * dy);
        let d = Math.sqrt(ox * ox + oy * oy);
        if (d >= EDGE_CLEARANCE) continue;
        if (d < 1e-6) {                        // exactly on the line: take its normal,
          const len = Math.sqrt(len2);         // so the direction is not float noise
          ox = -dy / len; oy = dx / len;
        } else { ox /= d; oy /= d; }
        count++;
        if (visit) visit(n, a, b, ox, oy, EDGE_CLEARANCE - d, t);
      }
    }
    return count;
  }

  // The force half: push the node off the line, and let the segment yield half
  // as much, split between its ends by where along it the node sits — so a long
  // edge bows away rather than the node alone having to find room.
  function makeEdgeClearForce(nodes) {
    return function forceEdgeClear(alpha) {
      const k = EDGE_CLEAR_STRENGTH * alpha;
      edgeIncidences(nodes, function (n, a, b, ox, oy, short, t) {
        const f = short * k;
        n.vx += ox * f; n.vy += oy * f;
        a.vx -= ox * f * 0.5 * (1 - t); a.vy -= oy * f * 0.5 * (1 - t);
        b.vx -= ox * f * 0.5 * t;       b.vy -= oy * f * 0.5 * t;
      });
    };
  }

  // Keeps islands apart (see GROUP_GAP): both nodes of a too-close pair from
  // different groups give way equally.
  const groupSize = groups.map(function (g) { return g.length; });
  function makeGroupGapForce(nodes) {
    return function forceGroupGap(alpha) {
      const k = GROUP_GAP_STRENGTH * alpha;
      for (let i = 0; i < N; i++) {
        for (let j = i + 1; j < N; j++) {
          if (comp[i] === comp[j]) continue;
          const p = nodes[i], q = nodes[j];
          const dx = q.x - p.x, dy = q.y - p.y;
          const d = Math.sqrt(dx * dx + dy * dy);
          if (d >= GROUP_GAP || d < 1e-6) continue;
          const f = (GROUP_GAP - d) / d * k * 0.5;
          p.vx -= dx * f; p.vy -= dy * f;
          q.vx += dx * f; q.vy += dy * f;
        }
      }
    };
  }

  // Rigid spreading of whole groups (see GROUP_SPREAD), on the fitted canvas.
  function spreadGroups(nodes) {
    const members = groups.map(function (g) { return g.map(function (i) { return nodes[i]; }); });
    for (let pass = 0; pass < GROUP_SPREAD_PASSES; pass++) {
      // The closest pair of dots between every two groups.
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
        if (p.d < 1e-6) { p.dx = 1; p.dy = 0; p.d = 1; }   // coincident: split along x
        const push = (GROUP_SPREAD - p.d) * 0.25 / p.d;
        const wa = groupSize[p.b] / (groupSize[p.a] + groupSize[p.b]);
        const wb = 1 - wa;
        shift[p.a][0] -= p.dx * push * wa; shift[p.a][1] -= p.dy * push * wa;
        shift[p.b][0] += p.dx * push * wb; shift[p.b][1] += p.dy * push * wb;
        moved++;
      });
      if (!moved) break;
      members.forEach(function (ms, k) {
        let sx = shift[k][0], sy = shift[k][1];
        // Keep the whole piece inside the margin box: clamp the shift, not the dots.
        let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
        ms.forEach(function (n) {
          x0 = Math.min(x0, n.x); x1 = Math.max(x1, n.x);
          y0 = Math.min(y0, n.y); y1 = Math.max(y1, n.y);
        });
        sx = Math.max(FIT_MARGIN - x0, Math.min(CANVAS_W - FIT_MARGIN - x1, sx));
        sy = Math.max(FIT_MARGIN - y0, Math.min(CANVAS_H - FIT_MARGIN - y1, sy));
        ms.forEach(function (n) { n.x += sx; n.y += sy; });
      });
    }
  }

  // ── Edge crossings ──
  // Two edges sharing an endpoint meet at a node and are not counted; any other
  // pair that intersects is a crossing. Orientation tests only — the crossing
  // point is never needed, just whether each segment separates the other's ends.
  function orient(px, py, qx, qy, rx, ry) {
    const v = (qy - py) * (rx - qx) - (qx - px) * (ry - qy);
    return Math.abs(v) < 1e-9 ? 0 : (v > 0 ? 1 : 2);
  }
  function countCrossings(nodes) {
    let n = 0;
    for (let i = 0; i < links.length; i++) {
      const ai = links[i].source, bi = links[i].target;
      const a = nodes[ai], b = nodes[bi];
      for (let j = i + 1; j < links.length; j++) {
        const ci = links[j].source, di = links[j].target;
        if (ci === ai || ci === bi || di === ai || di === bi) continue;
        const c = nodes[ci], d = nodes[di];
        if (orient(a.x, a.y, b.x, b.y, c.x, c.y) !== orient(a.x, a.y, b.x, b.y, d.x, d.y) &&
            orient(c.x, c.y, d.x, d.y, a.x, a.y) !== orient(c.x, c.y, d.x, d.y, b.x, b.y)) n++;
      }
    }
    return n;
  }

  // ── One bake: scatter, settle, fit, clear ──
  // Everything above this point is a function of the input alone — the groups and
  // the links — so it is computed once and shared. What
  // follows depends on the random scatter and is therefore a sample, which is
  // what makes drawing several and keeping the cleanest (see LAYOUT_ATTEMPTS)
  // meaningful rather than superstitious.
  function bake() {
    // The starting scatter, against the canonical canvas.
    const nodes = Array.from({ length: N }, function (_, i) {
      const n = { i: i };
      n.x = CANVAS_W / 2 + (random() - 0.5) * Math.min(CANVAS_W, CANVAS_H) * 0.6;
      n.y = CANVAS_H / 2 + (random() - 0.5) * Math.min(CANVAS_W, CANVAS_H) * 0.6;
      n.vx = 0; n.vy = 0;
      return n;
    });

    // forceLink mutates link.source/target into node refs — give it a copy so the
    // emitted `links` keep their integer indices. A fresh copy per bake, since the
    // previous one now holds the previous bake's node objects.
    const simLinks = simPairs.map(function (l) {
      return { source: l.source, target: l.target, value: sim[l.source][l.target], bridge: !!l.bridge };
    });

    // A bridge only orients two islands towards each other: long and weak, so it
    // never fights the gap that keeps them apart (see BRIDGE_*).
    const simulation = d3.forceSimulation(nodes)
      .alphaDecay(0.005)
      .force('link', d3.forceLink(simLinks).id(function (d) { return d.i; })
        .distance(function (d) {
          return d.bridge ? BRIDGE_DIST + (1 - d.value) * LINK_DIST_SPAN
                          : LINK_DIST_BASE + (1 - d.value) * LINK_DIST_SPAN;
        })
        .strength(function (d) { return d.bridge ? BRIDGE_STRENGTH : 0.5 + d.value * 0.5; }))
      .force('charge', d3.forceManyBody().strength(CHARGE_STRENGTH).distanceMax(CHARGE_DISTANCE_MAX))
      .force('x', d3.forceX(cx0).strength(GRAVITY))
      .force('y', d3.forceY(cy0).strength(GRAVITY))
      .force('collide', d3.forceCollide().radius(NODE_RADIUS + NODE_SPACING))
      .force('edgeClear', makeEdgeClearForce(nodes))
      .force('groupGap', makeGroupGapForce(nodes))
      .stop();
    for (let i = 0; i < LAYOUT_TICKS; i++) simulation.tick();

    // Normalize the settled cloud to fit the canvas with a uniform margin, so
    // every starting scatter yields a balanced, non-overflowing layout. Uniform
    // scale preserves the shape; the translation centers it.
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    nodes.forEach(function (n) {
      if (n.x < minX) minX = n.x;
      if (n.x > maxX) maxX = n.x;
      if (n.y < minY) minY = n.y;
      if (n.y > maxY) maxY = n.y;
    });
    const spanX = Math.max(1, maxX - minX);
    const spanY = Math.max(1, maxY - minY);
    const fit = Math.min((CANVAS_W - 2 * FIT_MARGIN) / spanX, (CANVAS_H - 2 * FIT_MARGIN) / spanY);
    const tx = (CANVAS_W - spanX * fit) / 2 - minX * fit;
    const ty = (CANVAS_H - spanY * fit) / 2 - minY * fit;
    nodes.forEach(function (n) { n.x = n.x * fit + tx; n.y = n.y * fit + ty; });
    spreadGroups(nodes);

    // ── Node–edge clearance, guaranteed ──
    // The force above shapes the arrangement around the clearance while the
    // simulation is warm, but it is one force among several, it fades with alpha,
    // and the fit just applied rescales every gap it won (a uniform scale under 1
    // shrinks the distance to a line as surely as the distance between markers).
    // So the invariant is established here, in the units the page will draw:
    // sweep the incidences, move each offender straight out to the clearance,
    // keep it inside the margin box and off its neighbours, then measure again —
    // a nudge can create the next incidence, which is why this iterates instead
    // of sweeping once. A node in a pocket too dense to free is left where it is
    // and counted, rather than the map being distorted to satisfy a constant.
    const clearAtSettle = edgeIncidences(nodes, null);
    let clearPasses = 0;
    for (; clearPasses < EDGE_CLEAR_PASSES; clearPasses++) {
      let moved = 0;
      edgeIncidences(nodes, function (n, a, b, ox, oy, short) {
        const step = short + EDGE_CLEAR_EPSILON;
        n.x += ox * step; n.y += oy * step;
        moved++;
      });
      if (!moved) break;
      nodes.forEach(function (n) {
        n.x = Math.max(FIT_MARGIN, Math.min(CANVAS_W - FIT_MARGIN, n.x));
        n.y = Math.max(FIT_MARGIN, Math.min(CANVAS_H - FIT_MARGIN, n.y));
      });
      for (let i = 0; i < N; i++) {          // one relaxation sweep at the
        for (let j = i + 1; j < N; j++) {    // marker-overlap floor
          const p = nodes[i], q = nodes[j];
          let dx = q.x - p.x, dy = q.y - p.y;
          let d = Math.sqrt(dx * dx + dy * dy);
          if (d >= MIN_NODE_GAP) continue;
          if (d < 1e-6) { dx = 1; dy = 0; d = 1; }   // coincident: split along x
          const push = (MIN_NODE_GAP - d) / d / 2;
          p.x -= dx * push; p.y -= dy * push;
          q.x += dx * push; q.y += dy * push;
        }
      }
    }
    const clearRemaining = edgeIncidences(nodes, null);

    return {
      nodes: nodes,
      clearance: { atSettle: clearAtSettle, remaining: clearRemaining, passes: clearPasses },
      crossings: countCrossings(nodes),
    };
  }

  // ── Pick the cleanest bake ──
  // Ranked lexicographically: residual node-on-edge incidences first — a marker
  // printed on a line it does not end is the worse misreading of the two, and
  // the one the clearance pass was supposed to have settled — then crossings.
  // Clean on both ends the search: there is nothing a further sample could
  // improve, and the bakes are independent, so an early one is as good as a
  // late one.
  let best = null;
  let attempts = 0;
  for (; attempts < LAYOUT_ATTEMPTS; attempts++) {
    const cand = bake();
    if (!best ||
        cand.clearance.remaining < best.clearance.remaining ||
        (cand.clearance.remaining === best.clearance.remaining &&
         cand.crossings < best.crossings)) best = cand;
    if (best.clearance.remaining === 0 && best.crossings === 0) break;
  }
  const nodes = best.nodes;

  const positions = nodes.map(function (n) {
    return [Math.round(n.x * 100) / 100, Math.round(n.y * 100) / 100];
  });

  return {
    clearance: best.clearance,
    /* `crossings` is reported, never repaired — see LAYOUT_ATTEMPTS. */
    crossings: best.crossings,
    attempts: Math.min(attempts + 1, LAYOUT_ATTEMPTS),
    canvas: { w: CANVAS_W, h: CANVAS_H },
    params: P,
    /* The groups, strongest first, each with its mean similarity. */
    groups: groups.map(function (g) { return { members: g, cohesion: cohesion(sim, g) }; }),
    positions: positions,
    links: links,
  };
}


// ── Groups and the links derived from them ──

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

/** Links that follow the groups: inside each group its maximum spanning tree on
 *  similarity; between groups, one bridge per group to the group it is most similar
 *  to on average, drawn between the most similar pair across the two (deduplicated). */
function linksFromGroups(sim, groups) {
  const links = [];
  groups.forEach(function (g) {
    const tree = [g[0]], rest = g.slice(1);
    while (rest.length) {
      let bv = -Infinity, ba = -1, bk = -1;
      tree.forEach(function (a) {
        rest.forEach(function (b, k) { if (sim[a][b] > bv) { bv = sim[a][b]; ba = a; bk = k; } });
      });
      links.push({ source: ba, target: rest[bk] });
      tree.push(rest[bk]);
      rest.splice(bk, 1);
    }
  });
  const seen = new Set();
  groups.forEach(function (gx, x) {
    let by = -1, bm = -Infinity;
    groups.forEach(function (gy, y) {
      if (y === x) return;
      let t = 0;
      gx.forEach(function (i) { gy.forEach(function (j) { t += sim[i][j]; }); });
      if (t / (gx.length * gy.length) > bm) { bm = t / (gx.length * gy.length); by = y; }
    });
    if (by === -1) return;
    const key = x < by ? x + ':' + by : by + ':' + x;
    if (seen.has(key)) return;
    seen.add(key);
    let bv = -Infinity, pair = null;
    gx.forEach(function (i) { groups[by].forEach(function (j) { if (sim[i][j] > bv) { bv = sim[i][j]; pair = [i, j]; } }); });
    links.push({ source: pair[0], target: pair[1], bridge: true });
  });
  return links;
}
