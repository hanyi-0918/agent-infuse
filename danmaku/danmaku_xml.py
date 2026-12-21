#!/usr/bin/env python3
"""把通用格式的弹幕转成 B 站 XML，让 Infuse 当「原生弹幕」显示。

只做格式转换，不含任何抓取代码：输入是你已经合法拿到的弹幕数据。

支持的输入（按扩展名 / 内容自动判断）：
  - 通用 JSON 数组或 JSON Lines：每条 {"time": 秒, "text": "...", "mode": "scroll|top|bottom",
    "color": "#RRGGBB" 或十进制整数, "likes": 整数}，只有 time 和 text 是必填
  - CSV：表头 time,text[,mode,color,likes]
  - 弹弹play 的公开 JSON：{"comments": [{"p": "秒,模式,颜色,用户", "m": "文字"}]}
  - 已有的 B 站 XML（用来平移时间、限密度、重新校验）

子命令：
  convert IN OUT   转换。--offset 秒（负数 = 视频剪掉了片头，弹幕整体提前）
                   --max-per-sec N 每秒最多 N 条滚动弹幕（默认 5，0 = 不限）
                   --max-fixed N   每秒顶部 / 底部固定弹幕各最多 N 条（默认 1，0 = 不限）
                   --no-likes      不加 👍、不改金色
  validate FILE    校验一个 B 站 XML：能不能解析、有没有非法控制字符、各类条数
  sidecar VIDEO    打印 Infuse 会去找的弹幕文件名（同目录、同名、扩展名 .xml）

只用 Python 标准库，Python 3.9+。
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from xml.sax.saxutils import escape

# XML 1.0 不允许的字符。弹幕原文里偶尔混着 \x00、\x08，留着的话
# 整个文件都会解析失败，Infuse 会把这一集的弹幕全部丢掉。
BAD_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")

SCROLL, BOTTOM, TOP = 1, 4, 5          # B 站 / 弹弹play 共用的模式编号
MODE_NAMES = {"scroll": SCROLL, "rtl": SCROLL, "top": TOP, "bottom": BOTTOM,
              "1": SCROLL, "4": BOTTOM, "5": TOP}
WHITE, GOLD = 0xFFFFFF, 0xFFD500
FONT_SIZE = 25                          # B 站默认字号；Infuse 用自己的字号设置，这个值基本不影响显示

# 点赞规则：按「百分位」而不是固定数值定门槛，这样不同来源（有的平台点赞数天然大十倍）
# 标出来的 👍 密度差不多。
THUMB_TOP, THUMB_MIN = 0.05, 10        # 前 5% 且 ≥10 赞：末尾加 " 👍N"
GOLD_TOP, GOLD_MIN = 0.015, 100        # 前 1.5% 且 ≥100 赞：白色的改成金色


@dataclass
class Comment:
    time: float
    text: str
    mode: int = SCROLL
    color: int = WHITE
    likes: int = 0
    id: str = ""
    ctime: int = 0          # 发送时间（Unix 秒），没有就是 0


# ---------------------------------------------------------------- 解析输入

def parse_color(v) -> int:
    if v is None or v == "":
        return WHITE
    if isinstance(v, int):
        return v & 0xFFFFFF
    s = str(v).strip().strip('"')
    if s.startswith("#"):
        return int(s[1:7], 16)
    if s.lower().startswith("0x"):
        return int(s, 16) & 0xFFFFFF
    return int(float(s)) & 0xFFFFFF


def parse_mode(v) -> int:
    if v is None or v == "":
        return SCROLL
    return MODE_NAMES.get(str(v).strip().lower(), SCROLL)


def from_record(r: dict, i: int) -> Comment:
    return Comment(
        time=float(r["time"]),
        text=str(r.get("text", "")),
        mode=parse_mode(r.get("mode")),
        color=parse_color(r.get("color")),
        likes=int(float(r.get("likes") or 0)),
        id=str(r.get("id") or i),
        ctime=int(float(r.get("ctime") or 0)),
    )


def load(path: str) -> list[Comment]:
    raw = open(path, "rb").read().decode("utf-8-sig")
    head = raw.lstrip()[:200]
    ext = os.path.splitext(path)[1].lower()

    if head.startswith("<"):                                   # B 站 XML
        root = ET.fromstring(BAD_CHARS.sub("", raw))
        out = []
        for i, d in enumerate(root.iter("d")):
            p = (d.get("p") or "").split(",")
            out.append(Comment(time=float(p[0]), text=d.text or "",
                               mode=int(p[1]) if len(p) > 1 else SCROLL,
                               color=int(p[3]) if len(p) > 3 else WHITE,
                               ctime=int(p[4]) if len(p) > 4 and p[4].isdigit() else 0,
                               id=p[7] if len(p) > 7 else str(i)))
        return out

    if ext == ".csv":
        return [from_record(r, i) for i, r in enumerate(csv.DictReader(io.StringIO(raw)))]

    if head.startswith("{") and '"comments"' in raw[:2000]:   # 弹弹play
        out = []
        for i, c in enumerate(json.loads(raw)["comments"]):
            p = str(c["p"]).split(",")
            out.append(Comment(time=float(p[0]), text=c.get("m", ""),
                               mode=int(p[1]) if len(p) > 1 else SCROLL,
                               color=int(p[2]) if len(p) > 2 else WHITE,
                               id=str(c.get("cid", i))))
        return out

    if head.startswith("["):                                   # JSON 数组
        return [from_record(r, i) for i, r in enumerate(json.loads(raw))]

    # JSON Lines
    return [from_record(json.loads(l), i) for i, l in enumerate(raw.splitlines()) if l.strip()]


# ---------------------------------------------------------------- 加工

def clean_text(s: str) -> str:
    return BAD_CHARS.sub("", s.replace("\r", " ").replace("\n", " ")).strip()


def cap_density(rows: list[Comment], max_per_sec: int, max_fixed: int = 1) -> list[Comment]:
    """每一秒、每种模式分一桶：滚动最多 max_per_sec 条，顶部 / 底部各最多 max_fixed 条。
    超了就留点赞多的。弹幕最密的段落（片头、名场面）一秒能有十几二十条，
    不限的话会把 Infuse 设好的显示区域塞满，字叠在一起看不清。"""
    if not max_per_sec and not max_fixed:
        return rows
    big = 10 ** 9                                  # 0 = 这一类不限
    lim_scroll, lim_fixed = max_per_sec or big, max_fixed or big
    buckets: dict[tuple[int, int], list[Comment]] = {}
    for r in rows:
        buckets.setdefault((int(r.time), r.mode), []).append(r)
    keep = []
    for (_, mode), b in buckets.items():
        b.sort(key=lambda r: -r.likes)          # sort 是稳定的：同赞数保持原顺序
        keep += b[: lim_scroll if mode == SCROLL else lim_fixed]
    return keep


def percentile_threshold(values: list[int], top: float, floor: int) -> int:
    if not values:
        return floor
    v = sorted(values, reverse=True)
    return max(floor, v[max(0, int(len(v) * top) - 1)])


def build(rows: list[Comment], offset: float = 0.0, max_per_sec: int = 5,
          max_fixed: int = 1, likes: bool = True) -> tuple[str, dict]:
    rows = [Comment(**{**r.__dict__, "text": clean_text(r.text)}) for r in rows]
    rows = [r for r in rows if r.text]
    # 门槛用「限密度之前」的点赞分布算，和原来的热度一致
    ups = [r.likes for r in rows]
    th_thumb = percentile_threshold(ups, THUMB_TOP, THUMB_MIN)
    th_gold = percentile_threshold(ups, GOLD_TOP, GOLD_MIN)
    rows = cap_density(rows, max_per_sec, max_fixed)

    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             "<i><chatserver>chat.bilibili.com</chatserver><chatid>0</chatid><source>k-v</source>"]
    thumbs = gold = dropped_neg = 0
    kept_rows = []
    for r in sorted(rows, key=lambda r: r.time):
        t = r.time + offset
        if t < 0:                     # 平移后落到视频开始之前的，丢掉
            dropped_neg += 1
            continue
        kept_rows.append(r)
        text, color = r.text, r.color
        if likes and r.likes >= th_thumb and r.likes > 0:
            text += f" 👍{r.likes}"
            thumbs += 1
        if likes and r.likes >= th_gold and r.likes > 0 and color == WHITE:
            color = GOLD
            gold += 1
        rid = re.sub(r"[^0-9A-Za-z_-]", "", r.id) or "0"
        p = f"{t:.3f},{r.mode},{FONT_SIZE},{color},{r.ctime},0,0,{rid}"
        lines.append(f'<d p="{p}">{escape(text)}</d>')
    lines.append("</i>")
    stats = dict(total=len(kept_rows), thumbs=thumbs, gold=gold, dropped_before_start=dropped_neg,
                 top=sum(r.mode == TOP for r in kept_rows), bottom=sum(r.mode == BOTTOM for r in kept_rows),
                 colored=sum(r.color != WHITE for r in kept_rows),
                 thumb_threshold=th_thumb, gold_threshold=th_gold)
    return "\n".join(lines) + "\n", stats


# ---------------------------------------------------------------- 校验

def validate(path: str) -> dict:
    raw = open(path, "rb").read().decode("utf-8")
    bad = len(BAD_CHARS.findall(raw))
    root = ET.fromstring(raw)            # 解析失败会直接抛异常
    if root.tag != "i":
        raise ValueError(f"根元素应该是 <i>，现在是 <{root.tag}>")
    n = {SCROLL: 0, TOP: 0, BOTTOM: 0}
    other = 0
    last = -1.0
    unsorted = 0
    for d in root.iter("d"):
        p = (d.get("p") or "").split(",")
        if len(p) < 4:
            raise ValueError(f"p 属性少于 4 段：{d.get('p')!r}")
        t, mode = float(p[0]), int(p[1])
        if t < last:
            unsorted += 1
        last = t
        if mode in n:
            n[mode] += 1
        else:
            other += 1
    return dict(ok=bad == 0, bad_chars=bad, scroll=n[SCROLL], top=n[TOP], bottom=n[BOTTOM],
                other_modes=other, out_of_order=unsorted)


# ---------------------------------------------------------------- 命令行

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("convert", help="通用 JSON / CSV / 弹弹play / B 站 XML → B 站 XML")
    c.add_argument("input")
    c.add_argument("output")
    c.add_argument("--offset", type=float, default=0.0)
    c.add_argument("--max-per-sec", type=int, default=5)
    c.add_argument("--max-fixed", type=int, default=1)
    c.add_argument("--no-likes", action="store_true")
    v = sub.add_parser("validate", help="校验 B 站 XML")
    v.add_argument("file")
    s = sub.add_parser("sidecar", help="打印视频对应的弹幕文件名")
    s.add_argument("video")
    a = ap.parse_args(argv)

    if a.cmd == "convert":
        xml, st = build(load(a.input), a.offset, a.max_per_sec, a.max_fixed, not a.no_likes)
        with open(a.output, "w", encoding="utf-8") as f:
            f.write(xml)
        validate(a.output)
        print(json.dumps({"output": a.output, **st}, ensure_ascii=False))
        return 0
    if a.cmd == "validate":
        try:
            r = validate(a.file)
        except (ET.ParseError, ValueError) as e:
            print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
            return 1
        print(json.dumps(r, ensure_ascii=False))
        return 0 if r["ok"] else 1
    if a.cmd == "sidecar":
        print(os.path.splitext(a.video)[0] + ".xml")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
