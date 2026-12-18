# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10"]
# ///
"""Burn reference-style single-word captions onto a finished Short.

One word at a time, centred, baseline at 70.9% of the frame height, white heavy
rounded sans with a black stroke and a hard drop shadow, no pop or fade. Each
caption starts --lead-frames before its spoken onset and holds until the next
one, so the screen never blanks during pauses. Consecutive repeats merge into one
held caption. Optional SFX captions (BWAAA, THUD) come from a JSON list of
{"text": ..., "start": seconds}. Positions are fractions of frame height, so the
same style fits 3:4 and 9:16.

    uv run "$HOME/.codex/skills/kreelux/scripts/burn_captions.py" take/video.mp4 \
      --words 03_audio/take-02-words.json --output take/captioned.mp4 \
      [--sfx 03_audio/sfx-captions.json] [--size 2160x2880]

The words file is the aligner's output: rows with "word" and "start" in seconds
from the first picture frame. Choose a fresh output path. A sidecar
<output>.captions.json lists every caption's first frame for review.
"""

import argparse
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from fractions import Fraction
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat

FONT_CANDIDATES = (
    "/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf",
    "/Library/Fonts/Arial Rounded Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Black.ttf",
)
# Measured on the reference Short over all 8,370 frames, as fractions of frame height.
STYLE = {"baseline": 0.709, "size": 0.052, "stroke": 0.0042, "shadow": (0.0028, 0.0035), "max_width": 0.90}
EDGE = re.compile(r"^[^\w'’]+|[^\w'’]+$")


def clean(text):
    return EDGE.sub("", str(text).strip())


def build_events(words, sfx, fps, frame_count, lead=2):
    """Return [(first_frame, text)]; each caption holds until the next one starts."""
    rows = [(float(r["start"]), clean(r.get("word", r.get("text", ""))), False) for r in words]
    rows += [(float(r["start"]), str(r.get("text", r.get("word", ""))).strip(), True) for r in sfx or ()]
    events, dropped = [], 0
    for start, text, _ in sorted(rows, key=lambda r: (r[0], r[2])):
        if not text:
            continue
        frame = max(0, round(start * fps) - lead)
        if frame >= frame_count:
            dropped += 1
            continue
        if events and text.casefold() == events[-1][1].casefold():
            continue  # thud thud thud reads as one held caption
        if events and frame <= events[-1][0]:
            frame = events[-1][0] + 1  # ponytail: one-frame nudge on collisions; real narration never stacks
        events.append((frame, text))
    if dropped:
        print(f"warning: {dropped} caption(s) start after the last picture frame and were skipped", file=sys.stderr)
    return events


def probe(video):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
         "stream=width,height,r_frame_rate,nb_read_packets", "-of", "json", str(video)],
        check=True, capture_output=True, text=True).stdout
    s = json.loads(out)["streams"][0]
    return (int(s["width"]), int(s["height"])), Fraction(s["r_frame_rate"]), int(s["nb_read_packets"])


def default_font():
    for path in FONT_CANDIDATES:
        if Path(path).is_file():
            return Path(path)
    raise FileNotFoundError("No caption font found; pass --font with a heavy rounded sans .ttf/.otf.")


def render_caption(text, size, font_path, style=STYLE):
    w, h = size
    px = max(8, round(style["size"] * h))
    stroke = max(1, round(style["stroke"] * h))
    font = ImageFont.truetype(str(font_path), px)
    while font.getlength(text) + 2 * stroke > style["max_width"] * w and px > 8:
        px = int(px * 0.92)  # long words shrink to stay inside the safe width
        font = ImageFont.truetype(str(font_path), px)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    x, y = w / 2, style["baseline"] * h
    dx, dy = (round(v * h) for v in style["shadow"])
    black = (0, 0, 0, 255)
    draw.text((x + dx, y + dy), text, font=font, anchor="ms", fill=black, stroke_width=stroke, stroke_fill=black)
    draw.text((x, y), text, font=font, anchor="ms", fill=(255, 255, 255, 255), stroke_width=stroke, stroke_fill=black)
    return img


def frame_image(video, frame, fps):
    t = max(0.0, float((frame - Fraction(1, 2)) / fps))
    png = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{t:.6f}", "-i", str(video), "-frames:v", "1",
                          "-f", "image2pipe", "-vcodec", "png", "-"], check=True, capture_output=True).stdout
    return Image.open(io.BytesIO(png)).convert("RGB")


def caption_difference(source, output, frame, fps, card):
    """Mean RGB change under the caption's own pixels between source and captioned frames."""
    after = frame_image(output, frame, fps)
    before = frame_image(source, frame, fps).resize(after.size, Image.LANCZOS)
    mask = card.getchannel("A").point(lambda a: 255 if a > 128 else 0)
    return sum(ImageStat.Stat(ImageChops.difference(after, before), mask=mask).mean) / 3


def burn(video, words_path, output, *, sfx=None, lead=2, size=None, font=None):
    video, output = Path(video), Path(output)
    if output.exists():
        raise FileExistsError(f"Output already exists: {output}. Choose a fresh path.")
    source_size, fps, frame_count = probe(video)
    size = tuple(size) if size else source_size
    font = Path(font) if font else default_font()
    words = json.loads(Path(words_path).read_text())
    sfx_rows = json.loads(Path(sfx).read_text()) if sfx else []
    events = build_events(words, sfx_rows, fps, frame_count, lead)
    if not events:
        raise ValueError("No caption words fall inside the picture.")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        blank = tmp / "blank.png"
        Image.new("RGBA", size, (0, 0, 0, 0)).save(blank)
        cards, sources = {}, [blank] * frame_count
        for i, (first, text) in enumerate(events):
            last = events[i + 1][0] if i + 1 < len(events) else frame_count
            if text not in cards:
                cards[text] = tmp / f"card_{len(cards):04d}.png"
                render_caption(text, size, font).save(cards[text])
            sources[first:last] = [cards[text]] * (last - first)
        seq = tmp / "seq"
        seq.mkdir()
        for f, src in enumerate(sources):
            os.symlink(src, seq / f"c_{f:06d}.png")
        base = f"[0:v]scale={size[0]}:{size[1]}:flags=lanczos,setsar=1[b];" if size != source_size else "[0:v]null[b];"
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-n", "-i", str(video),
             "-framerate", str(fps), "-i", str(seq / "c_%06d.png"),
             "-filter_complex", base + "[b][1:v]overlay=0:0:format=auto[v]",
             "-map", "[v]", "-map", "0:a?", "-c:a", "copy", "-frames:v", str(frame_count),
             "-c:v", "libx264", "-crf", "16", "-preset", "slow", "-pix_fmt", "yuv420p",
             "-movflags", "+faststart", str(output)], check=True)
        out_size, out_fps, out_count = probe(output)
        if (out_size, out_fps, out_count) != (size, fps, frame_count):
            raise RuntimeError(f"Encoded {out_size} {out_fps} fps {out_count} frames; expected {size} {fps} fps "
                               f"{frame_count} frames.")
        samples = sorted({0, len(events) // 2, len(events) - 1})
        checks = []
        for i in samples:
            first, text = events[i]
            change = caption_difference(video, output, first, fps, Image.open(cards[text]))
            checks.append({"frame": first, "text": text, "mean_change": round(change, 1)})
            if change < 30:
                raise RuntimeError(f"Caption {text!r} is not visible at frame {first} (mean change {change:.1f}).")
    report = {"video": str(output), "size": list(size), "fps": str(fps), "frames": frame_count, "font": str(font),
              "lead_frames": lead, "captions": len(events), "first_frame_caption": events[0][0] == 0,
              "checks": checks, "events": [{"frame": f, "time": round(float(f / fps), 3), "text": t}
                                          for f, t in events]}
    Path(f"{output}.captions.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video", type=Path)
    parser.add_argument("--words", type=Path, required=True, help="aligner JSON rows with word and start")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sfx", type=Path, help="JSON rows with text and start for spelled-out sounds")
    parser.add_argument("--lead-frames", type=int, default=2, help="frames each caption leads its spoken onset")
    parser.add_argument("--size", help="upload size WxH, e.g. 2160x3840 (Lanczos upscale before captions; default: the source size)")
    parser.add_argument("--font", type=Path)
    args = parser.parse_args()
    size = tuple(int(v) for v in args.size.lower().split("x")) if args.size else None
    if args.lead_frames < 0 or (size and (len(size) != 2 or min(size) <= 0)):
        parser.error("Use a nonnegative lead and a WxH size.")
    report = burn(args.video, args.words, args.output, sfx=args.sfx, lead=args.lead_frames, size=size, font=args.font)
    print(json.dumps({k: v for k, v in report.items() if k != "events"}, indent=1))


if __name__ == "__main__":
    main()
