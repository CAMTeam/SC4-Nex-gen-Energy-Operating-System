"""Convert NEON .dat packages into the sources of NEON/: the reverse of build_dat.py.

usage: python tools/extract_dat.py <mod folder or .dat> <output folder> <new_properties.xml>

Each .dat becomes a folder with the same name and one subfolder per entry type (Cohort, Exemplar, LTEXT, UI, PNG,
LUA). new_properties.xml (https://github.com/UlisseWolf/New_Properties.xml-patches) gives the property names.
A Lua entry identical to lua/NEON_LUA_DLL_ONLY.txt is stored as a .source reference, so there is one copy to edit.
Every package is read back with build_dat.py and compared: the script stops if one byte of an entry differs.
An output folder of a .dat that already exists is not overwritten. Third-party packages must not be committed."""
import os
import re
import struct
import sys
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "mod")]
import build_dat  # noqa: E402
from dbpfedit import Exemplar, Package, ltext_decode  # noqa: E402

EXEMPLAR_NAME = 0x00000020
SHIPPED_LUA = "lua/NEON_LUA_DLL_ONLY.txt"
# entry type -> (subfolder, file extension)
KINDS = {
    0x05342861: ("Cohort", ".txt"),
    0x6534284A: ("Exemplar", ".txt"),
    0x2026960B: ("LTEXT", ".txt"),
    0x00000000: ("UI", ".ui"),
    0x856DDBAC: ("PNG", ".png"),
    0xCA63E2A3: ("LUA", ".lua"),
}
# binary value type -> (text type name, hexadecimal digits or None)
TYPE_NAMES = {
    0x01: ("Uint8", 2), 0x02: ("Uint16", 4), 0x03: ("Uint32", 8), 0x07: ("Sint32", 8), 0x08: ("Sint64", 16),
    0x09: ("Float32", None), 0x0B: ("Bool", None), 0x0C: ("String", None),
}


def property_names(xml_path):
    text = open(xml_path, encoding="utf-8", errors="replace").read()
    names = {}
    for tag in re.findall(r"<PROPERTY\s[^>]*>", text):
        pid = re.search(r'\bID="(0x[0-9A-Fa-f]+)"', tag)
        name = re.search(r'\bName="([^"]*)"', tag)
        if pid and name:
            names.setdefault(int(pid.group(1), 16), name.group(1))
    return names


def format_float(value):
    """Shortest text that gives the same 32-bit float."""
    for digits in range(1, 10):
        text = "%.*g" % (digits, value)
        if struct.pack("<f", float(text)) == struct.pack("<f", value):
            return format(Decimal(text), "f")  # 110, not 1.1e+02
    raise ValueError("float %r has no exact text" % value)


def format_values(prop):
    name, digits = TYPE_NAMES[prop.vtype]
    if name == "String":
        return '"%s"' % prop.values[0]
    if name == "Float32":
        return ",".join(format_float(v) for v in prop.values)
    if name == "Bool":
        return ",".join("True" if v else "False" for v in prop.values)
    return ",".join("0x%0*X" % (digits, v & ((1 << 4 * digits) - 1)) for v in prop.values)


def exemplar_text(exemplar, names):
    cohort_type, group, instance = exemplar.parent
    lines = [exemplar.magic[:3].decode("ascii") + "T1###",
             "ParentCohort=Key:{0x%08X,0x%08X,0x%08X}" % (group, instance, cohort_type),
             "PropCount=0x%08X" % len(exemplar.props)]
    for p in exemplar.props:
        type_name = TYPE_NAMES[p.vtype][0]
        reps = 0 if not p.multi else 1 if type_name == "String" else len(p.values)
        lines.append('0x%08X:{"%s"}=%s:%d:{%s}'
                     % (p.id, names.get(p.id, "Unknown"), type_name, reps, format_values(p)))
    return "\n".join(lines) + "\n"


def file_title(name):
    """The exemplar name as a file name that is valid on Windows."""
    name = name.replace("Patch NEON: ", "Patch - ").replace("Patch AMPS: ", "Patch - ")
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")


def shipped_lua():
    with open(os.path.join(build_dat.REPO, *SHIPPED_LUA.split("/")), "rb") as fh:
        return fh.read()


def entry_source(entry, names):
    """(subfolder, title, extension, bytes) of the source file of one entry."""
    folder, extension = KINDS[entry.t]
    if folder in ("Cohort", "Exemplar"):
        exemplar = Exemplar(entry.data)
        name = exemplar.values(EXEMPLAR_NAME)
        return folder, file_title(name[0]) if name else folder, extension, exemplar_text(exemplar, names).encode("utf-8")
    if folder == "LTEXT":
        text, _utf16 = ltext_decode(entry.data)
        # The file ends with a line feed that is not part of the text: build_dat.py drops it.
        return folder, folder, extension, (text + "\n").encode("utf-8")
    if folder == "LUA" and entry.data == shipped_lua():
        return folder, "NEON_LUA", ".source", (SHIPPED_LUA + "\n").encode("ascii")
    return folder, folder, extension, entry.data


def extract(dat_path, out_folder, names):
    package = Package(dat_path)
    if package.duplicates():
        raise SystemExit("%s: duplicate entries" % dat_path)
    if os.path.exists(out_folder):
        raise SystemExit("%s already exists" % out_folder)
    for entry in package.entries:
        folder, title, extension, data = entry_source(entry, names)
        os.makedirs(os.path.join(out_folder, folder), exist_ok=True)
        path = os.path.join(out_folder, folder, "%s (0x%08X-0x%08X)%s" % (title, entry.g, entry.i, extension))
        if os.path.exists(path):
            raise SystemExit("%s: two entries with the same file name" % path)
        with open(path, "wb") as fh:
            fh.write(data)
        with open(path + ".TGI", "wb") as fh:
            fh.write(b"%08X\n%08X\n%08X\n" % entry.key)
    if build_dat.collect_entries(out_folder) != {e.key: e.data for e in package.entries}:
        raise SystemExit("%s: the sources do not give back the original entries" % dat_path)
    print("%s  (%d entries, verified)" % (out_folder, len(package.entries)))


def main():
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    source, output, xml_path = sys.argv[1:]
    names = property_names(xml_path)
    if os.path.isfile(source):
        extract(source, os.path.join(output, os.path.basename(source)[:-4]), names)
        return
    for root, dirs, files in os.walk(source):
        dirs.sort()
        for name in sorted(files):
            if name.lower().endswith(".dat"):
                extract(os.path.join(root, name), os.path.join(output, os.path.relpath(root, source), name[:-4]), names)


if __name__ == "__main__":
    main()
