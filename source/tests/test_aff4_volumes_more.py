"""AFF4: striped volumes that received no data, one stream continued in later volumes (another tool's split),
and whether an image is S-Imager's own decided only from the volumes it uses."""
import hashlib
import os
import struct
import uuid
import zipfile

import pytest

from simager.convert.inputs import open_input
from simager.engine.formats import aff4_set
from simager.engine.formats.aff4 import COMPRESSION_URI, MAP_ENTRY, Aff4Reader, member_name
from simager.verification import standalone
from simager.verification.verify import PASS, verify

from test_aff4_set import data_of, read_all, rewrite, sha, write_aff4

PREFIX = ("@prefix rdf:   <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .\n"
          "@prefix xsd:   <http://www.w3.org/2001/XMLSchema#> .\n"
          "@prefix aff4:  <http://aff4.org/Schema#> .\n\n")


def expected(data):
    return {"md5": hashlib.md5(data).hexdigest(), "sha256": hashlib.sha256(data).hexdigest()}


@pytest.mark.parametrize("n", [2, 3])
def test_striped_volumes_without_data_are_part_of_the_image(tmp_path, n):
    data = data_of(1 << 20, n)
    bases = [str(tmp_path / f"D{i}" / "Ev") for i in range(n)]
    files, w = write_aff4(bases, data, chunk=32768, cps=2048)
    assert w.bevy_counts[1:] == [0] * (n - 1)
    s = aff4_set.inspect(files)
    assert sorted(s.files) == sorted(files) and s.size == len(data)
    for independent in (True, False):
        assert read_all(files, independent) == (sha(data), len(data))
        r = verify("AFF4", files, expected(data), len(data), ("md5", "sha256"), independent=independent, workers=1)
        assert r["status"] == PASS, r
    folders = [os.path.dirname(f) for f in files]
    for pick in files:
        fmt, got, _notes = standalone.detect_with_notes(pick, extra=folders)
        assert fmt == "AFF4" and sorted(got) == sorted(files)
    with open_input(files[-1], extra=folders) as inp:
        assert inp.read(0, inp.size) == data
    fmt, alone, _notes = standalone.detect_with_notes(files[0])
    assert alone == [files[0]] and read_all(alone, True) == (sha(data), len(data))
    from simager.device import image_view
    reader = image_view.InputReader(files[1], extra=folders)
    try:
        assert reader.size == len(data) and reader.read(0, len(data)) == data
    finally:
        reader.close()
    session = image_view.open_image_session(files[0], extra=folders)
    session.close()


def test_job_with_striped_aff4_smaller_than_one_bevy_per_volume(image_file, tmp_path):
    from simager.engine.job import Job
    from test_job_end_to_end import make_spec
    img = image_file(3 << 20)
    spec = make_spec(img, tmp_path, "AFF4")
    os.makedirs(spec["output"]["dest_dir"], exist_ok=True)
    spec["output"]["destinations"] = [spec["output"]["dest_dir"], str(tmp_path / "d2"), str(tmp_path / "d3")]
    r = Job(spec, lambda e: None).run()
    assert r["status"] == "COMPLETE" and not any("失敗" in m for m in r["messages"]), r["messages"]
    assert r["verification"]["status"] == PASS, r["verification"]
    assert len(r["output_files"]) == 3


def split(tmp_path, data, parts, tool="aff4imager 3.2", chain=True, gap=None):
    """One image stream whose bevies continue in later volumes (the way another tool splits a volume)."""
    files, w = write_aff4([str(tmp_path / "src" / "Sp")], data, tool=tool, chunk=4096, cps=4)
    src, su = files[0], w.stream_urns[0]
    bounds = list(parts) + [w.bevy_counts[0]]
    urns = [w.vol_urns[0]] + [f"aff4://{uuid.uuid4()}" for _ in parts]
    d = tmp_path / "split"
    d.mkdir()
    names = ["Sp.aff4"] + [f"Sp.A{k + 2:02d}.aff4" for k in range(len(parts))]
    later = {member_name(su, f"{b:08d}{x}") for b in range(bounds[0], bounds[-1]) for x in ("", ".index")}
    change = {}
    if chain or gap:
        with zipfile.ZipFile(src) as z:
            ttl = z.read("information.turtle").decode("utf-8")
        if chain:
            at = ttl.index(f"<{su}>\n        a aff4:ImageStream")
            ttl = ttl[:at] + ttl[at:].replace(f"aff4:stored <{urns[0]}> ;", f"aff4:stored <{urns[0]}> , <{urns[1]}> ;", 1)
        change["information.turtle"] = lambda b, t=ttl: t.encode("utf-8")
    if gap:
        lo, hi = gap
        change[member_name(w.map_urns[0], "map")] = lambda b: MAP_ENTRY.pack(0, lo, 0, 0) + MAP_ENTRY.pack(hi, len(data) - hi, hi, 0)
    out = [str(d / names[0])]
    rewrite(src, out[0], change, drop=later)
    with zipfile.ZipFile(src) as z:
        for k in range(1, len(urns)):
            v, p = urns[k], str(d / names[k])
            stored = f"<{v}>" + (f" , <{urns[k + 1]}>" if chain and k + 1 < len(urns) else "")
            ttl = PREFIX + (f"<{v}>\n        a aff4:ZipVolume ;\n        aff4:contains <{su}> ;\n"
                            f"        aff4:stored \"{names[k]}\" .\n\n"
                            f"<{su}>\n        a aff4:ImageStream ;\n"
                            f"        aff4:chunkSize \"4096\"^^xsd:int ;\n        aff4:chunksInSegment \"4\"^^xsd:int ;\n"
                            f"        aff4:compressionMethod <{COMPRESSION_URI['deflate']}> ;\n"
                            f"        aff4:size \"{w.stream_sizes[0]}\"^^xsd:long ;\n        aff4:stored {stored} .\n")
            with zipfile.ZipFile(p, "w", zipfile.ZIP_STORED, allowZip64=True) as o:
                o.comment = v.encode()
                o.writestr("container.description", v)
                o.writestr("version.txt", f"major=1\nminor=0\ntool={tool}\n")
                o.writestr("information.turtle", ttl)
                for b in range(bounds[k - 1], bounds[k]):
                    for x in ("", ".index"):
                        name = member_name(su, f"{b:08d}{x}")
                        o.writestr(name, z.read(name))
            out.append(p)
    return out, w


def test_one_stream_continued_in_a_later_volume_is_read_by_every_reader(tmp_path):
    data = data_of(512 * 300, 11)
    files, w = split(tmp_path, data, [5], chain=False)
    s = aff4_set.inspect(files)
    assert sorted(s.files) == sorted(files)
    for independent in (True, False):
        assert read_all(files, independent) == (sha(data), len(data))
        assert verify("AFF4", files, expected(data), len(data), ("md5",), independent=independent, workers=1)["status"] == PASS
    fmt, got, _notes = standalone.detect_with_notes(files[0])
    assert sorted(got) == sorted(files)
    with open_input(files[0]) as inp:
        assert inp.read(0, inp.size) == data
    r = Aff4Reader(files)
    try:
        assert b"".join(r.iter_media()) == data
    finally:
        r.close()


def test_a_stream_spread_over_eight_volumes_is_found_link_by_link(tmp_path):
    data = data_of(512 * 300, 12)
    files, w = split(tmp_path, data, [1, 2, 3, 4, 5, 6, 7], chain=True)
    assert len(files) == 8
    fmt, got, _notes = standalone.detect_with_notes(files[0])
    assert sorted(got) == sorted(files)
    assert read_all(got, False) == (sha(data), len(data))


def copy_volume(path, add=None, flip=None):
    tmp = path + ".tmp"
    os.rename(path, tmp)
    with zipfile.ZipFile(tmp) as z, zipfile.ZipFile(path, "w", zipfile.ZIP_STORED, allowZip64=True) as o:
        o.comment = z.comment
        for i in z.infolist():
            body = z.read(i.filename)
            o.writestr(i.filename, bytes([body[0] ^ 1]) + body[1:] if i.filename == flip else body)
        for name, body in (add or {}).items():
            o.writestr(name, body)
    os.remove(tmp)


def test_a_bevy_in_two_volumes_must_be_the_same(tmp_path):
    data = data_of(512 * 300, 13)
    files, w = split(tmp_path, data, [5], chain=False)
    names = [member_name(w.stream_urns[0], x) for x in ("00000005", "00000005.index")]
    with zipfile.ZipFile(files[1]) as z:
        copy_volume(files[0], add={n: z.read(n) for n in names})
    assert sorted(aff4_set.inspect(files).files) == sorted(files)
    assert read_all(files, False) == (sha(data), len(data))
    copy_volume(files[1], flip=names[0])
    with pytest.raises(aff4_set.Aff4SetError, match="食い違います"):
        aff4_set.inspect(files)


def test_s_imager_volume_in_the_same_folder_does_not_make_another_tools_image_its_own(tmp_path):
    data = data_of(512 * 300, 14)
    lo, hi = 4096, 4096 * 3
    files, w = split(tmp_path, data, [5], chain=False, gap=(lo, hi))
    write_aff4([str(tmp_path / "split" / "Other")], data_of(512 * 20, 15), tool="S-Imager 1.0")
    fmt, got, notes = standalone.detect_with_notes(files[0])
    assert sorted(got) == sorted(files)
    assert any("ゼロとして読みます" in n for n in notes)
    holed = data[:lo] + bytes(hi - lo) + data[hi:]
    assert read_all(got, False) == (sha(holed), len(data))
    s = aff4_set.inspect(got)
    assert not s.tool.startswith("S-Imager")


def test_s_imager_image_with_a_missing_bevy_is_still_refused(tmp_path):
    data = data_of(512 * 64, 16)
    files, w = write_aff4([str(tmp_path / "b")], data, cps=2)
    nb = str(tmp_path / "nb.aff4")
    rewrite(files[0], nb, drop=(member_name(w.stream_urns[0], "00000001"),))
    os.remove(files[0])
    with pytest.raises(aff4_set.Aff4SetError, match="bevy"):
        aff4_set.resolve(nb)
    assert struct.calcsize("<QQQI") == MAP_ENTRY.size
