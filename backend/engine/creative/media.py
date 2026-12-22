"""Local product photo validation, Chinese poster typography and silent H.264 cuts."""
from collections.abc import Callable
from functools import lru_cache
from io import BytesIO
from math import pi, sin
import os
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageStat


FORMATS = ("JPEG", "PNG", "WEBP")
INK, PAPER, ACCENT = "#103D34", "#F6FBF6", "#D1F695"


class _ImageRejected(ValueError):
    """A validation message that can safely be shown to the uploader."""


def normalize(raw: bytes, target: Path) -> None:
    """Bound decoded size, apply EXIF orientation once and discard all source metadata."""
    try:
        with Image.open(BytesIO(raw), formats=FORMATS) as im:
            if max(im.size) > 10_000 or im.width * im.height > 24_000_000:
                raise _ImageRejected("请选择不超过 2400 万像素且单边不超过 10000 像素的商品图。")
            if getattr(im, "is_animated", False):
                raise _ImageRejected("请上传单张静态商品图。")
            im.verify()
        # verify() consumes PNG chunks. Reopen and force a full pixel decode too.
        with Image.open(BytesIO(raw), formats=FORMATS) as im:
            im.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
            im = ImageOps.exif_transpose(im)
            rgb = Image.new("RGB", im.size, "white")
            if im.has_transparency_data:
                rgba = im.convert("RGBA")
                rgb.paste(rgba, mask=rgba.getchannel("A"))
            else:
                rgb.paste(im.convert("RGB"))
    except _ImageRejected:
        raise
    except (OSError, SyntaxError, EOFError, ValueError, TypeError, LookupError,
            OverflowError, struct.error, Image.DecompressionBombError):
        raise ValueError("图片无法解码，请上传完整的 JPEG、PNG 或 WebP 商品图。") from None
    rgb.save(target, "JPEG", quality=93, subsampling=0)


def inspect_image(image: Path) -> dict:
    """Report measured image attributes only. Semantic recognition belongs to the VLM."""
    with Image.open(image) as im:
        w, h = im.size
        im.thumbnail((160, 160))
        preview = im.convert("RGB")
    indexed = preview.quantize(colors=5)
    palette = indexed.getpalette()
    colors = []
    for _, i in sorted(indexed.getcolors(), reverse=True):
        color = "#" + bytes(palette[3*i:3*i+3]).hex().upper()
        if color not in colors:
            colors.append(color)
    layout = "方形" if w == h else "横幅" if w > h else "竖幅"
    brightness = ImageStat.Stat(preview.convert("L")).mean[0]
    tone = "偏亮" if brightness > 166 else "偏暗" if brightness < 90 else "中等"
    return dict(width=w, height=h, colors=colors,
                description=f"{layout}构图，{w} × {h} 像素，整体亮度{tone}，主色 {colors[0]}。"
                            "本地只分析画面特征，未识别商品类别或材质。")


@lru_cache(maxsize=32)
def _font(size: int, bold: bool = False):
    win = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    noto = Path("/usr/share/fonts/opentype/noto")
    candidates = [
        (os.getenv("CREATIVE_FONT"), 0),
        (win / ("msyhbd.ttc" if bold else "msyh.ttc"), 0),
        (win / "simhei.ttf", 0),
        (noto / ("NotoSansCJK-Bold.ttc" if bold else "NotoSansCJK-Regular.ttc"), 2),
        ("/System/Library/Fonts/PingFang.ttc", 0),
    ]
    for path, index in candidates:
        if path and Path(path).is_file():
            return ImageFont.truetype(str(path), size, index=index)
    raise RuntimeError("请安装微软雅黑、Noto Sans CJK 或设置 CREATIVE_FONT 指向中文字体。")


def _text(value):
    return " ".join(value.split()).strip()


def _lines(text, size, width, bold=False):
    """Fit one line, or balance two while preferring natural phrase boundaries."""
    font = _font(size, bold)
    text = _text(text)
    measure = font.getlength
    if measure(text) <= width:
        return [text], font
    breaks = " ，。！？：、·,!?—"
    def penalty(i):
        a, b = measure(text[:i]), measure(text[i:])
        return (max(a, b) > width, text[i] in breaks.strip(),
                abs(a - b) + (0 if text[i-1] in breaks else width * .3))
    cut = min(range(1, len(text)), key=penalty)
    parts = [text[:cut].strip(), text[cut:].strip()]
    longest = max(map(measure, parts))
    if longest > width:
        font = _font(int(size * width / longest), bold)
    return parts, font


def _photo(path, size):
    """Preserve the whole product. An out-of-focus backdrop fills any letterboxing."""
    with Image.open(path) as im:
        original = im.convert("RGB")
    photo = ImageOps.contain(original, size, method=Image.Resampling.LANCZOS)
    if photo.size == size:
        return photo
    background = ImageOps.fit(original, size).filter(ImageFilter.GaussianBlur(40))
    background.paste(photo, ((size[0]-photo.width)//2, (size[1]-photo.height)//2))
    return background


def _button(draw, x, y, label, size, max_width):
    label = _text(label)
    font = _font(size, True)
    if font.getlength(label) > max_width - 4 * size:
        font = _font(int(size * (max_width - 4 * size) / font.getlength(label)), True)
    right = x + int(font.getlength(label)) + 4 * size
    draw.rounded_rectangle((x, y-size*1.2, right, y+size*1.2), radius=2*size, fill=ACCENT)
    draw.text((x+size, y-2), label, INK, font=font, anchor="lm")
    tip = right - size
    draw.line((tip-size, y, tip, y), fill=INK, width=3)
    draw.line([(tip-size*.36, y-size*.36), (tip, y), (tip-size*.36, y+size*.36)],
              fill=INK, width=3)


def poster(image: Path, target: Path, copy: dict, points: list[str]) -> None:
    """A 4:5 commerce poster. Long benefits get the whole row above the CTA."""
    canvas = Image.new("RGB", (1080, 1350), INK)
    draw = ImageDraw.Draw(canvas)
    title, font = _lines(copy["title"], 74, 960, True)
    benefits = [_text(p) for p in points[:2]]
    cta = copy["cta"]
    cta_width = round(_font(30, True).getlength(cta)) + 120
    inline = all(_font(28).getlength(p) + cta_width <= 885 for p in benefits)
    top = 1080 - (len(title)-1)*90 - (0 if inline else 108)
    canvas.paste(_photo(image, (1080, top)))
    y = top + 80
    for part in title:
        draw.text((56, y), part, PAPER, font=font, anchor="lm")
        y += 90
    for i, benefit in enumerate(benefits):
        baseline = y + i*46
        draw.ellipse((61, baseline-5, 71, baseline+5), fill=ACCENT)
        draw.text((91, baseline), benefit, PAPER, font=_font(28), anchor="lm")
    if inline:
        _button(draw, 1020-cta_width, y+23, cta, 30, 960)
    else:
        _button(draw, 60, y+131, cta, 30, 960)
    canvas.save(target, "PNG")


def _caption(text):
    layer = Image.new("RGB", (720, 116), INK)
    draw = ImageDraw.Draw(layer)
    lines, font = _lines(text, 36, 626)
    for i, line in enumerate(lines):
        draw.text((46, 56+(2*i+1-len(lines))*24), line, PAPER, font=font, anchor="lm")
    return layer


def _frames(image, copy, points, fps):
    """Two feature shots with a slow lens move, animated captions and a CTA reveal."""
    base = Image.new("RGB", (720, 1280), INK)
    photo = _photo(image, (720, 720))
    draw = ImageDraw.Draw(base)
    lines, font = _lines(copy["title"], 60, 628, True)
    for i, line in enumerate(lines):
        draw.text((42, 858+(2*i+1-len(lines))*38), line, PAPER, font=font, anchor="lm")
    captions = [_caption(point) for point in points[:2]] or [_caption(copy["body"][:32])]
    cta = Image.new("RGB", (720, 90), INK)
    _button(ImageDraw.Draw(cta), 44, 45, copy["cta"], 29, 630)
    duration = fps * 6
    for n in range(duration):
        frame = base.copy()
        t = n / (duration-1)
        # Return to the full, uncropped photo at the end of the shot.
        zoom = 0.045 * sin(pi * t) ** 2
        dx, dy = zoom * photo.width, zoom * photo.height
        box = (dx, dy, photo.width - dx, photo.height - dy)
        frame.paste(photo.resize(photo.size, Image.Resampling.BILINEAR, box))
        frame.paste(ACCENT, (0, 714, max(1, int(720*t)), 720))
        current = min(len(captions)-1, n // (fps*3))
        remaining = max(0, 1 - (n % (fps*3)) / (fps*.5)) ** 3
        x = round(720 * remaining) if current else 0
        if current:
            frame.paste(captions[current-1], (x-720, 960))
        frame.paste(captions[current], (x, 960))
        reveal = max(0, min(1, (1.5-n/fps)/.6)) ** 3
        frame.paste(cta, (0, 1122+round(160 * reveal)))
        yield frame


def video(image: Path, target: Path, copy: dict, points: list[str],
          check: Callable[[], None]) -> None:
    """Stream RGB frames directly to FFmpeg. Only publish a completed MP4."""
    check()
    fps = 24
    with TemporaryDirectory(dir=target.parent) as tmp:
        path = Path(tmp) / "clip.mp4"
        command = [
            imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-nostdin",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "720x1280", "-r", str(fps),
            "-i", "pipe:0", "-an", "-c:v", "libx264", "-preset", "veryfast",
            "-threads", "2", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(path),
        ]
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
            try:
                for frame in _frames(image, copy, points, fps):
                    check()
                    proc.stdin.write(frame.tobytes())
                proc.stdin.close()
                if proc.wait(timeout=30) != 0:
                    raise RuntimeError("本地视频编码失败。")
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        check()
        path.replace(target)
