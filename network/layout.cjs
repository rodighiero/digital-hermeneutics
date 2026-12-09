#!/usr/bin/env node
/* Node entry point for build.py: {similarity, params} as JSON on stdin → src/engine.js →
 * the layout as JSON on stdout (exit 1 with the error on stderr on failure).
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
    process.stdout.write(JSON.stringify(computeNetwork(data.similarity, d3, data.params)));
  } catch (err) {
    process.stderr.write(String(err && err.stack || err) + '\n');
    process.exit(1);
  }
});
