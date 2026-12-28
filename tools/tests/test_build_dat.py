"""Tests of build_dat.py and extract_dat.py. Run: python tools/tests/test_build_dat.py"""

import os
import re
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import build_dat  # noqa: E402
import extract_dat  # noqa: E402

EXEMPLAR = (
    "EQZT1###\r\n"
    "ParentCohort=Key:{0x%08X,0x%08X,0x%08X}\r\n"
    "PropCount=0x00000001\r\n"
    '0x00000010:{"Exemplar Type"}=Uint32:0:{0x00000002}\r\n'
)


def header(binary):
    """(file id, parent T, G, I, property count) of a binary exemplar or cohort."""
    return (binary[:8],) + struct.unpack_from("<4I", binary, 8)


class ParentCohortTests(unittest.TestCase):
    def test_text_order_is_group_instance_type(self):
        # Text exemplars list the parent cohort as {Group, Instance, Type}; the binary header stores Type, Group,
        # Instance. SimCity 4.exe 1.1.641: the text reader 0x0067DFD0 stores the values after "Key:{" in key+4,
        # key+8, key+0 of a cGZPersistResourceKey {type, group, instance}; the writer 0x0067C590 prints
        # "%s=Key:{0x%08x,0x%08x,0x%08x}" with key+4, key+8, key+0.
        group, instance, cohort_type = 0x11111111, 0x22222222, 0x05342861
        binary = build_dat.encode_exemplar(EXEMPLAR % (group, instance, cohort_type), "test")
        self.assertEqual(header(binary), (b"EQZB1###", cohort_type, group, instance, 1))

    def test_spaces_and_lower_case_hex(self):
        text = EXEMPLAR.replace("{0x%08X,0x%08X,0x%08X}", "{ 0x%08x , 0x%08x , 0x%08x }") % (0xAA, 0xBB, 0xCC)
        self.assertEqual(header(build_dat.encode_exemplar(text, "test"))[1:4], (0xCC, 0xAA, 0xBB))

    def test_no_parent_stays_zero(self):
        binary = build_dat.encode_exemplar(EXEMPLAR % (0, 0, 0), "test")
        self.assertEqual(header(binary), (b"EQZB1###", 0, 0, 0, 1))

    def test_cohort_header(self):
        text = (EXEMPLAR % (0, 0, 0)).replace("EQZT", "CQZT")
        self.assertEqual(build_dat.encode_exemplar(text, "test")[:8], b"CQZB1###")

    def test_wrong_value_count_fails(self):
        text = EXEMPLAR.replace("{0x%08X,0x%08X,0x%08X}", "{0x%08X,0x%08X}") % (1, 2)
        with self.assertRaises(build_dat.BuildError):
            build_dat.encode_exemplar(text, "test")


class LtextTests(unittest.TestCase):
    def test_only_the_final_line_feed_is_dropped(self):
        self.assertEqual(build_dat.encode_ltext("a\r\n\n"), b"\x03\x00\x00\x10" + "a\r\n".encode("utf-16-le"))


class FloatTests(unittest.TestCase):
    def test_shortest_exact_text(self):
        for value, text in ((0.005, "0.005"), (110.0, "110"), (-0.35, "-0.35"), (1 / 3, "0.33333334")):
            self.assertEqual(extract_dat.format_float(struct.unpack("<f", struct.pack("<f", value))[0]), text)


class SourceTests(unittest.TestCase):
    """Every .dat of NEON/ builds, and extracting it again gives exactly the files of the repository."""

    def test_build_and_extract_give_the_same_files(self):
        top = os.path.join(build_dat.REPO, build_dat.SOURCES)
        folders = build_dat.find_dat_folders(top)
        self.assertTrue(folders)
        seen = {}
        for folder in folders:
            with self.subTest(folder=os.path.relpath(folder, top)), tempfile.TemporaryDirectory() as tmp:
                entries = build_dat.collect_entries(folder)
                for key in entries:
                    self.assertNotIn(key, seen, "the same entry is in two packages")
                    seen[key] = folder
                dat = os.path.join(tmp, "package.dat")
                build_dat.write_dbpf(entries, dat)
                extract_dat.extract(dat, os.path.join(tmp, "out"), names_used_in(folder))
                self.assertEqual(files_of(os.path.join(tmp, "out")), files_of(folder))


def names_used_in(folder):
    names = {}
    for path, data in files_of(folder).items():
        if path.endswith(".txt") and data[1:4] == b"QZT":
            for pid, name in re.findall(r'^(0x[0-9A-F]{8}):\{"(.*?)"\}=', data.decode("utf-8"), re.M):
                names[int(pid, 16)] = name
    return names


def files_of(folder):
    result = {}
    for root, _dirs, files in os.walk(folder):
        for name in files:
            path = os.path.join(root, name)
            with open(path, "rb") as fh:
                result[os.path.relpath(path, folder)] = fh.read()
    return result


if __name__ == "__main__":
    unittest.main()
