#!/usr/bin/env python3
"""生成 README 里的三张示意图（SVG），数据都来自仓库里的真实代码：

  docs/images/crop-demo.svg       cropping.crop_box 算出的裁切框 vs 居中裁切
  docs/images/danmaku-demo.svg    把 danmaku/examples/sample.xml 某一时刻的弹幕画成一帧
  docs/images/seek-timeline.svg   拖进度条：有 / 没有 music-guard 的时间线

只用标准库：python3 docs/make_figures.py
"""
import os
import random
import sys
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "jellyfin-covers"))
import cropping  # noqa: E402

OUT = os.path.join(ROOT, "docs", "images")
FONT = "-apple-system, 'PingFang SC', 'Helvetica Neue', sans-serif"


def svg(w, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'font-family="{FONT}">\n{body}\n</svg>\n')


def text(x, y, s, size=14, fill="#1f2328", anchor="start", weight="normal"):
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
            f'font-weight="{weight}">{escape(s)}</text>')


# ------------------------------------------------------------------ 1. 裁切对比

def person(cx, top, scale, color):
    """简笔人物：头（圆）+ 身体。返回 (svg, 脸框)。"""
    r = 34 * scale
    head_cy = top + r
    body = (f'<circle cx="{cx}" cy="{head_cy}" r="{r}" fill="{color}" opacity="0.9"/>'
            f'<path d="M{cx - 70 * scale},{top + 260 * scale} Q{cx},{top + 40 * scale} '
            f'{cx + 70 * scale},{top + 260 * scale} Z" fill="{color}" opacity="0.55"/>')
    face = (cx - r * 0.8, head_cy - r * 0.75, r * 1.6, r * 1.6)
    return body, face


def crop_demo():
    W, H = 600, 600                       # 一张竖着拍的截图（1:1 方便展示）
    parts, faces = [], []
    for cx, top, sc, col in [(230, 40, 1.0, "#0969da"), (390, 70, 0.9, "#8250df")]:
        b, f = person(cx, top, sc, col)
        parts.append(b)
        faces.append(f)
    scene = "".join(parts)

    naive_h = W / cropping.COVER
    naive = (0, (H - naive_h) / 2, W, (H + naive_h) / 2)
    smart = cropping.crop_box(W, H, cropping.COVER, cropping.union(faces))

    def panel(ox, title, box, ok):
        x0, y0, x1, y1 = box
        col = "#1a7f37" if ok else "#cf222e"
        g = [f'<g transform="translate({ox},70)">',
             f'<rect width="{W}" height="{H}" fill="#f6f8fa" stroke="#d0d7de"/>',
             scene,
             "".join(f'<rect x="{fx}" y="{fy}" width="{fw}" height="{fh}" fill="none" '
                     f'stroke="#1a7f37" stroke-dasharray="5 4" stroke-width="2"/>' for fx, fy, fw, fh in faces) if ok else "",
             f'<rect x="0" y="0" width="{W}" height="{y0}" fill="#000" opacity="0.45"/>',
             f'<rect x="0" y="{y1}" width="{W}" height="{H - y1}" fill="#000" opacity="0.45"/>',
             f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" fill="none" stroke="{col}" stroke-width="4"/>',
             "</g>",
             text(ox, 52, title, 20, col, weight="bold")]
        return "".join(g)

    body = [f'<rect width="1320" height="760" fill="#ffffff"/>',
            panel(40, "✗ 直接上传：从正中间裁成 16:9，头顶被切掉", naive, False),
            panel(680, "✓ rotate_covers：按人脸裁成 16:9，头完整", smart, True),
            text(40, 720, "暗色部分是被裁掉的区域。右图的绿色虚线是 macOS Vision 找到的人脸框；"
                 "裁切框由 cropping.crop_box() 算出：所有人脸的外接框水平居中，脸放在框高 38% 处，头顶至少留 0.6 个脸高。",
                 14, "#57606a"),
            text(40, 744, f"本图由 docs/make_figures.py 用真实代码生成：居中裁切 {tuple(int(v) for v in naive)}，"
                 f"人脸感知裁切 {smart}。", 13, "#8c959f")]
    return svg(1320, 760, "".join(body))


# ------------------------------------------------------------------ 2. 弹幕效果

def danmaku_demo():
    W, H = 1280, 720
    root = ET.parse(os.path.join(ROOT, "danmaku", "examples", "sample.xml")).getroot()
    now, speed, lane_h = 32.4, 160.0, 34       # 当前时刻、滚动速度(px/s)、行高
    area = int(H * 0.30 / lane_h)              # 只用上方 30% 显示区域（和 Infuse 里的设置一样）
    rows = []
    for d in root.iter("d"):
        p = d.get("p").split(",")
        rows.append((float(p[0]), int(p[1]), int(p[3]), d.text or ""))
    body = [f'<defs><clipPath id="screen"><rect width="{W}" height="{H}" rx="14"/></clipPath></defs>',
            f'<g clip-path="url(#screen)">',
            f'<rect width="{W}" height="{H}" rx="14" fill="#0d1117"/>',
            # 抽象画面：远山 + 地平线
            f'<path d="M0,520 L220,380 L420,470 L640,330 L900,480 L1080,400 L1280,500 L1280,720 L0,720 Z" fill="#161b22"/>',
            f'<path d="M0,600 L1280,560 L1280,720 L0,720 Z" fill="#1c2333"/>',
            f'<rect x="0" y="0" width="{W}" height="{area * lane_h + 20}" fill="#ffffff" opacity="0.03"/>',
            f'<line x1="0" y1="{area * lane_h + 20}" x2="{W}" y2="{area * lane_h + 20}" stroke="#30363d" stroke-dasharray="6 6"/>',
            text(W - 20, area * lane_h + 40, "↑ 显示区域 30%（Infuse 设置）", 12, "#6e7681", "end")]
    lanes_free = [1e9] + [-1e9] * (area - 1)   # 第 0 行留给顶部固定弹幕
    random.seed(3)
    for t, mode, color, s in sorted(rows):
        if mode == 1 and now - 7 < t <= now:
            x = W - (now - t) * speed
            width = len(s) * 22
            lane = next((i for i, free in enumerate(lanes_free) if free < x and x < W), None)
            if lane is None:
                continue
            lanes_free[lane] = x + width + 30
            y = 40 + lane * lane_h
            hexcol = f"#{color:06X}"
            body.append(text(x, y, s, 22, hexcol, weight="bold" if color != 0xFFFFFF else "normal"))
        elif mode in (4, 5) and now - 4 < t <= now:
            y = 40 if mode == 5 else H - 80
            body.append(text(W / 2, y, s, 22, f"#{color:06X}", "middle", "bold"))
    # 播放条
    body += [f'<rect x="40" y="{H - 34}" width="{W - 80}" height="6" rx="3" fill="#30363d"/>',
             f'<rect x="40" y="{H - 34}" width="{(W - 80) * now / 60}" height="6" rx="3" fill="#2f81f7"/>',
             f'<circle cx="{40 + (W - 80) * now / 60}" cy="{H - 31}" r="9" fill="#ffffff"/>',
             text(40, H - 46, f"0:{int(now):02d} / 1:00 · 示例数据：danmaku/examples/sample.xml", 13, "#8b949e"),
             "</g>"]
    legend = [f'<rect x="{W}" width="300" height="{H}" fill="#ffffff"/>', text(W + 30, 60, "图例", 16, "#1f2328", weight="bold"),
              text(W + 30, 95, "白色：普通滚动弹幕", 14),
              text(W + 30, 125, "金色：点赞前 1.5% 的白色弹幕", 14, "#9a6700"),
              text(W + 30, 155, "末尾 👍N：点赞前 5%", 14),
              text(W + 30, 185, "居中：顶部 / 底部固定弹幕", 14),
              text(W + 30, 215, "每秒最多 5 条滚动 + 顶底各 1 条", 14),
              text(W + 30, 260, "这是示意图，不是 Infuse 截图：", 13, "#57606a"),
              text(W + 30, 280, "真实字体、速度、区域由 Infuse", 13, "#57606a"),
              text(W + 30, 300, "播放器 ⚙️ → 弹幕 设置决定。", 13, "#57606a")]
    return svg(W + 300, H, "".join(body) + "".join(legend))


# ------------------------------------------------------------------ 3. 时间线

def seek_timeline():
    W, H = 1180, 300
    px = 40                                   # 每秒像素
    x0 = 160

    def lane(y, label, segs):
        g = [text(20, y + 22, label, 15, "#1f2328", weight="bold")]
        for start, end, col, s in segs:
            g.append(f'<rect x="{x0 + start * px}" y="{y}" width="{(end - start) * px}" height="34" rx="6" fill="{col}"/>')
            g.append(text(x0 + (start + end) / 2 * px, y + 22, s, 13, "#ffffff", "middle", "bold"))
        return "".join(g)

    body = [f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
            text(20, 34, "用鼠标拖进度条，松手之后发生了什么", 18, weight="bold"),
            lane(70, "没有 music-guard", [(0, 1.4, "#0969da", "松手"),
                                          (1.4, 20.6, "#cf222e", "主线程等「音乐」App 回答…画面定住、鼠标转圈（约 20 秒）"),
                                          (20.6, 22.4, "#1a7f37", "跳过去")]),
            lane(140, "有 music-guard", [(0, 1.4, "#0969da", "松手"), (1.4, 3.2, "#1a7f37", "跳过去")]),
            lane(210, "键盘 ← →", [(0, 1.4, "#0969da", "按键"), (1.4, 3.2, "#1a7f37", "跳过去")])]
    for s in range(0, 25, 2):
        body.append(f'<line x1="{x0 + s * px}" y1="262" x2="{x0 + s * px}" y2="268" stroke="#8c959f"/>')
        body.append(text(x0 + s * px, 284, f"{s}s", 11, "#8c959f", "middle"))
    body.append(f'<line x1="{x0}" y1="262" x2="{x0 + 24 * px}" y2="262" stroke="#8c959f"/>')
    return svg(W, H, "".join(body))


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for name, fn in [("crop-demo.svg", crop_demo), ("danmaku-demo.svg", danmaku_demo),
                     ("seek-timeline.svg", seek_timeline)]:
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            f.write(fn())
        print("写好", os.path.join("docs", "images", name))
