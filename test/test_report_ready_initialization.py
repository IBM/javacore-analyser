# Copyright IBM Corp. 2026
# SPDX-License-Identifier: Apache-2.0

import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which('node'), 'Node.js is required to execute the report JavaScript')
class TestReportReadyInitialization(unittest.TestCase):
    def test_ready_callbacks_work_without_jquery_ui(self):
        script = r'''
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const callbacks = [];
const sortedTables = [];
const context = vm.createContext({
  document: {},
  $: target => {
    if (typeof target === 'function') {
      callbacks.push(target);
      return;
    }
    // Generated reports provide tablesorter, but do not load jQuery UI.
    return {tablesorter: options => sortedTables.push({target, options})};
  },
});
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), context);
for (const callback of callbacks) callback();
assert.equal(sortedTables.length, 1);
assert.equal(sortedTables[0].target, '#all_threads_table_thread_xsl');
assert.equal(sortedTables[0].options.theme, 'blue');
'''
        source = Path('src/javacore_analyser/data/jquery/wait2scripts.js')
        result = subprocess.run(['node', '-e', script, str(source)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
