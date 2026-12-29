"""Tests of build_dat.py and extract_dat.py. Run: python tools/tests/test_build_dat.py"""

import os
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


class BinaryFormatTests(unittest.TestCase):
    """Expected bytes written by hand: they do not depend on the reader in tools/mod/dbpfedit.py."""

    def test_every_value_type(self):
        lines = [
            ('Uint8:0:{0x01}', "0001 0000 00 01"),
            ('Uint16:0:{0x0102}', "0002 0000 00 0201"),
            ('Uint32:2:{0x00000001,0xBB350160}', "0003 8000 00 02000000 01000000 600135BB"),
            ('Sint32:0:{0xFFFFFFFE}', "0007 0000 00 FEFFFFFF"),
            ('Sint64:0:{0x0000000000000005}', "0008 0000 00 0500000000000000"),
            ('Float32:1:{0.5}', "0009 8000 00 01000000 0000003F"),
            ('Bool:0:{True}', "000B 0000 00 01"),
            ('String:1:{"NEON"}', "000C 8000 00 04000000 4E454F4E"),
        ]
        for text, expected in lines:
            source = 'CQZT1###\nPropCount=0x00000001\n0x09A44AC9:{"Test"}=%s\n' % text
            with self.subTest(text):
                self.assertEqual(build_dat.encode_exemplar(source, "test")[24:], bytes.fromhex("C94AA409" + expected))

    def test_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "a.dat")
            build_dat.write_dbpf({(1, 2, 3): b"abcd"}, path)
            with open(path, "rb") as fh:
                data = fh.read()
        # "DBPF", version 1.0; at 32: index version 7, 1 entry, index at 100, 20 bytes long.
        self.assertEqual(data[:12], b"DBPF" + struct.pack("<2I", 1, 0))
        self.assertEqual(data[32:48], struct.pack("<4I", 7, 1, 100, 20))
        self.assertEqual(data[96:], b"abcd" + struct.pack("<5I", 1, 2, 3, 96, 4))


class LtextTests(unittest.TestCase):
    def test_only_the_final_line_feed_is_dropped(self):
        self.assertEqual(build_dat.encode_ltext("a\r\n\n"), b"\x03\x00\x00\x10" + "a\r\n".encode("utf-16-le"))


class DamagedSourceTests(unittest.TestCase):
    def check_fails(self, entry_type, content):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "a.txt")
            with open(path, "wb") as fh:
                fh.write(content)
            with open(path + ".TGI", "w") as fh:
                fh.write("%08X\n00000001\n00000002\n" % entry_type)
            with self.assertRaises(build_dat.BuildError):
                build_dat.collect_entries(tmp)

    def test_damaged_files_stop_the_build(self):
        self.check_fails(build_dat.TYPE_LTEXT, b"")
        self.check_fails(build_dat.TYPE_LTEXT, b"\xef\xbb\xbftext\n")
        self.check_fails(build_dat.TYPE_LTEXT, b"one\r\ntwo\r\n")
        self.check_fails(build_dat.TYPE_COHORT, b"CQZ1###\nPropCount=0x00000000\n")


class FloatTests(unittest.TestCase):
    def test_shortest_exact_text(self):
        for value, text in ((0.005, "0.005"), (110.0, "110"), (-0.35, "-0.35"), (1 / 3, "0.33333334")):
            self.assertEqual(extract_dat.format_float(struct.unpack("<f", struct.pack("<f", value))[0]), text)


class SourceTests(unittest.TestCase):
    """Every .dat of NEON/ builds, is read back with the same entries, and no entry is in two packages."""

    def test_round_trip(self):
        folders = build_dat.find_dat_folders(os.path.join(build_dat.REPO, build_dat.SOURCES))
        self.assertTrue(folders)
        seen = {}
        for folder in folders:
            with self.subTest(folder=folder), tempfile.TemporaryDirectory() as tmp:
                entries = build_dat.collect_entries(folder)
                for key in entries:
                    self.assertNotIn(key, seen, "the same entry is in two packages")
                    seen[key] = folder
                dat = os.path.join(tmp, "package.dat")
                build_dat.write_dbpf(entries, dat)
                self.assertEqual({e.key: e.data for e in extract_dat.Package(dat).entries}, entries)
                extract_dat.extract(dat, os.path.join(tmp, "out"), {})  # stops if an entry changes


if __name__ == "__main__":
    unittest.main()
