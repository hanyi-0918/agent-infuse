#!/usr/bin/env python3
"""把一个「目录类型报错」的文件夹，镜像成一棵由符号链接组成的影子目录。

背景：macOS 上用第三方 NTFS 驱动挂载的移动硬盘，读目录时（readdir 返回的 d_type）
可能把子文件夹报成普通文件。Finder 里看着一切正常，但 Jellyfin 这类按 d_type
遍历目录的程序会把文件夹当成文件跳过，于是扫不出东西。

办法：在本机 APFS 上建一棵影子目录：文件夹是真的文件夹，视频和字幕是指向硬盘的
符号链接。媒体服务器扫影子目录即可。硬盘上的东西一个字节都不写、不改名、不移动。

这里判断「是不是文件夹」一律用 os.stat()（会真正去问文件系统），不用 d_type。

用法：
  python3 mirror_tree.py SOURCE MIRROR [--dry-run] [--ext .mp4 .mkv ...]

再跑一次就是增量同步：新文件补链接，源里已经没有的链接删掉，空文件夹删掉。
只删 MIRROR 里的符号链接和空文件夹，不碰 MIRROR 里的普通文件。
"""
from __future__ import annotations

import argparse
import os
import re
import stat
import sys

VIDEO = {".mp4", ".mkv", ".mov", ".m4v", ".avi", ".wmv", ".ts", ".webm", ".mpg", ".mpeg", ".flv"}
SIDECAR = {".srt", ".ass", ".ssa", ".vtt", ".sub", ".idx", ".xml", ".nfo"}

# Jellyfin 会把文件名以 -trailer、-sample、-clip 等结尾的视频当成「花絮」藏起来。
# 影子目录里的链接名把这个 "-" 换成空格，硬盘上的原文件名不动。
EXTRA_SUFFIX = re.compile(r"-(trailer|sample|scene|clip|interview|behindthescenes|deleted|deletedscene"
                          r"|featurette|short|other|extra)(?=\.[^/]*$)", re.I)


def link_name(name: str) -> str:
    return EXTRA_SUFFIX.sub(lambda m: " " + m.group(1), name)


def is_dir(path: str) -> bool:
    try:
        return stat.S_ISDIR(os.stat(path).st_mode)
    except OSError:
        return False


def wanted(src_root: str, exts: set[str]) -> tuple[dict[str, str], list[str]]:
    """返回 ({影子目录里的相对路径: 源文件绝对路径}, [读不了的源子目录的相对路径])。"""
    out: dict[str, str] = {}
    unreadable: list[str] = []

    def walk(src: str, rel: str):
        try:
            names = os.listdir(src)
        except OSError as e:
            print(f"跳过读不了的目录 {src}：{e}", file=sys.stderr)
            unreadable.append(rel)
            return
        for n in sorted(names):
            if n.startswith("."):
                continue
            p = os.path.join(src, n)
            if is_dir(p):
                walk(p, os.path.join(rel, n))
            elif os.path.splitext(n)[1].lower() in exts:
                out[os.path.join(rel, link_name(n))] = p

    walk(src_root, "")
    return out, unreadable


def sync(src_root: str, mirror: str, exts: set[str], dry: bool) -> dict:
    want, unreadable = wanted(src_root, exts)
    added = removed = kept = skipped = 0

    def under_unreadable(rel: str) -> bool:
        # 这次没读到的目录，里面的旧链接先留着（可能只是暂时读不了），别当成过期删掉
        return any(u == "" or rel == u or rel.startswith(u + os.sep) for u in unreadable)

    for rel, target in want.items():
        dst = os.path.join(mirror, rel)
        if os.path.islink(dst) and os.readlink(dst) == target:
            kept += 1
            continue
        if os.path.lexists(dst) and not os.path.islink(dst):
            print(f"影子目录里已有同名的普通文件，跳过：{dst}", file=sys.stderr)
            skipped += 1
            continue
        added += 1
        if dry:
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.islink(dst):
            os.remove(dst)
        os.symlink(target, dst)
    # 删掉源里已经没有的链接，然后删空文件夹（自底向上）
    if os.path.isdir(mirror):
        for d, dirs, files in os.walk(mirror, topdown=False):
            for f in files:
                p = os.path.join(d, f)
                rel = os.path.relpath(p, mirror)
                if os.path.islink(p) and rel not in want and not under_unreadable(rel):
                    removed += 1
                    if not dry:
                        os.remove(p)
            if d != mirror and not dry and not os.listdir(d):
                os.rmdir(d)
    return dict(links=len(want), added=added, removed=removed, unchanged=kept, skipped=skipped,
                unreadable_dirs=len(unreadable), dry_run=dry)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="用符号链接镜像一个目录树（应对 NTFS 驱动的 d_type 问题）")
    ap.add_argument("source")
    ap.add_argument("mirror")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--ext", nargs="*", help="只镜像这些扩展名（默认：常见视频 + 字幕/弹幕/nfo）")
    a = ap.parse_args(argv)
    src, mirror = os.path.abspath(a.source), os.path.abspath(a.mirror)
    if not is_dir(src):
        print(f"源目录不存在或没挂载：{src}，什么都没做", file=sys.stderr)
        return 1
    if mirror == src or mirror.startswith(src + os.sep):
        print("影子目录不能放在源目录里面", file=sys.stderr)
        return 2
    exts = {e.lower() if e.startswith(".") else "." + e.lower() for e in a.ext} if a.ext else VIDEO | SIDECAR
    print(sync(src, mirror, exts, a.dry_run))
    return 0


if __name__ == "__main__":
    sys.exit(main())
