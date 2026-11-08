#!/usr/bin/env python3
"""Original internal motion storyboard previews, NOT a Higgsfield/customer-ad smoke."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

PACKS = {
    "agency": [
        ("Another blank timeline?", "A hypothetical creative bottleneck"),
        ("Three original directions", "Curiosity  /  Proof  /  Objection"),
        ("One clear next step", "Request a creative audit"),
    ],
    "commerce": [
        ("Notice this?", "Start with an authorized product detail"),
        ("Show the detail", "Only supported features and licensed assets"),
        ("Make the next step clear", "Insert the approved product CTA"),
    ],
    "local-service": [
        ("Where do I start?", "A hypothetical customer question"),
        ("Explain the real process", "Use three verified service steps"),
        ("One clear next step", "Insert the approved booking CTA"),
    ],
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="state/demos")
    args = parser.parse_args()
    root = Path(args.output).resolve()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    receipts = []
    for name, beats in PACKS.items():
        import textwrap

        from PIL import Image, ImageDraw, ImageFont

        font_path = next(
            (
                p
                for p in (
                    "/System/Library/Fonts/Supplemental/Arial.ttf",
                    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                )
                if Path(p).exists()
            ),
            None,
        )
        if not font_path:
            raise RuntimeError("install an Arial/DejaVu Sans font")

        def font(size):
            return ImageFont.truetype(font_path, size)

        cards = []
        for i, (title, subtitle) in enumerate(beats):
            card = Image.new("RGB", (1080, 1920), "#101c2b")
            draw = ImageDraw.Draw(card)
            draw.rounded_rectangle((60, 90, 1020, 1830), radius=35, fill="#1c2d42")
            draw.rectangle((85, 120, 93, 1680), fill="#55dec5")
            draw.text((130, 170), "NIXVERT / INTERNAL CONCEPT", font=font(32), fill="#55dec5")
            draw.text((130, 310), f"{name.upper()} / {i + 1} OF 3", font=font(24), fill="#aebed0")
            draw.multiline_text(
                (130, 730),
                "\n".join(textwrap.wrap(title, 25)),
                font=font(52),
                spacing=18,
                fill="white",
            )
            draw.multiline_text(
                (130, 970),
                "\n".join(textwrap.wrap(subtitle, 44)),
                font=font(29),
                spacing=14,
                fill="#aebed0",
            )
            draw.rectangle((130, 1220, 130 + int(800 * (i + 1) / 3), 1226), fill="#55dec5")
            draw.text((130, 1640), "Original storyboard preview", font=font(28), fill="white")
            draw.multiline_text(
                (130, 1710),
                "No customer endorsement\nNo performance claim",
                font=font(24),
                spacing=12,
                fill="#aebed0",
            )
            png = root / f"{name}-{i}.png"
            card.save(png)
            cards.append(png)
        timeline = root / f"{name}.concat"
        timeline.write_text(
            "".join(f"file '{p.name}'\nduration {d}\n" for p, d in zip(cards, [2, 6, 4]))
            + f"file '{cards[-1].name}'\n"
        )
        target = root / (name + ".mp4")
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "concat",
                "-safe",
                "1",
                "-i",
                str(timeline),
                "-t",
                "12",
                "-r",
                "30",
                "-vf",
                "fps=30,tpad=stop_mode=clone:stop_duration=12,fade=t=in:st=0:d=0.4,fade=t=out:st=11.6:d=0.4",
                "-frames:v",
                "360",
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(target),
            ],
            check=True,
        )
        probe = json.loads(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "stream=codec_name,width,height:format=duration",
                    "-of",
                    "json",
                    str(target),
                ]
            )
        )
        stream = probe["streams"][0]
        assert (
            stream["width"] == 1080
            and stream["height"] == 1920
            and 10 <= float(probe["format"]["duration"]) <= 15
        )
        receipts.append(
            {
                "name": name,
                "tool": "local ffmpeg",
                "higgsfield_smoke": False,
                "customer_qa": False,
                "authorized_assets": "self-authored typography and shapes only",
                "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                "probe": probe,
                "spend_cents": 0,
            }
        )
    print(json.dumps(receipts, indent=2))


if __name__ == "__main__":
    main()
