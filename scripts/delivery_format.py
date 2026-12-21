"""Print matching Three.js, manifest and Blender settings before locking the blueprint.

Example: python3 scripts/delivery_format.py --format 1:1 --fps 60
"""
import argparse
import json
from pathlib import Path

RASTERS = json.loads(Path(__file__).with_name("delivery_formats.json").read_text(encoding="utf-8"))
RATES = (24, 60)


def settings(delivery="9:16", fps=None):
    """Native matches the supplied source. The existing portrait series defaults stay unchanged."""
    if not isinstance(delivery, str) or delivery not in RASTERS:
        raise ValueError(f"Unknown delivery format {delivery!r}")
    if fps is None:
        fps = 60 if delivery == "native" else 24
    if type(fps) is not int or fps not in RATES:
        raise ValueError("Choose an integer rate of 24 or 60 fps")
    width, height = RASTERS[delivery]
    common = dict(delivery=delivery, fps=fps)
    return dict(take=dict(**common, width=width, height=height),
                manifest=dict(**common, resolution=[width, height]),
                render_plan=dict(**common, resolution=[width, height]),
                preview=[width // 4, height // 4])


def verify_format(kind, record, *, against=None):
    """Keep legacy custom projects valid. If either record selects a preset, both must match."""
    if "delivery" not in record and (against is None or "delivery" not in against):
        return
    expected = settings(record.get("delivery"), record.get("fps"))[kind]
    for key, value in expected.items():
        if (record.get(key) != value or
                (key == "resolution" and any(type(v) is not int for v in record[key]))):
            raise ValueError(f"{kind} needs {key}={value} for delivery {record['delivery']}")
    if against is not None and any(record[key] != against.get(key) for key in ("delivery", "fps")):
        raise ValueError("Delivery format and FPS must match across take, manifest and render plan")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", default="9:16", choices=RASTERS)
    parser.add_argument("--fps", type=int, choices=RATES)
    args = parser.parse_args()
    print(json.dumps(settings(args.format, args.fps), indent=2))


if __name__ == "__main__":
    main()
