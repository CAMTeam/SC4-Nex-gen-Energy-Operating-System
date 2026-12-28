#!/usr/bin/env python3
"""Assemble NEON's .dat (DBPF) packages from the sources in NEON/.

Adapted from tools/build_dat.py of CAMTeam/Colossus_Addon_Mod_RCI_Controllers.

Every entry is a file with a matching ``.TGI`` file (Type, Group, Instance on three lines):

* ``*.txt`` with an ``EQZT1###`` / ``CQZT1###`` header -> binary exemplar / cohort
* ``*.txt`` with type 0x2026960B                      -> LTEXT (UTF-16)
* ``*.source``                                        -> the file whose path, from the repository
                                                        root, is written in it (e.g. the Lua)
* any other file (``.ui``, ``.png``)                  -> copied as-is

Usage
-----
    python tools/build_dat.py                         # build every .dat into ./build/mod
    python tools/build_dat.py "NEON/0 Core/UI/NEON_UI_Coal_Files"
    python tools/build_dat.py SRC_DIR -o out/My.dat   # build one .dat to a given path

A .dat source folder is a folder whose subfolders (Cohort, LTEXT, UI, ...) hold the entries.
With no ``-o`` it is written to ``build/mod/<same path>.dat``, the layout of the mod.

Requires Python 3.8+ and no third-party modules.
"""
import argparse
import os
import re
import struct
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = "NEON"  # folder of the .dat sources, at the repository root
BUILD_DATE = 1798416000  # 2026-12-28 00:00 UTC, fixed so that the same sources give the same file

TYPE_LTEXT = 0x2026960B
TYPE_EXEMPLAR = 0x6534284A
TYPE_COHORT = 0x05342861

# text type name -> (binary value type, struct format)
VALUE_TYPES = {
    "uint8": (0x01, "B"), "uint16": (0x02, "H"), "uint32": (0x03, "I"),
    "sint32": (0x07, "I"), "sint64": (0x08, "Q"), "float32": (0x09, "f"),
    "bool": (0x0B, "B"), "string": (0x0C, None),
}
MASKS = {"B": 0xFF, "H": 0xFFFF, "I": 0xFFFFFFFF, "Q": 0xFFFFFFFFFFFFFFFF}

PROP_RE = re.compile(r'^(0x[0-9A-Fa-f]{1,8})\s*:\s*\{"(.*?)"\}\s*=\s*(\w+)\s*:\s*(\d+)\s*:\s*\{(.*)\}\s*$')


class BuildError(Exception):
    pass


def parse_int(text):
    value = int(text.strip(), 0)
    return value


def encode_exemplar(text, where):
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines or lines[0][:4] not in ("EQZT", "CQZT"):
        raise BuildError(f"{where}: missing EQZT1### / CQZT1### header")
    kind = lines[0][0]  # 'E' exemplar, 'C' cohort
    parent = [0, 0, 0]
    declared = None
    props = []
    for n, line in enumerate(lines[1:], start=2):
        if line.startswith("ParentCohort"):
            # Text order is Group, Instance, Type; the binary header stores Type, Group, Instance.
            # (SimCity 4.exe 1.1.641: text exemplar reader 0x0067DFD0 stores the three values
            # in key+4, key+8, key+0; writer 0x0067C590 prints them in the same order.)
            values = [parse_int(x) for x in re.findall(r"0x[0-9A-Fa-f]+", line)]
            if len(values) != 3:
                raise BuildError(f"{where}:{n}: ParentCohort needs 3 values")
            group, instance, cohort_type = values
            parent = [cohort_type, group, instance]
            continue
        if line.startswith("PropCount"):
            declared = parse_int(line.split("=", 1)[1])
            continue
        m = PROP_RE.match(line)
        if not m:
            raise BuildError(f"{where}:{n}: cannot parse line: {line}")
        pid, _name, tname, reps, body = m.groups()
        tkey = tname.lower()
        if tkey not in VALUE_TYPES:
            raise BuildError(f"{where}:{n}: unknown value type {tname}")
        vt, fmt = VALUE_TYPES[tkey]
        out = struct.pack("<I", parse_int(pid)) + struct.pack(">H", vt)
        reps = int(reps)
        if fmt is None:  # string: always stored as a list of characters
            s = body.strip()
            if len(s) < 2 or s[0] != '"' or s[-1] != '"':
                raise BuildError(f"{where}:{n}: string value must be quoted")
            raw = s[1:-1].encode("latin-1")
            out += b"\x80\x00\x00" + struct.pack("<I", len(raw)) + raw
        else:
            items = [v.strip() for v in body.split(",")] if body.strip() else []
            vals = []
            for v in items:
                if tkey == "float32":
                    vals.append(float(v))
                elif tkey == "bool":
                    vals.append(1 if v.lower() in ("true", "1", "0x01") else 0)
                else:
                    vals.append(parse_int(v) & MASKS[fmt])
            if reps == 0:
                if len(vals) != 1:
                    raise BuildError(f"{where}:{n}: Reps 0 requires exactly one value")
                out += b"\x00\x00\x00"
            else:
                if len(vals) != reps:
                    raise BuildError(f"{where}:{n}: Reps is {reps} but {len(vals)} values given")
                out += b"\x80\x00\x00" + struct.pack("<I", len(vals))
            out += struct.pack("<" + fmt * len(vals), *vals)
        props.append(out)
    if declared is not None and declared != len(props):
        raise BuildError(f"{where}: PropCount is {declared} but {len(props)} properties found")
    head = (kind + "QZB1###").encode("ascii")
    return head + struct.pack("<4I", *parent, len(props)) + b"".join(props)


def encode_ltext(text):
    if text.endswith("\n"):
        text = text[:-1]
    raw = text.encode("utf-16-le")
    return struct.pack("<H", len(raw) // 2) + b"\x00\x10" + raw


def read_tgi(path):
    with open(path, encoding="ascii") as fh:
        parts = fh.read().split()
    if len(parts) != 3:
        raise BuildError(f"{path}: expected 3 hex values (Type, Group, Instance)")
    return tuple(int(p, 16) for p in parts)


def read_source(path):
    if path.endswith(".source"):
        with open(path, encoding="utf-8") as fh:
            target = fh.read().strip()
        path = os.path.join(REPO, *target.split("/"))
        if not os.path.isfile(path):
            raise BuildError(f"{target}: file not found")
    with open(path, "rb") as fh:
        return fh.read()


def collect_entries(src):
    entries = {}
    for root, dirs, files in os.walk(src):
        dirs.sort()
        for f in sorted(files):
            if not f.endswith(".TGI"):
                continue
            tgi_path = os.path.join(root, f)
            data_path = tgi_path[:-4]
            if not os.path.isfile(data_path):
                raise BuildError(f"{tgi_path}: no matching data file")
            tgi = read_tgi(tgi_path)
            if tgi in entries:
                raise BuildError(f"duplicate TGI {tgi_str(tgi)} in {data_path}")
            raw = read_source(data_path)
            if not raw:
                raise BuildError(f"{data_path}: empty file")
            is_text = data_path.endswith(".txt")
            if is_text and raw.startswith(b"\xef\xbb\xbf"):
                raise BuildError(f"{data_path}: save it as UTF-8 without BOM")
            if tgi[0] in (TYPE_EXEMPLAR, TYPE_COHORT) and is_text:
                data = encode_exemplar(raw.decode("utf-8"), data_path)
            elif tgi[0] == TYPE_LTEXT and is_text:
                # The final line feed is not part of the text. A CRLF there means that an editor converted
                # the line breaks, which are game data.
                if raw.endswith(b"\r\n"):
                    raise BuildError(f"{data_path}: ends with CRLF, the last line break must be LF")
                data = encode_ltext(raw.decode("utf-8"))
            else:
                data = raw
            entries[tgi] = data
    if not entries:
        raise BuildError(f"{src}: no entries found (no .TGI files)")
    return entries


def tgi_str(tgi):
    return "0x%08X-0x%08X-0x%08X" % tgi


def write_dbpf(entries, out_path):
    """Write an uncompressed DBPF 1.0 package with a 7.0 index (the SC4 format)."""
    header_size = 96
    body = bytearray()
    index = bytearray()
    for tgi in sorted(entries):
        data = entries[tgi]
        index += struct.pack("<5I", *tgi, header_size + len(body), len(data))
        body += data
    index_offset = header_size + len(body)
    header = struct.pack(
        "<4s2I12x2I8I",
        b"DBPF", 1, 0,          # magic, major, minor
        BUILD_DATE, BUILD_DATE,  # created, modified
        7, len(entries),        # index major version, entry count
        index_offset, len(index),
        0, 0, 0,                # holes: count, offset, size
        0,                      # index minor version
    )
    header += b"\x00" * (header_size - len(header))
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "wb") as fh:
        fh.write(header + body + index)


def is_dat_folder(path):
    """True if a direct subfolder of ``path`` contains .TGI files."""
    for sub in os.listdir(path):
        sp = os.path.join(path, sub)
        if os.path.isdir(sp) and any(f.endswith(".TGI") for f in os.listdir(sp)):
            return True
    return False


def find_dat_folders(top):
    """Return every .dat source folder under ``top``."""
    result = []
    for root, dirs, _files in os.walk(top):
        dirs.sort()
        if is_dat_folder(root):
            result.append(root)
            dirs.clear()
    return result


def default_output(src, build_dir):
    relative = os.path.relpath(os.path.realpath(src), os.path.realpath(REPO))
    if relative.startswith(".."):
        raise BuildError(f"{src}: outside the repository, give the output with -o")
    return os.path.join(build_dir, relative + ".dat")


def build(src, out_path):
    if not os.path.isdir(src) or not is_dat_folder(src):
        raise BuildError(f"{src}: not the folder of a .dat")
    entries = collect_entries(src)
    write_dbpf(entries, out_path)
    print(f"{out_path}  ({len(entries)} entries)")


def main():
    ap = argparse.ArgumentParser(description="Assemble NEON's .dat files from their sources.")
    ap.add_argument("src", nargs="*", help=".dat source folder(s); default: all of them")
    ap.add_argument("-o", "--output", help="output .dat path (only with a single source folder)")
    ap.add_argument("-b", "--build-dir", default=os.path.join(REPO, "build", "mod"),
                    help="output root when -o is not given (default: ./build/mod)")
    args = ap.parse_args()

    if args.output and len(args.src) != 1:
        ap.error("-o/--output needs exactly one source folder")
    try:
        if args.output:
            build(args.src[0], args.output)
            return 0
        for src in args.src or find_dat_folders(os.path.join(REPO, SOURCES)):
            build(src, default_output(src, args.build_dir))
    except BuildError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
