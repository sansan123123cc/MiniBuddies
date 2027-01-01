import json
import os
from unittest.mock import patch

from minibuddies import charindex


def make(root, name, label="이름", frames=None, **extra):
    d = root / name
    d.mkdir(parents=True)
    (d / "0.png").write_bytes(b"x")
    (d / "name.txt").write_text(label, encoding="utf-8")
    (d / "meta.json").write_text(json.dumps({"frames": frames or {"0": {"left": 0.1}}, **extra}), encoding="utf-8")
    return d


def read(root, home):
    with patch.object(charindex, "MCP_HOME", str(home)):
        rows, fresh = charindex.read_chars(str(root))
    return {n: r for n, _, r in rows}, fresh


def test_second_start_reads_nothing_and_matches(tmp_path):
    chars, home = tmp_path / "chars", tmp_path / "home"
    make(chars, "a", "가", scale=1.5, cycles={"walk": [0], "bad": ["x"]}, stay=True)
    make(chars, "b", "나")
    make(chars, "_scenes")
    first, n1 = read(chars, home)
    second, n2 = read(chars, home)
    assert (n1, n2) == (2, 0)
    assert first == second
    assert first["a"]["scale"] == 1.5 and first["a"]["cycles"] == {"walk": [0]} and first["a"]["extra"] == {"stay": True}


def test_changed_added_removed(tmp_path):
    chars, home = tmp_path / "chars", tmp_path / "home"
    a = make(chars, "a", "가"); b = make(chars, "b", "나")
    read(chars, home)
    (a / "name.txt").write_text("새 이름", encoding="utf-8")
    make(chars, "c", "다")
    for f in b.iterdir():
        f.unlink()
    b.rmdir()
    got, fresh = read(chars, home)
    assert fresh == 2 and set(got) == {"a", "c"} and got["a"]["label"] == "새 이름"
    assert read(chars, home)[1] == 0


def test_broken_index_and_broken_meta(tmp_path):
    chars, home = tmp_path / "chars", tmp_path / "home"
    a = make(chars, "a", "가")
    read(chars, home)
    (home / "chars_index.json").write_text("{깨짐", encoding="utf-8")
    assert read(chars, home)[1] == 1
    (a / "meta.json").write_text("{", encoding="utf-8")
    got, _ = read(chars, home)
    assert got["a"]["frames"] == {} and got["a"]["label"] == "가"
    assert read(chars, home)[1] == 1                  # 깨진 건 기억하지 않고 매번 다시 봄


def test_unwritable_home_still_works(tmp_path):
    chars = tmp_path / "chars"
    make(chars, "a", "가")
    blocker = tmp_path / "file"; blocker.write_text("x")
    assert set(read(chars, blocker / "x")[0]) == {"a"}
    assert not os.path.exists(blocker / "x")
