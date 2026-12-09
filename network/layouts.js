// Precomputes the playground's layout (11 groups), so the page does not run the engine: public/sims/ → src/engine.js → public/layouts.json. The engine is seeded, so
// this gives exactly what the browser would compute live.
//     node layouts.js        (npm run layouts)
import fs from 'node:fs';
import * as d3 from 'd3-force';
import { computeNetwork } from './src/engine.js';

const GROUPS = [11];
const sim = JSON.parse(fs.readFileSync('public/sims/gte-base-en-v1-5-512.json', 'utf8'));
const out = {};
for (const k of GROUPS) {
  const { canvas, groups, positions, fidelity } = computeNetwork(sim, d3, { groups: k });
  out[k] = { canvas, groups, positions };
  console.log(`${k} groups: fidelity ${fidelity}`);
}
fs.writeFileSync('public/layouts.json', JSON.stringify(out));
// Titles are hand-written in public/labels.json; list the groups that have none yet.
const chapters = JSON.parse(fs.readFileSync('public/chapters.json', 'utf8'));
const titled = new Set(JSON.parse(fs.readFileSync('public/labels.json', 'utf8')).titles.map(t => t.members.join('|')));
for (const k of GROUPS) for (const g of out[k].groups) {
  const key = g.members.map(i => chapters[i].slug).sort();
  if (!titled.has(key.join('|'))) console.warn(`no title (${k} groups): ${key.join(', ')}`);
}
console.log(`-> public/layouts.json (${GROUPS.join(', ')} groups)`);
