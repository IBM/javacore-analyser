#
# Copyright IBM Corp. 2024 - 2026
# SPDX-License-Identifier: Apache-2.0
#

import logging
import ntpath
from datetime import datetime
from pathlib import Path
from typing import cast
from xml.dom.expatbuilder import ExpatBuilderNS
from xml.dom.minidom import Element
from xml.parsers.expat import ExpatError

from tqdm import tqdm

ROOT_CLOSING_TAG = "</verbosegc>"
GC_START = "gc-start"
GC_END = "gc-end"
MEM_INFO = "mem-info"
FREE = "free"
FREE_BEFORE = "free-before"
FREE_AFTER = "free-after"
FREED = "freed"
TIMESTAMP = "timestamp"
DURATION = "durationms"
GC_COLLECTION = "gc-collection"
GC_COLLECTIONS = "gc-collections"
GC_OVERHEAD_PERCENT = "gc-overhead-percent"
CUMULATIVE_GC_OVERHEAD_PERCENT = "cumulative-gc-overhead-percent"
MEM = "mem"
TYPE = "type"
NURSERY = "nursery"
TENURE = "tenure"
NURSERY_FREE_BEFORE = "nursery-free-before"
NURSERY_FREE_AFTER = "nursery-free-after"
NURSERY_TOTAL = "nursery-total"
TENURE_FREE_BEFORE = "tenure-free-before"
TENURE_FREE_AFTER = "tenure-free-after"
TENURE_TOTAL = "tenure-total"
COMP_RATIO = "comp-ratio"
GC_TYPE = "gc-type"


class VerboseGcParser:

    def __init__(self):
        self.__file_paths = []
        self.__files = []
        self.__collects = []

    def get_file_paths(self):
        return self.__file_paths

    def get_files(self):
        return self.__files

    def get_collects(self):
        return self.__collects

    def add_file(self, file):
        self.__file_paths.append(file)

    def parse_files(self, start_time=None, stop_time=None):
        logging.info("Started parsing GC files")
        for file_path in tqdm(self.__file_paths, desc="Parsing verbose gc", unit=" file"):
            try:
                collects_from_time_range = 0
                file = VerboseGcFile(file_path)
                self.__files.append(file)
                collects = file.get_collects()
                for collect in collects:
                    time = collect.get_start_time()
                    # If no time constraints, include all collects
                    if start_time is None or stop_time is None:
                        self.__collects.append(collect)
                        collects_from_time_range += 1
                    elif start_time <= time <= stop_time:
                        self.__collects.append(collect)
                        collects_from_time_range += 1
                file.set_number_of_collects(collects_from_time_range)
            except GcVerboseProcessingException as ex:
                logging.warning(f"{file_path} was omitted due to error: {ex}")
        self.__collects.sort(key=lambda c: c.get_start_time())
        logging.info("Finished parsing GC files")

    def gc_overhead_percent(self):
        """Return GC overhead as a percentage of elapsed time (0-100), or 0.0 if not computable.

        Overhead = (total GC pause time in ms) / (total elapsed time in ms) * 100.
        Total elapsed time is measured from the start of the first collection to the end of the
        last collection (start_time + duration).  Returns 0.0 when there are fewer than two
        collections or when elapsed time is zero.
        """
        if len(self.__collects) < 1:
            return 0.0
        total_gc_ms = sum(c.duration for c in self.__collects)
        if len(self.__collects) == 1:
            # Single collection: overhead is 100% of itself by definition; elapsed == duration
            elapsed_ms = self.__collects[0].duration
        else:
            first_start = self.__collects[0].get_start_time()
            last = self.__collects[-1]
            last_end_ms = last.get_start_time().timestamp() * 1000 + last.duration
            first_start_ms = first_start.timestamp() * 1000
            elapsed_ms = last_end_ms - first_start_ms
        if elapsed_ms <= 0:
            return 0.0
        overhead = round(total_gc_ms / elapsed_ms * 100, 2)
        if overhead > 100.0:
            logging.warning(
                f"GC overhead calculated as {overhead:.2f}% (total GC time {total_gc_ms:.0f} ms,"
                f" elapsed time {elapsed_ms:.0f} ms). This may indicate overlapping collections"
                f" or corrupted timestamps in the verbose GC log."
            )
        return overhead

    def get_xml(self, doc):
        element = doc.createElement(GC_COLLECTIONS)
        element.setAttribute(GC_OVERHEAD_PERCENT, str(self.gc_overhead_percent()))
        if self.__collects:
            first_start_ms = self.__collects[0].get_start_time().timestamp() * 1000
            cumulative_gc_ms = 0.0
            for gcc in self.__collects:
                cumulative_gc_ms += gcc.duration
                last_end_ms = gcc.get_start_time().timestamp() * 1000 + gcc.duration
                elapsed_ms = last_end_ms - first_start_ms
                if elapsed_ms > 0:
                    cumulative_overhead = round(cumulative_gc_ms / elapsed_ms * 100, 2)
                else:
                    cumulative_overhead = 0.0
                child = gcc.get_xml(doc)
                child.setAttribute(CUMULATIVE_GC_OVERHEAD_PERCENT, str(cumulative_overhead))
                element.appendChild(child)
        return element


class GcCollection:

    def __init__(self):
        self.free_before = "0"
        self.free_after = "0"
        self.nursery_free_before = "0"
        self.nursery_free_after = "0"
        self.nursery_total = "0"
        self.tenure_free_before = "0"
        self.tenure_free_after = "0"
        self.tenure_total = "0"
        self.gc_type = ""
        self.start_time_str = ""
        self.__start_time = None
        self.duration = 0.0

    def freed(self):
        return int(self.free_after) - int(self.free_before)

    def comp_ratio(self):
        """Return the compression ratio as a percentage (0-100).

        Comp ratio = freed / heap_used_before * 100, where heap_used_before is
        the total heap size minus the free bytes before the collection.
        Returns 0.0 when heap_used_before is zero (nothing to collect).
        """
        heap_used_before = int(self.nursery_total) + int(self.tenure_total) - int(self.free_before)
        if heap_used_before <= 0:
            return 0.0
        return round(self.freed() / heap_used_before * 100, 2)

    def get_start_time(self):
        if not self.__start_time:
            # example format: 2023-04-25T11:04:13.857
            self.__start_time = datetime.strptime(self.start_time_str, '%Y-%m-%dT%H:%M:%S.%f')
        return self.__start_time

    def display(self):
        logging.debug("start time:", self.get_start_time(), "duration", self.duration, "freed:", self.freed(), "bytes")

    def get_xml(self, doc):
        element = doc.createElement(GC_COLLECTION)
        element.setAttribute(TIMESTAMP, self.start_time_str)
        element.setAttribute(GC_TYPE, self.gc_type)
        element.setAttribute(DURATION, str(self.duration))
        element.setAttribute(FREE_BEFORE, self.free_before)
        element.setAttribute(FREE_AFTER, self.free_after)
        element.setAttribute(FREED, str(self.freed()))
        element.setAttribute(NURSERY_FREE_BEFORE, self.nursery_free_before)
        element.setAttribute(NURSERY_FREE_AFTER, self.nursery_free_after)
        element.setAttribute(NURSERY_TOTAL, self.nursery_total)
        element.setAttribute(TENURE_FREE_BEFORE, self.tenure_free_before)
        element.setAttribute(TENURE_FREE_AFTER, self.tenure_free_after)
        element.setAttribute(TENURE_TOTAL, self.tenure_total)
        element.setAttribute(COMP_RATIO, str(self.comp_ratio()))
        return element


class VerboseGcFile:

    def __init__(self, path):
        self.__path = path
        self.__doc = None
        self.__root = None
        self.__number_of_collects = 0
        self.__total_number_of_collects = -1
        self.__parse()

    def __parse(self):
        try:
            file = Path(self.__path)
            xml_text = file.read_text()
            xml_text = xml_text.replace("&#x1;", "?")
            if ROOT_CLOSING_TAG not in xml_text:
                xml_text = xml_text + ROOT_CLOSING_TAG
                logging.debug("adding closing tag")

            self.__doc = self.__parse_until_error(xml_text)
            self.__root = self.__doc.documentElement
            if self.__root is None:
                raise GcVerboseProcessingException(f"No root element found in {self.__path}")
        except GcVerboseProcessingException:
            raise
        except Exception as ex:
            raise GcVerboseProcessingException() from ex

    def __parse_until_error(self, xml_text):
        """Parses XML text and returns the DOM built up to the first error.

        minidom's parseString() discards the whole document when the XML is malformed. The builder adds nodes to
        its document while parsing, so on ExpatError the part of the DOM read before the error is still available.
        """
        builder = ExpatBuilderNS()
        try:
            builder.getParser().Parse(xml_text, True)
        except ExpatError as ex:
            logging.warning(f"{self.__path}: XML parsing stopped at first error, using the data read so far: {ex}")
        return builder.document

    def get_file_name(self):
        head, tail = ntpath.split(self.__path)
        return tail or ntpath.basename(head)

    '''
    gets the number of gc collections in this VerboseGcFile
    that occur in the time frame defined by the first and last javacore time.
    '''

    def get_number_of_collects(self):
        return self.__number_of_collects

    def set_number_of_collects(self, number):
        self.__number_of_collects = number

    '''
    gets the total number of gc collections in this VerboseGcFile
    regardless of the time when tey occurred with regards to the javacores
    '''
    def get_total_number_of_collects(self):
        if self.__total_number_of_collects < 0:
            self.get_collects()
        if self.__total_number_of_collects < 0:
            self.__total_number_of_collects = 0
        return self.__total_number_of_collects

    def __get_mem_by_type(self, mem_info, mem_type):
        for mem in mem_info.getElementsByTagName(MEM):
            if mem.parentNode == mem_info and mem.getAttribute(TYPE) == mem_type:
                return mem
        return None

    def get_collects(self):
        collects: list = []
        self.__total_number_of_collects = 0
        if self.__root is None:
            return collects

        children = self.__root.childNodes
        i = 0
        while i < len(children):
            child = children[i]
            i += 1
            if child.__class__ is not Element:
                continue
            child_element = cast(Element, child)
            if child_element.tagName == GC_START:
                try:
                    self.__total_number_of_collects += 1
                    start_tag = child_element
                    collect = GcCollection()
                    collect.start_time_str = start_tag.getAttribute(TIMESTAMP)
                    collect.gc_type = start_tag.getAttribute(TYPE)
                    mem_info = start_tag.getElementsByTagName(MEM_INFO)[0]
                    collect.free_before = mem_info.getAttribute(FREE)
                    nursery_mem = self.__get_mem_by_type(mem_info, NURSERY)
                    tenure_mem = self.__get_mem_by_type(mem_info, TENURE)
                    if nursery_mem is not None:
                        collect.nursery_free_before = nursery_mem.getAttribute(FREE)
                        collect.nursery_total = nursery_mem.getAttribute("total")
                    if tenure_mem is not None:
                        collect.tenure_free_before = tenure_mem.getAttribute(FREE)
                        collect.tenure_total = tenure_mem.getAttribute("total")
                    end_tag = None
                    while end_tag is None and i < len(children):
                        child = children[i]
                        i += 1
                        if child.__class__ is not Element:
                            continue
                        child_element = cast(Element, child)
                        if child_element.tagName == GC_START:
                            raise GcVerboseCorruptedLogException()
                        if child_element.tagName == GC_END:
                            end_tag = child_element
                            collect.duration = float(end_tag.getAttribute(DURATION))
                            if not collect.gc_type:
                                collect.gc_type = end_tag.getAttribute(TYPE)
                            mem_info = end_tag.getElementsByTagName(MEM_INFO)[0]
                            collect.free_after = mem_info.getAttribute(FREE)
                            nursery_mem = self.__get_mem_by_type(mem_info, NURSERY)
                            tenure_mem = self.__get_mem_by_type(mem_info, TENURE)
                            if nursery_mem is not None:
                                collect.nursery_free_after = nursery_mem.getAttribute(FREE)
                                if not collect.nursery_total:
                                    collect.nursery_total = nursery_mem.getAttribute("total")
                            if tenure_mem is not None:
                                collect.tenure_free_after = tenure_mem.getAttribute(FREE)
                                if not collect.tenure_total:
                                    collect.tenure_total = tenure_mem.getAttribute("total")
                    collects.append(collect)
                except Exception as ex:
                    logging.error(ex)
        return collects


class GcVerboseProcessingException(Exception):
    pass


class GcVerboseCorruptedLogException(GcVerboseProcessingException):
    pass
