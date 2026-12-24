#
# Copyright IBM Corp. 2024 - 2026
# SPDX-License-Identifier: Apache-2.0
#
import unittest

from javacore_analyser.har_file import HarFile, HttpCall
from xml.dom.minidom import Element, parseString


class TestHarFile(unittest.TestCase):

    def setUp(self):
        self.path = "test/data/javacores/jazz.net_Archive [25-01-03 11-07-56].har"
        self.doc = parseString('''<?xml version="1.0" encoding="UTF-8" ?>
                        <?xml-stylesheet type="text/xsl" href="data/report.xsl"?><doc/>''')
        self.har_file = HarFile(self.path)

    def test_har_path(self):
        self.assertEqual(self.har_file.path, self.path, "Invalid HAR path")

    def test_duration_includes_tls_only_once(self):
        entry = self.har_file.har.pages[0].entries[0]
        entry.timings.update(blocked=-1, dns=5, connect=60, send=5, wait=20, receive=10, ssl=40)
        node = HttpCall(entry).get_xml(self.doc)
        self.assertEqual(node.getAttribute("duration"), "100")
        self.assertEqual(node.getAttribute("timing_connect"), "60")
        self.assertEqual(node.getAttribute("timing_ssl"), "40")

    def test_get_xml(self):
        element = self.har_file.get_xml(self.doc)
        self.assertTrue(element, "HAR file XML is None")
        self.assertEqual(element.__class__, Element, "Wrong DOM object returned")
        self.assertEqual(element.tagName, "har_file", "Wrong root element name")
        self.assertEqual(len(element.childNodes), 55, "Incorrect number of HTTP calls")
        http_call_node = element.childNodes[0]
        self.assertEqual(http_call_node.tagName, "http_call", "Invalid XML structure")
        self.assertEqual(http_call_node.attributes["url"].nodeValue, "https://jazz.net/jazz/service/"
                                                                     "com.ibm.team.dashboard.viewlets.service.internal"
                                                                     ".members.IMemberPhotoService"
                                                                     "?userId=PAniola&defaultIcon=banner")
        self.assertEqual(http_call_node.attributes["status"].nodeValue, "400")
        self.assertEqual(http_call_node.attributes["size"].nodeValue, "1234")
        self.assertEqual(http_call_node.attributes["success"].nodeValue, 'False')
        self.assertEqual(http_call_node.attributes["duration"].nodeValue, "900")
        self.assertEqual(http_call_node.attributes["timing_blocked"].nodeValue, "-1")
        self.assertEqual(http_call_node.attributes["timing_dns"].nodeValue, "0")
        self.assertEqual(http_call_node.attributes["timing_connect"].nodeValue, "0")
        self.assertEqual(http_call_node.attributes["timing_ssl"].nodeValue, "0")
        self.assertEqual(http_call_node.attributes["timing_send"].nodeValue, "400")
        self.assertEqual(http_call_node.attributes["timing_wait"].nodeValue, "500")
        self.assertEqual(http_call_node.attributes["timing_receive"].nodeValue, "0")

    def test_get_time_range(self):
        start, end = self.har_file.get_time_range()
        self.assertEqual(start.strftime("%Y-%m-%d %H:%M:%S"), "2025-01-03 11:07:47")
        self.assertEqual(end.strftime("%Y-%m-%d %H:%M:%S"), "2025-01-03 11:07:52")

    def test_get_time_range_no_pages(self):
        self.assertIsNone(HarFile("test/data/empty_pages.har").get_time_range())

    def test_har_file_with_no_valid_pages(self):
        """Test that HAR files with no valid pages are handled gracefully (issue #271)"""
        empty_har_path = "test/data/empty_pages.har"
        har_file = HarFile(empty_har_path)
        element = har_file.get_xml(self.doc)
        
        self.assertTrue(element, "HAR file XML is None")
        self.assertEqual(element.__class__, Element, "Wrong DOM object returned")
        self.assertEqual(element.tagName, "har_file", "Wrong root element name")
        
        # Verify that hostname and browser are set to "unknown" when no valid pages exist
        self.assertEqual(element.attributes["hostname"].nodeValue, "unknown",
                        "Hostname should be 'unknown' for HAR with no valid pages")
        self.assertEqual(element.attributes["browser"].nodeValue, "unknown",
                        "Browser should be 'unknown' for HAR with no valid pages")
        
        # Verify no HTTP calls are present
        self.assertEqual(len(element.childNodes), 0, "Should have no HTTP calls")



