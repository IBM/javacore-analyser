# Copyright IBM Corp. 2026
# SPDX-License-Identifier: Apache-2.0

import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which('node'), 'Node.js is required to execute the report JavaScript')
class TestReportSearch(unittest.TestCase):
    def test_literal_queries_expand_matching_content(self):
        script = r'''
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(process.argv[1], 'utf8');
const cases = [
  ['(0x207)', 'worker(0x207)', true],
  ['worker(0x207)', 'worker(0x207)', true],
  ['WORKER(0X207)', 'worker(0x207)', true],
  ['(', 'worker(0x207)', true],
  ['[', 'worker [code]', true],
  ['C:\\work', 'C:\\work', true],
  ['worker+', 'worker', false],
  ['.', 'worker', false],
  ['absent', 'worker', false],
  ['Worker', 'worker', true],
];
for (const [query, text, matches] of cases) {
  const classes = new Set();
  const target = {
    nodeType: 1, nodeName: 'DIV', textContent: text, childNodes: [],
    classList: {contains: name => classes.has(name), add: name => classes.add(name)},
    getAttribute: name => name === 'style' ? 'display:none' : null,
    style: {display: 'none'},
  };
  const handlers = new Map();
  let highlighted;
  const context = vm.createContext({
    console: {log() {}},
    document: {getElementById: id => id === 'doc_body' ? target : {value: query}},
    $: selector => {
      if (typeof selector === 'function') return selector();
      const selection = {
        on: (event, callback) => {handlers.set(`${selector}:${event}`, callback); return selection;},
        add: () => selection,
        text() {},
        unmark: options => options.done(),
        mark: (term, options) => {highlighted = term; options.done();},
        find: () => ({length: 0}),
      };
      return selection;
    },
  });
  vm.runInContext(source, context);
  handlers.get("button[data-search='search']:click")();
  assert.equal(classes.has('show-all'), matches, `expansion for ${JSON.stringify(query)}`);
  assert.equal(target.style.display, matches ? '' : 'none', `visibility for ${JSON.stringify(query)}`);
  assert.equal(highlighted, query, 'the original literal query reaches the highlighter');
}
'''
        source = Path('src/javacore_analyser/data/jquery/search.js')
        result = subprocess.run(['node', '-e', script, str(source)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
