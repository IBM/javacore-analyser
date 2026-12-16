# Copyright IBM Corp. 2026
# SPDX-License-Identifier: Apache-2.0

import unittest
from pathlib import Path
from unittest.mock import patch
from xml.dom.minidom import Document

from lxml import etree

from javacore_analyser.code_snapshot_collection import CodeSnapshotCollection
from javacore_analyser.java_thread import Thread
from javacore_analyser.properties import Properties
from javacore_analyser.thread_snapshot import ThreadSnapshot


class TestAllCodeLinks(unittest.TestCase):
    def test_only_threads_with_generated_pages_are_linked(self):
        stylesheet = Path('src/javacore_analyser/data/xml/sections/all_code.xsl').resolve().as_uri()
        transform = etree.XSLT(etree.XML(f'''
            <xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
              <xsl:include href="{stylesheet}"/>
              <xsl:variable name="javacore_count" select="2"/>
              <xsl:template match="/"><xsl:call-template name="all_code"/></xsl:template>
            </xsl:stylesheet>'''.encode()))
        for cpu, current, skip, linked in [
            (0, False, True, False),
            (-1, False, True, False),
            (1, False, True, True),
            (0, True, True, True),
            (0, False, False, True),
        ]:
            with self.subTest(cpu=cpu, current=current, skip=skip):
                thread = Thread()
                thread.name = 'worker'
                thread.id = '0x63'
                thread.total_cpu = cpu
                snapshot = ThreadSnapshot()
                snapshot.thread = thread
                snapshot.is_current_thread = current
                thread.thread_snapshots.append(snapshot)
                collection = CodeSnapshotCollection()
                collection.thread_snapshots.append(snapshot)
                doc = Document()
                root = doc.createElement('doc')
                doc.appendChild(root)
                code = doc.createElement('CodeSnapshotCollection')
                root.appendChild(code)
                all_code = doc.createElement('all_snapshot_collection')
                code.appendChild(all_code)
                with patch.object(Properties, 'skip_boring', return_value=skip):
                    all_code.appendChild(collection.get_xml(doc))
                rendered = transform(etree.fromstring(doc.toxml().encode()))
                cell = rendered.xpath('//table[@id="allCodeTable"]/tbody/tr/td[last()]')[0]
                self.assertIn(thread.id, ''.join(cell.itertext()))
                anchors = cell.xpath('a')
                self.assertEqual(len(anchors), int(linked))
                if linked:
                    self.assertEqual(anchors[0].get('href'), f'threads/thread_{thread.get_hash()}.html')
                    self.assertEqual(anchors[0].get('title'), thread.name)
