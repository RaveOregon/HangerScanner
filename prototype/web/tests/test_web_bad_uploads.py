"""Bad-upload matrix for POST /jobs. All state lives in pytest tmp dirs (fake runner, no real mission)."""
import struct

import pytest

from prototype.web.tests.test_web_shell import ASCII_STL, job_id, make_server, stl_bin, upload, wait  # noqa: F401


def cube_binary():
    import trimesh
    return trimesh.exchange.stl.export_stl(trimesh.creation.box(extents=(1, 1, 1)))


def cube_ascii():
    import trimesh
    return trimesh.exchange.stl.export_stl_ascii(trimesh.creation.box(extents=(1, 1, 1))).encode()


def test_non_stl_content_with_stl_name(make_server):
    base, st = make_server()
    for name, data in (("a.stl", b"%PDF-1.4\n" + b"x" * 300), ("b.stl", b"MZ" + b"\0" * 300),
                       ("c.stl", b"PK\x03\x04" + b"\0" * 300), ("d.stl", b"hello world " * 20)):
        assert upload(base, name, data)[0] == 400, name
    assert list(st.jobs_dir.iterdir()) == []


def test_non_stl_extensions(make_server):
    base, _ = make_server()
    for name in ("a.obj", "a.stl.exe", "a.stl.txt", "stl", ".stl.", "", "a.png"):
        assert upload(base, name, cube_binary())[0] == 400, name


def test_empty_and_tiny_files(make_server):
    base, st = make_server()
    for data in (b"", b"s", b"solid", b"\0" * 83, b"\0" * 84 + b"\0"):
        assert upload(base, "a.stl", data)[0] == 400, data
    assert list(st.jobs_dir.iterdir()) == []


def test_size_cap(make_server):
    base, st = make_server(max_upload_bytes=5000)
    assert wait(base, job_id(upload(base, "ok.stl", cube_binary())))["status"] == "done"  # under cap
    over = upload(base, "big.stl", stl_bin(200))  # 10084 bytes
    assert over[0] == 413


def test_size_cap_leaves_no_job_dir(make_server):
    import time
    base, st = make_server(max_upload_bytes=1000)
    assert upload(base, "big.stl", stl_bin(100))[0] == 413
    time.sleep(0.2)
    assert list(st.jobs_dir.iterdir()) == []
    assert upload(base, "ok.stl", stl_bin(1))[0] == 202  # slot was released


def test_huge_face_count(make_server):
    base, st = make_server(max_faces=10)
    assert wait(base, job_id(upload(base, "ok.stl", stl_bin(10))))["status"] == "done"
    r = upload(base, "many.stl", stl_bin(11))
    assert r[0] == 400 and b"too many" in r[1]


def test_header_claims_huge_count_but_file_is_small(make_server):
    """A 84-byte binary header claiming 4 billion triangles must be refused without allocating."""
    base, st = make_server()
    data = b"\0" * 80 + struct.pack("<I", 0xFFFFFFFF)
    assert upload(base, "lie.stl", data)[0] == 400
    data = b"\0" * 80 + struct.pack("<I", 2_000_001) + b"\0" * 50  # count and size disagree
    assert upload(base, "lie2.stl", data)[0] == 400
    assert list(st.jobs_dir.iterdir()) == []


@pytest.mark.parametrize("name", ["..\\..\\x.stl", "../../x.stl", "/etc/passwd.stl", "C:\\Windows\\x.stl",
                                  "a\x00.stl", "x.stl/../../y.stl", "con.stl", "a b;&calc.stl", "%2e%2e%2fx.stl"])
def test_path_trick_filenames(make_server, name):
    base, st = make_server()
    r = upload(base, name.replace("\x00", ""), cube_binary())
    assert r[0] in (202, 400)
    if r[0] == 202:
        jid = job_id(r)
        wait(base, jid)
        assert sorted(p.name for p in (st.jobs_dir / jid).iterdir()) == ["input.stl", "out", "runner.log"]
    assert not list(st.jobs_dir.parent.glob("*.stl"))
    assert not list(st.jobs_dir.parent.parent.glob("x.stl"))


def test_binary_and_ascii_real_cube_accepted(make_server):
    base, _ = make_server()
    assert wait(base, job_id(upload(base, "bin.stl", cube_binary())))["status"] == "done"
    assert wait(base, job_id(upload(base, "asc.stl", cube_ascii())))["status"] == "done"


def test_binary_stl_whose_header_starts_with_solid(make_server):
    """Common exporter quirk: binary file with 'solid' in the 80-byte header."""
    base, _ = make_server()
    data = bytearray(cube_binary())
    data[:5] = b"solid"
    assert wait(base, job_id(upload(base, "quirk.stl", bytes(data))))["status"] == "done"


def test_ascii_garbage_after_solid_rejected(make_server):
    base, st = make_server()
    assert upload(base, "a.stl", b"solid x\n" + b"not a facet\n" * 20)[0] == 400
    assert upload(base, "b.stl", b"solid x\nendsolid x\n")[0] == 400  # zero triangles
    assert list(st.jobs_dir.iterdir()) == []


def test_degenerate_and_nonfinite_binary(make_server):
    base, _ = make_server()
    nan = struct.pack("<12fH", 0, 0, 1, float("nan"), 0, 0, 1, 0, 0, 0, 1, 0, 0)
    assert upload(base, "nan.stl", b"\0" * 80 + struct.pack("<I", 1) + nan)[0] == 400
    flat = struct.pack("<12fH", 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    assert upload(base, "flat.stl", b"\0" * 80 + struct.pack("<I", 1) + flat)[0] == 400


def test_server_still_serves_after_all_rejections(make_server):
    base, _ = make_server(max_upload_bytes=2000)
    for data in (b"", b"x" * 100, stl_bin(100)):
        upload(base, "a.stl", data)
    assert wait(base, job_id(upload(base, "ok.stl", cube_binary())))["status"] == "done"
