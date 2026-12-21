import pytest

import mirror_tree as mirror


@pytest.fixture
def paths(tmp_path):
    src = tmp_path / "源"
    src.mkdir()
    return src, tmp_path / "镜像"


def test_links(paths):
    src, dst = paths
    for name in ("影片-trailer.MKV", "影片-trailer.zh.srt", "说明.txt", ".隐藏.mp4"):
        (src / name).touch()
    assert mirror.main([str(src), str(dst)]) == 0
    assert {p.name for p in dst.iterdir()} == {"影片 trailer.MKV", "影片 trailer.zh.srt"}
    for link in dst.iterdir():
        assert link.is_symlink()
        assert link.readlink() == src / link.name.replace(" ", "-")


def test_incremental_cleanup(paths):
    src, dst = paths
    video = src / "节目" / "第一季" / "第一集.mp4"
    video.parent.mkdir(parents=True)
    video.touch()
    (src / "保留.mkv").touch()
    args = (str(src), str(dst), mirror.VIDEO, False)
    assert mirror.sync(*args)["added"] == 2
    link = dst / video.relative_to(src)
    assert link.is_symlink()
    video.unlink()
    (src / "新增.mov").touch()
    note = dst / "笔记.txt"
    note.write_text("保留", encoding="utf-8")
    stats = mirror.sync(*args)
    assert (stats["added"], stats["removed"], stats["unchanged"]) == (1, 1, 1)
    assert not link.is_symlink() and not (dst / "节目").exists()
    assert (dst / "新增.mov").is_symlink()
    assert note.read_text(encoding="utf-8") == "保留"


def test_missing_source(paths):
    src, dst = paths
    assert mirror.main([str(src / "不存在"), str(dst)]) == 1
    assert not dst.exists()


def test_nested_mirror(paths):
    src, _ = paths
    assert mirror.main([str(src), str(src / "镜像")]) == 2
    assert not (src / "镜像").exists()


def test_regular_file_in_mirror_is_skipped(paths, capsys):
    # 回归：影子目录里已有同名普通文件时跳过，不中断整个同步
    src, dst = paths
    (src / "a.mp4").touch()
    (src / "b.mp4").touch()
    dst.mkdir()
    (dst / "a.mp4").write_text("我自己的文件")
    result = mirror.sync(str(src), str(dst), mirror.VIDEO, False)
    assert result["skipped"] == 1
    assert (dst / "a.mp4").read_text() == "我自己的文件"
    assert (dst / "b.mp4").is_symlink()


def test_unreadable_source_dir_keeps_old_links(paths, monkeypatch):
    # 回归：某个源子目录这次读不了，它下面的旧链接不能被当成过期删掉
    src, dst = paths
    (src / "子").mkdir()
    (src / "子" / "a.mp4").touch()
    mirror.sync(str(src), str(dst), mirror.VIDEO, False)
    real_listdir = mirror.os.listdir

    def flaky(path):
        if str(path) == str(src / "子"):
            raise PermissionError("暂时读不了")
        return real_listdir(path)

    monkeypatch.setattr(mirror.os, "listdir", flaky)
    result = mirror.sync(str(src), str(dst), mirror.VIDEO, False)
    monkeypatch.setattr(mirror.os, "listdir", real_listdir)
    assert result["removed"] == 0 and result["unreadable_dirs"] == 1
    assert (dst / "子" / "a.mp4").is_symlink()
