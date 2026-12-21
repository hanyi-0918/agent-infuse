import json
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest

import danmaku_xml as dm


@pytest.mark.parametrize("name,data", [
    ("数组.json", '[{"time":1.5,"text":"甲","mode":"top","color":"#0000ff"}]'),
    ("逐行.jsonl", '{"time":1.5,"text":"甲","mode":5,"color":255}\n{"time":2,"text":"乙"}'),
    ("表格.csv", "time,text,mode,color\n1.5,甲,top,255\n"),
    ("弹弹.json", '{"comments":[{"p":"1.5,5,255,用户","m":"甲"}]}'),
    ("弹幕.xml", '<i><d p="1.5,5,25,255,0,0,0,0">甲</d></i>'),
])
def test_load(tmp_path, name, data):
    path = tmp_path / name
    path.write_text(data, encoding="utf-8")
    rows = dm.load(str(path))
    assert rows[0] == dm.Comment(1.5, "甲", dm.TOP, 255, id="0")
    if path.suffix == ".jsonl":
        assert rows[1] == dm.Comment(2, "乙", id="1")


@pytest.mark.parametrize("value,color", [
    (None, dm.WHITE), ("#abcDEF", 0xABCDEF), ("0xff00", 65280),
    ("255", 255), (0x1000001, 1),
])
def test_color(value, color):
    assert dm.parse_color(value) == color


@pytest.mark.parametrize("value,mode", [
    ("rtl", 1), (" TOP ", 5), ("bottom", 4), (4, 4), ("未知", 1),
])
def test_mode(value, mode):
    assert dm.parse_mode(value) == mode


def test_clean_escape():
    xml, stats = dm.build([dm.Comment(1, "甲\x00&<>\x08乙"), dm.Comment(2, "\x01")])
    assert stats["total"] == 1
    assert "甲&amp;&lt;&gt;乙" in xml
    assert ET.fromstring(xml).findtext("d") == "甲&<>乙"


def test_density():
    rows = [dm.Comment(second + n / 10, "甲", mode, likes=n)
            for second in (0, 1) for mode in (1, 4, 5) for n in range(4)]
    kept = dm.cap_density(rows, 2, 1)
    assert sorted((int(r.time), r.mode, r.likes) for r in kept) == [
        (s, mode, n) for s in (0, 1) for mode, n in [(1, 2), (1, 3), (4, 3), (5, 3)]
    ]


def test_like_floors():
    rows = [dm.Comment(i, "甲", likes=n) for i, n in enumerate([9, 10, 99, 100] + [0] * 196)]
    xml, stats = dm.build(rows)
    nodes = ET.fromstring(xml).findall("d")
    assert [d.text for d in nodes[:4]] == ["甲", "甲 👍10", "甲 👍99", "甲 👍100"]
    assert [int(d.get("p").split(",")[3]) for d in nodes[:4]] == [dm.WHITE] * 3 + [dm.GOLD]
    assert (stats["thumbs"], stats["gold"]) == (3, 1)


def test_like_percentiles():
    rows = [dm.Comment(i, "甲", likes=i) for i in range(200)]
    rows[-1].color = 255
    xml, stats = dm.build(rows)
    assert (stats["thumb_threshold"], stats["gold_threshold"]) == (190, 197)
    assert (stats["thumbs"], stats["gold"]) == (10, 2)
    assert ET.fromstring(xml).findall("d")[-1].get("p").split(",")[3] == "255"


def test_offset():
    xml, stats = dm.build([dm.Comment(t, "甲") for t in (3, 1, 2)], offset=-2)
    assert stats["dropped_before_start"] == 1
    assert [d.get("p").split(",")[0] for d in ET.fromstring(xml).iter("d")] == ["0.000", "1.000"]


def test_validate(tmp_path):
    path = tmp_path / "弹幕.xml"
    path.write_text('<i><d p="2,1,25,0"/><d p="1,4,25,0"/></i>', encoding="utf-8")
    assert dm.validate(str(path))["out_of_order"] == 1
    path.write_text("<x/>", encoding="utf-8")
    with pytest.raises(ValueError, match="根元素"):
        dm.validate(str(path))


def test_cli(tmp_path):
    def run(*args):
        return subprocess.run([sys.executable, dm.__file__, *args], capture_output=True, text=True)

    src = tmp_path / "数据.json"
    src.write_text('[{"time":1,"text":"甲"}]', encoding="utf-8")
    dst = tmp_path / "影片.xml"
    assert run("convert", src, dst).returncode == 0
    result = run("validate", dst)
    assert result.returncode == 0 and json.loads(result.stdout)["scroll"] == 1
    result = run("sidecar", dst.with_suffix(".mkv"))
    assert result.returncode == 0 and result.stdout.strip() == str(dst)
    dst.write_text("<x/>", encoding="utf-8")
    assert run("validate", dst).returncode == 1


def test_density_zero_scroll_keeps_fixed_cap():
    # 回归：--max-per-sec 0 只放开滚动弹幕，顶部 / 底部仍按 max_fixed 限制
    rows = [dm.Comment(1.1, f"滚动{i}") for i in range(9)]
    rows += [dm.Comment(1.2, f"顶部{i}", mode=dm.TOP, likes=i) for i in range(3)]
    kept = dm.cap_density(rows, 0, 1)
    assert sum(r.mode == dm.SCROLL for r in kept) == 9
    tops = [r for r in kept if r.mode == dm.TOP]
    assert len(tops) == 1 and tops[0].likes == 2
