"""裁切几何：给定原图尺寸、目标宽高比和人脸框，算出一个「头不被切掉」的裁切框。

纯函数，不依赖 Pillow，方便单独测试。

为什么要自己算：直接把一张 16:9 以外的截图传给 Jellyfin / Infuse，
它们会从正中间裁，人物站得靠上时头顶就没了。这里的规则是：

1. 先取能放进原图的最大目标比例框（尽量保留整张画面）。
2. 有人脸时，把「所有人脸的外接框」的中心放在框内水平居中、竖直方向偏上
   （FACE_AT = 0.38，即脸中心在框高 38% 处），头顶上方至少留出 0.6 个脸高给头发。
3. 如果人脸太大、怎么摆都放不下「头发 + 嘴巴」，就在两种极端之间折中。
4. 没有人脸：从图片顶部往下裁（多数构图里，重要的东西在上半部分）。
5. 最后把框夹回图片范围内。
"""
from __future__ import annotations

from typing import Optional, Sequence, Tuple

Face = Tuple[float, float, float, float]          # x, y, w, h（左上角原点，像素）

PORTRAIT = 2 / 3      # 人物头像
COVER = 16 / 9        # 库封面、单部片子的封面和背景
FACE_AT = 0.38        # 脸中心放在裁切框高度的这个位置
HAIR_ROOM = 0.6       # 头顶上方至少留出几个脸高
MOUTH_AT = 0.85       # 脸框从上往下 85% 处大约是嘴，至少要露出到这里


def union(faces: Sequence[Face]) -> Optional[Tuple[float, float, float, float, float]]:
    """所有人脸的外接框，外加最高的那张单脸的高度（用来算头发空间）。"""
    if not faces:
        return None
    x0 = min(f[0] for f in faces)
    y0 = min(f[1] for f in faces)
    x1 = max(f[0] + f[2] for f in faces)
    y1 = max(f[1] + f[3] for f in faces)
    return (x0, y0, x1 - x0, y1 - y0, max(f[3] for f in faces))


def pick(faces: Sequence[Face], how: str = "auto") -> Optional[Face]:
    """多张脸时选一张：auto = 最大的；left / right = 最左 / 最右；数字 = 从左往右第几张（0 开始）。"""
    if not faces:
        return None
    if how == "auto":
        return max(faces, key=lambda f: f[2] * f[3])
    lr = sorted(faces, key=lambda f: f[0])
    if how == "left":
        return lr[0]
    if how == "right":
        return lr[-1]
    return lr[int(how)]


def crop_box(W: float, H: float, ratio: float, face=None) -> Tuple[int, int, int, int]:
    """返回 (left, top, right, bottom)，可以直接交给 PIL.Image.crop。

    face 可以是单张脸 (x, y, w, h)，也可以是 union() 的结果 (x, y, w, h, 单脸最高)。
    """
    if W <= 0 or H <= 0:
        raise ValueError("图片尺寸必须是正数")
    # 能放进原图的最大目标比例框
    if W / H < ratio:
        w, h = W, W / ratio
    else:
        w, h = H * ratio, H

    if face:
        fx, fy, fw, fh = face[:4]
        one_h = face[4] if len(face) > 4 else fh
        cx, cy = fx + fw / 2, fy + fh / 2
        x = cx - w / 2
        y = cy - FACE_AT * h
        y = min(y, fy - HAIR_ROOM * one_h)          # 头顶留空间
        lowest_top = fy + MOUTH_AT * fh - h         # 再往上就露不出嘴了
        if lowest_top > max(y, 0):                  # 脸太大：两头都顾不全，折中
            y = (max(y, 0) + min(lowest_top, H - h)) / 2
    else:
        x, y = (W - w) / 2, 0.0

    x = max(0.0, min(x, W - w))
    y = max(0.0, min(y, H - h))
    return tuple(int(round(v)) for v in (x, y, x + w, y + h))  # type: ignore[return-value]


def shift_faces(faces: Sequence[Face], box: Tuple[int, int, int, int]) -> list:
    """把原图坐标里的人脸框换算到裁切后的坐标。"""
    return [(x - box[0], y - box[1], w, h) for x, y, w, h in faces]
