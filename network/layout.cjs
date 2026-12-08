#!/usr/bin/env node
/* Node entry point for build.py: JSON on stdin → src/engine.js → JSON on stdout.
 * The engine is an ES module shared with the browser; Node ≥ 22 can require() it. */
'use strict';
const path = require('path');
const d3 = require(path.resolve(__dirname, 'vendor', 'd3.v7.min.cjs'));
const { computeNetwork } = require('./src/engine.js');

let buf = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', function (c) { buf += c; });
process.stdin.on('end', function () {
  try {
    const data = JSON.parse(buf);
    const seed = data.seed == null ? undefined : data.seed;
    process.stdout.write(JSON.stringify(computeNetwork(data, d3, { seed: seed })));
  } catch (err) {
    process.stderr.write(String(err && err.stack || err) + '\n');
    process.exit(1);
  }
});
