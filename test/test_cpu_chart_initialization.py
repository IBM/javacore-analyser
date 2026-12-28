# Copyright IBM Corp. 2026
# SPDX-License-Identifier: Apache-2.0

import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which('node'), 'Node.js is required to execute the report JavaScript')
class TestCpuChartInitialization(unittest.TestCase):
    def test_missing_inputs_do_not_abort_later_initialization(self):
        script = r'''
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(process.argv[1], 'utf8');
const row = {cells: [{}, {textContent: '2026-12-16T12:00:00'}, {textContent: '25'}]};
for (const [canvas, table, expected] of [
  [null, null, 0],
  [{}, null, 0],
  [null, {rows: [{}, row]}, 0],
  [{}, {rows: [{}]}, 0],
  [{}, {rows: [{}, row]}, 1],
]) {
  const charts = [];
  const context = vm.createContext({
    $: () => {},
    document: {getElementById: id => id === 'myChartCPUUsage' ? canvas : table},
    Chart: function(canvas, config) { charts.push(config); },
  });
  vm.runInContext(source, context);
  vm.runInContext('createChartResetButton = function() {}; loadChartCPUUsage(); laterRan = true;', context);
  assert.equal(context.laterRan, true);
  assert.equal(charts.length, expected);
  if (expected) {
    assert.equal(charts[0].data.datasets[0].data[0], 25);
    assert.equal(charts[0].data.datasets[1].data[0], 100);
    assert.equal(charts[0].data.labels[0], new Date('2026-12-16T12:00:00').valueOf());
  }
}
'''
        source = Path('src/javacore_analyser/data/jquery/wait2scripts.js')
        result = subprocess.run(['node', '-e', script, str(source)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
