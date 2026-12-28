#
# Copyright IBM Corp. 2026
# SPDX-License-Identifier: Apache-2.0
#

import unittest
from pathlib import Path

from lxml import etree


class TestReportSectionDefaults(unittest.TestCase):
    def test_single_input_type_opens_its_section(self):
        sections = Path(__file__).resolve().parents[1] / "src/javacore_analyser/data/xml/sections"
        stylesheet = etree.XML(f'''<xsl:stylesheet version="1.0"
            xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
            <xsl:include href="{(sections / 'http_calls.xsl').as_uri()}"/>
            <xsl:include href="{(sections / 'system_resources.xsl').as_uri()}"/>
            <xsl:variable name="javacore_count" select="0"/>
            <xsl:variable name="use_ml" select="'false'"/>
            <xsl:template match="index">
                <html><xsl:call-template name="http_calls"/>
                <xsl:call-template name="system_resources"/></html>
            </xsl:template>
        </xsl:stylesheet>''')
        transform = etree.XSLT(stylesheet)
        for types in [(), ("har",), ("verbosegc",), ("javacores",),
                      ("har", "verbosegc"), ("har", "javacores"),
                      ("verbosegc", "javacores"), ("har", "verbosegc", "javacores")]:
            for plugins in (False, True):
                with self.subTest(types=types, plugins=plugins):
                    source = etree.XML("<index><doc><data_types/><har_files/></doc></index>")
                    for data_type in types:
                        etree.SubElement(source.find("doc/data_types"), "type").text = data_type
                    if plugins:
                        etree.SubElement(source.find("doc"), "plugins")
                    report = transform(source)
                    for section, sole_type in [("http_calls", "har"), ("systemresources", "verbosegc")]:
                        element = report.xpath(f"//*[@id='{section}']")[0]
                        self.assertEqual(element.get("style", ""),
                                         "" if types == (sole_type,) and not plugins else "display:none;")
