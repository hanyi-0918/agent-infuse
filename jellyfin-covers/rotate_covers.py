#!/usr/bin/env python3
"""每晚给 Jellyfin 换一批封面：随机截帧 → 找人脸 → 16:9 裁切保住头 → 上传。

适合「没有官方海报」的媒体库：家庭录像、课程录屏、比赛录像、自己剪的片段……
Jellyfin 默认只在入库时截一帧当封面，常常截到黑屏或转场；时间久了也看腻。
这个脚本每次运行时：

  1. 媒体库封面：每个库随机挑一个视频，试截几帧，挑最好的一帧（有大小合适的人脸、
     不太暗），裁成 16:9，可选在正中间写上库名，上传为库的封面。
  2. 单个条目：每部片子（默认 Movie 类型）随机截几帧挑最好的，裁成 16:9，
     同时设为它的封面（Primary）和背景（Backdrop）。

你手动挑过、想一直保留的封面，写进配置里的 keep_libraries / keep_items，脚本不会碰。
全部在本机完成：ffmpeg 截帧、macOS Vision 找人脸，不联网刮削。

用法：
  python3 rotate_covers.py --config config.toml [--dry-run --preview DIR]
                           [--only 库名 ...] [--libraries-only | --items-only] [--limit N]

依赖：Python 3.11+（tomllib）、Pillow、ffmpeg/ffprobe；找人脸需要 macOS（Vision）。
在别的系统上可以把 faces.enabled 设成 false，退化为「挑亮度合适的一帧、从顶部裁」。
"""
from __future__ import annotations

import argparse
import base64
import datetime
import io
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cropping  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULTS = {
    "jellyfin": {"url": "http://localhost:8096", "api_key_env": "JELLYFIN_API_KEY", "api_key_file": ""},
    "rotate": {
        "libraries": [], "exclude_libraries": [], "keep_libraries": [], "keep_items": [],
        "item_types": ["Movie"], "library_tries": 4, "item_tries": 3, "workers": 3,
        "min_duration": 20, "frame_window": [0.12, 0.85], "min_brightness": 35,
        "label_library_covers": True, "labels": {}, "history_file": "~/.local/state/agent-infuse/cover_history.json",
        "log_file": "~/.local/state/agent-infuse/rotate_covers.log",
    },
    "faces": {"enabled": True, "facebox": "facebox", "good_area": [0.01, 0.25]},
    "tools": {"ffmpeg": "ffmpeg", "ffprobe": "ffprobe"},
    "label": {"font": "/System/Library/Fonts/SFNS.ttf", "cjk_fonts": [
        "/System/Library/Fonts/Hiragino Sans GB.ttc", "/System/Library/Fonts/STHeiti Medium.ttc"],
        "height_ratio": 0.24},
}


# ---------------------------------------------------------------- 配置与日志

def load_config(path: str | None) -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))
    if path:
        with open(path, "rb") as f:
            user = tomllib.load(f)
        for section, values in user.items():
            cfg.setdefault(section, {}).update(values)
    return cfg


def api_key(cfg: dict) -> str:
    j = cfg["jellyfin"]
    key = os.environ.get(j.get("api_key_env") or "", "")
    if not key and j.get("api_key_file"):
        with open(os.path.expanduser(j["api_key_file"])) as f:
            key = f.read().strip()
    if not key:
        sys.exit(f"没有 Jellyfin API 密钥：设环境变量 {j.get('api_key_env')}，或在配置里写 api_key_file")
    return key


class Log:
    def __init__(self, path: str):
        self.path = os.path.expanduser(path)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.lock = threading.Lock()

    def __call__(self, msg: str):
        line = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
        with self.lock:
            print(line, flush=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(line + "\n")


# ---------------------------------------------------------------- Jellyfin

class Jellyfin:
    def __init__(self, url: str, key: str):
        self.url, self.key = url.rstrip("/"), key

    def call(self, method: str, path: str, data: bytes | None = None, ctype: str | None = None):
        req = urllib.request.Request(self.url + path, method=method, data=data)
        req.add_header("Authorization", f'MediaBrowser Token="{self.key}"')
        if ctype:
            req.add_header("Content-Type", ctype)
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read()
            if body and r.headers.get_content_type() == "application/json":
                return json.loads(body)
            return body

    def libraries(self) -> list[dict]:
        return self.call("GET", "/Library/VirtualFolders")

    def items(self, parent_id: str | None, types: list[str]) -> list[dict]:
        q = {"Recursive": "true", "IncludeItemTypes": ",".join(types), "Fields": "Path", "Limit": "100000"}
        if parent_id:
            q["ParentId"] = parent_id
        return self.call("GET", "/Items?" + urllib.parse.urlencode(q)).get("Items", [])

    def upload(self, item_id: str, jpeg: bytes, kind: str = "Primary"):
        if kind == "Backdrop":                 # 背景可以有多张：先删第一张，保持只有一张
            try:
                self.call("DELETE", f"/Items/{item_id}/Images/Backdrop/0")
            except urllib.error.HTTPError:
                pass
        self.call("POST", f"/Items/{item_id}/Images/{kind}", base64.b64encode(jpeg), "image/jpeg")


# ---------------------------------------------------------------- 截帧与打分

class Frames:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.ffmpeg = cfg["tools"]["ffmpeg"]
        self.ffprobe = cfg["tools"]["ffprobe"]
        fb = cfg["faces"]["facebox"]
        self.facebox = fb if os.path.isabs(fb) else os.path.join(HERE, fb)
        self.faces_on = cfg["faces"]["enabled"]

    def duration(self, path: str) -> float:
        out = subprocess.run([self.ffprobe, "-v", "error", "-show_entries", "format=duration",
                              "-of", "csv=p=0", path], capture_output=True, text=True, timeout=60).stdout
        try:
            return float(out.strip())
        except ValueError:
            return 0.0

    def grab(self, path: str, t: float, out: str) -> bool:
        r = subprocess.run([self.ffmpeg, "-nostdin", "-v", "error", "-ss", f"{t:.2f}", "-i", path,
                            "-frames:v", "1", "-y", out], capture_output=True, timeout=120)
        return r.returncode == 0 and os.path.exists(out) and os.path.getsize(out) > 0

    def faces(self, png: str) -> list:
        if not self.faces_on:
            return []
        if not os.path.exists(self.facebox):
            src = self.facebox + ".swift"
            subprocess.run(["swiftc", "-O", src, "-o", self.facebox], check=True)
        out = subprocess.run([self.facebox, png], capture_output=True, text=True, timeout=60).stdout
        return [tuple(map(int, line.split())) for line in out.splitlines() if line.strip()]

    def score(self, png: str):
        """返回 (分数, PIL 图, 人脸列表)。太暗的帧直接 -1。
        有一张「大小合适」的脸最加分；脸太小（远景）或太大（怼脸）次之；没脸最低。"""
        from PIL import Image, ImageStat
        im = Image.open(png).convert("RGB")
        bright = ImageStat.Stat(im.convert("L")).mean[0]
        if bright < self.cfg["rotate"]["min_brightness"]:
            return -1.0, im, []
        fs = self.faces(png)
        area = max((f[2] * f[3] for f in fs), default=0) / (im.width * im.height)
        lo, hi = self.cfg["faces"]["good_area"]
        face_pts = 2 if lo < area < hi else (1 if area else 0)
        return face_pts + bright / 255, im, fs

    def best(self, videos: list[str], tries: int, tmp: str, tag: str):
        """从一组视频里随机截 tries 帧，返回最好的 (分数, 图, 人脸, 视频)，都不行返回 None。"""
        lo, hi = self.cfg["rotate"]["frame_window"]
        best = None
        for i in range(tries):
            v = random.choice(videos)
            dur = self.duration(v)
            if dur < self.cfg["rotate"]["min_duration"]:
                continue
            png = os.path.join(tmp, f"{tag}_{i}.png")
            if not self.grab(v, random.uniform(lo, hi) * dur, png):
                continue
            s, im, fs = self.score(png)
            os.remove(png)
            if s < 0:                      # 太暗：宁可这次不换，也不传黑屏
                continue
            if best is None or s > best[0]:
                best = (s, im, fs, v)
        return best


# ---------------------------------------------------------------- 写字

def add_label(img, text: str, cfg: dict):
    """库名写在正中间：白色粗体，字高约为封面高度的 24%，不加阴影。
    太长就缩小到宽度的 90% 以内。中日韩文字换成带这些字形的字体。"""
    from PIL import ImageDraw, ImageFont
    img = img.convert("RGB")
    W, H = img.size
    draw = ImageDraw.Draw(img)
    lab = cfg["label"]

    def font(size):
        paths = (lab["cjk_fonts"] if any(ord(c) >= 0x2E80 for c in text) else []) + [lab["font"]]
        for p in paths:
            try:
                f = ImageFont.truetype(p, size)
                try:
                    f.set_variation_by_name("Bold")
                except Exception:
                    pass
                return f
            except OSError:
                continue
        return ImageFont.load_default()

    size = int(H * lab["height_ratio"])
    while True:
        f = font(size)
        l, t, r, b = draw.textbbox((0, 0), text, font=f)
        if r - l <= W * 0.9 or size <= 20:
            break
        size -= 4
    draw.text(((W - (r - l)) / 2 - l, (H - (b - t)) / 2 - t), text, font=f, fill=(255, 255, 255))
    return img


def to_jpeg(img) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=92)
    return buf.getvalue()


def save_preview(img, folder: str, name: str):
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in name)[:120]
    img.resize((img.width * 300 // img.height, 300)).save(os.path.join(folder, safe + ".jpg"))


# ---------------------------------------------------------------- 主流程

def rotate_libraries(a, cfg, jf: Jellyfin, fr: Frames, log, tmp) -> None:
    rc = cfg["rotate"]
    hist_path = os.path.expanduser(rc["history_file"])
    hist = json.load(open(hist_path)) if os.path.exists(hist_path) else {}
    done = failed = 0
    for lib in jf.libraries():
        name = lib["Name"]
        if a.only and name not in a.only:
            continue
        if rc["libraries"] and name not in rc["libraries"]:
            continue
        if name in rc["exclude_libraries"] or name in rc["keep_libraries"]:
            continue
        vids = [it["Path"] for it in jf.items(lib["ItemId"], rc["item_types"])
                if it.get("Path") and os.path.exists(it["Path"])]
        recent = set(hist.get(name, []))
        pool = [v for v in vids if v not in recent] or vids      # 尽量别连着几天用同一部
        if not pool:
            continue
        best = fr.best(pool, rc["library_tries"], tmp, "lib")
        if not best:
            log(f"FAIL 库「{name}」：没截到能用的帧")
            failed += 1
            continue
        _, im, fs, v = best
        box = cropping.crop_box(im.width, im.height, cropping.COVER, cropping.union(fs))
        out = im.crop(box)
        if rc["label_library_covers"]:
            out = add_label(out, rc["labels"].get(name, name), cfg)
        if a.preview:
            save_preview(out, a.preview, "library_" + name)
        if not a.dry_run:
            jf.upload(lib["ItemId"], to_jpeg(out))
            keep_n = min(5, max(1, len(vids) - 1))
            hist[name] = ([v] + hist.get(name, []))[:keep_n]
        done += 1
        log(f"ok 库「{name}」（{len(fs)} 张脸）")
    if not a.dry_run:
        os.makedirs(os.path.dirname(hist_path), exist_ok=True)
        with open(hist_path, "w", encoding="utf-8") as f:
            json.dump(hist, f, ensure_ascii=False, indent=1)
    log(f"库封面：成功 {done}，失败 {failed}{'（演练，未上传）' if a.dry_run else ''}")


def rotate_items(a, cfg, jf: Jellyfin, fr: Frames, log, tmp) -> None:
    rc = cfg["rotate"]
    libs = {lib["ItemId"]: lib["Name"] for lib in jf.libraries()}
    todo = []
    for lib_id, lib_name in libs.items():
        if a.only and lib_name not in a.only:
            continue
        if rc["libraries"] and lib_name not in rc["libraries"]:
            continue
        if lib_name in rc["exclude_libraries"]:
            continue
        for it in jf.items(lib_id, rc["item_types"]):
            p = it.get("Path") or ""
            if not p or not os.path.exists(p):
                continue
            if any(p.lower().endswith(k.lower()) for k in rc["keep_items"]):
                continue
            todo.append((it["Id"], p))
    random.shuffle(todo)
    if a.limit:
        todo = todo[: a.limit]
    t0, res = time.time(), {"ok": 0, "fail": 0}

    def one(job):
        iid, path = job
        try:
            best = fr.best([path], rc["item_tries"], tmp, iid)
            if not best:
                log(f"FAIL 条目 {iid}：没截到能用的帧")
                return "fail"
            _, im, fs, _ = best
            out = im.crop(cropping.crop_box(im.width, im.height, cropping.COVER, cropping.union(fs)))
            if a.preview:
                save_preview(out, a.preview, "item_" + iid)
            if not a.dry_run:
                jpeg = to_jpeg(out)
                jf.upload(iid, jpeg, "Primary")
                jf.upload(iid, jpeg, "Backdrop")
            return "ok"
        except Exception as e:  # 单个失败不影响其他
            log(f"FAIL 条目 {iid}：{type(e).__name__}: {e}")
            return "fail"

    with ThreadPoolExecutor(rc["workers"]) as ex:
        for r in ex.map(one, todo):
            res[r] += 1
    log(f"条目封面：成功 {res['ok']}，失败 {res['fail']}，共 {len(todo)} 个，"
        f"用时 {(time.time() - t0) / 60:.1f} 分钟{'（演练，未上传）' if a.dry_run else ''}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="随机截帧给 Jellyfin 换封面（人脸感知裁切）")
    ap.add_argument("--config", default=os.path.join(HERE, "config.toml"))
    ap.add_argument("--only", nargs="*", help="只处理这些库（库名）")
    ap.add_argument("--libraries-only", action="store_true")
    ap.add_argument("--items-only", action="store_true")
    ap.add_argument("--limit", type=int, help="条目只随机处理这么多个（试跑用）")
    ap.add_argument("--dry-run", action="store_true", help="不上传，配合 --preview 看效果")
    ap.add_argument("--preview", help="把裁好的图缩小存到这个文件夹")
    a = ap.parse_args(argv)

    cfg = load_config(a.config if os.path.exists(a.config) else None)
    log = Log(cfg["rotate"]["log_file"])
    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
    jf = Jellyfin(cfg["jellyfin"]["url"], api_key(cfg))
    try:
        jf.libraries()
    except Exception as e:
        log(f"连不上 Jellyfin（{type(e).__name__}），什么都没改")
        return 1
    fr = Frames(cfg)
    tmp = tempfile.mkdtemp(prefix="agent-infuse-covers-")
    try:
        if not a.items_only:
            rotate_libraries(a, cfg, jf, fr, log, tmp)
        if not a.libraries_only:
            rotate_items(a, cfg, jf, fr, log, tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
