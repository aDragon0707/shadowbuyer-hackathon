"""Create the final mixed English demo video from the silent recording.

Inputs:
- the user's browser recording
- three terminal screenshots

Outputs:
- demo/shadowbuyer_final_english_demo.mp4
- demo/shadowbuyer_final_english_demo.srt

The script stays local-only and does not read secrets or run live capture.
"""

from __future__ import annotations

import argparse
import subprocess
import tempfile
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


REPO_ROOT = Path(__file__).resolve().parents[1]
DEMO_DIR = REPO_ROOT / "demo"
RAW_VIDEO = Path(
    r"C:\Users\86181\Videos\Captures\ShadowBuyer _ Bright Data Web Audit Agent - Google Chrome 2026-05-29 12-24-19.mp4"
)
SCREENSHOT_DIR = Path(
    r"D:\xwechat_files\wxid_pieku988kk8e22_e124\temp\RWTemp\2026-05\9e20f478899dc29eb19741386f9343c8"
)
SCREENSHOTS = [
    SCREENSHOT_DIR / "fa69acd93945daea57a7184b0ae1740a.png",
    SCREENSHOT_DIR / "35ed2d36cb8ad2aaf5b2a72aa31b1c83.png",
    SCREENSHOT_DIR / "0cf4123399bc6edca55bbc134950bc42.png",
]

OUTPUT_MP4 = DEMO_DIR / "shadowbuyer_final_english_demo.mp4"
OUTPUT_CAPTIONED_MP4 = DEMO_DIR / "shadowbuyer_final_english_demo_captioned.mp4"
OUTPUT_SRT = DEMO_DIR / "shadowbuyer_final_english_demo.srt"

WIDTH = 1920
HEIGHT = 1080
FONT = Path(r"C:\Windows\Fonts\arial.ttf")
FONT_BOLD = Path(r"C:\Windows\Fonts\arialbd.ttf")

NARRATION = """ShadowBuyer is a Bright Data powered Booking market transparency evidence agent.
It does not just scrape rows. It turns country targeted public web access into replayable audit evidence.
The demo has two evidence layers. The main evidence is a Singapore versus United States replay: twenty out of twenty clean captures, repeated sampling, screenshots, target crops, hashes, and a condition gate.
The four country proof is separate. It shows live fan out across the United States, Singapore, Great Britain, and Germany, but it is single sample proof, not statistical inference.
The output is an audit package: raw HTML, rendered screenshots, hashes, extraction provenance, manifest, report, and claim boundaries.
In the terminal, the final submission check passes, the demo runner replays the evidence package, and the result shows twenty out of twenty clean captures.
The review includes a primary p value, repeated sampling, controlled fingerprinting, and a condition gate for taxes and fees.
ShadowBuyer reports bounded consumer facing transparency evidence. It does not claim legal discrimination or platform wide conclusions."""


SRT_ITEMS = [
    (0.0, 7.0, "ShadowBuyer is a Bright Data-powered Booking market transparency evidence agent."),
    (7.0, 15.0, "It turns country-targeted public web access into replayable audit evidence."),
    (15.0, 24.0, "Two evidence layers: SG/US repeated replay is the main evidence; four-country live proof is separate."),
    (24.0, 32.0, "The output is an audit package, not disposable scrape rows."),
    (32.0, 42.0, "The final submission check passes without reading secrets or running live capture."),
    (42.0, 52.0, "The demo runner replays the evidence package: 20/20 clean captures."),
    (52.0, 64.0, "The review preserves p-value, repeated sampling, fingerprint control, and the taxes-and-fees condition gate."),
    (64.0, 74.0, "Bounded transparency evidence only: no legal discrimination claim and no platform-wide conclusion."),
]


def _run(command: list[str]) -> None:
    subprocess.run(command, check=True)


def _write_narration_wav(path: Path) -> None:
    escaped_text = NARRATION.replace("'", "''")
    escaped_path = str(path).replace("'", "''")
    script = f"""
Add-Type -AssemblyName System.Speech
$s = [System.Speech.Synthesis.SpeechSynthesizer]::new()
$s.SelectVoice('Microsoft Zira Desktop')
$s.Rate = 1
$s.Volume = 100
$s.SetOutputToWaveFile('{escaped_path}')
$s.Speak('{escaped_text}')
$s.Dispose()
"""
    _run(["powershell", "-NoProfile", "-Command", script])


def _wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wav:
        return wav.getnframes() / float(wav.getframerate())


def _fmt_time(seconds: float) -> str:
    millis = int(round(seconds * 1000))
    hours, rem = divmod(millis, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02}:{minutes:02}:{secs:02},{ms:03}"


def _write_srt(path: Path, total_duration: float) -> None:
    items = list(SRT_ITEMS)
    if total_duration > items[-1][1]:
        start, _, text = items[-1]
        items[-1] = (start, total_duration, text)
    lines: list[str] = []
    for index, (start, end, text) in enumerate(items, start=1):
        lines.extend([str(index), f"{_fmt_time(start)} --> {_fmt_time(end)}", text, ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def _font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_BOLD if bold else FONT), size=size)


def _fit_image(path: Path) -> Image.Image:
    source = Image.open(path).convert("RGB")
    canvas = Image.new("RGB", (WIDTH, HEIGHT), (8, 12, 14))
    source.thumbnail((WIDTH - 120, HEIGHT - 150), Image.Resampling.LANCZOS)
    x = (WIDTH - source.width) // 2
    y = 105
    canvas.paste(source, (x, y))
    return canvas


def _label(draw: ImageDraw.ImageDraw, text: str, xy: tuple[int, int], color: tuple[int, int, int]) -> None:
    font = _font(48, bold=True)
    x, y = xy
    pad_x, pad_y = 22, 14
    bbox = draw.textbbox((x, y), text, font=font)
    draw.rounded_rectangle(
        (bbox[0] - pad_x, bbox[1] - pad_y, bbox[2] + pad_x, bbox[3] + pad_y),
        radius=18,
        fill=(6, 20, 18),
        outline=color,
        width=4,
    )
    draw.text((x, y), text, fill=color, font=font)


def _make_annotated_screenshots(tmp: Path) -> list[Path]:
    annotations = [
        ("Final submission check: OK", "No secrets read. No live capture.", (105, 90), (245, 198, 88)),
        ("20/20 clean replay evidence", "SG/US repeated sampling with target-block crops.", (105, 90), (141, 224, 194)),
        ("Review + condition gate", "p-value, fingerprint control, and taxes/fees boundary.", (105, 90), (255, 209, 102)),
    ]
    outputs: list[Path] = []
    for idx, (src, annotation) in enumerate(zip(SCREENSHOTS, annotations), start=1):
        title, subtitle, xy, color = annotation
        img = _fit_image(src)
        draw = ImageDraw.Draw(img)
        _label(draw, title, xy, color)
        draw.text((105, 165), subtitle, fill=(230, 238, 233), font=_font(34))
        out = tmp / f"terminal_{idx}.png"
        img.save(out)
        outputs.append(out)
    return outputs


def _make_outro(tmp: Path) -> Path:
    img = Image.new("RGB", (WIDTH, HEIGHT), (6, 18, 16))
    draw = ImageDraw.Draw(img)
    draw.text((120, 150), "ShadowBuyer", fill=(255, 255, 255), font=_font(92, bold=True))
    draw.text(
        (120, 270),
        "Bright Data-powered Booking market transparency evidence agent",
        fill=(141, 224, 194),
        font=_font(42),
    )
    bullets = [
        "Main evidence: SG/US 20/20 clean repeated replay",
        "Live proof: US/SG/GB/DE single-sample expansion",
        "Claim boundary: no legal or platform-wide conclusion",
    ]
    y = 410
    for bullet in bullets:
        draw.text((155, y), bullet, fill=(238, 244, 240), font=_font(44))
        draw.ellipse((120, y + 14, 138, y + 32), fill=(255, 209, 102))
        y += 82
    out = tmp / "outro.png"
    img.save(out)
    return out


def _video_clip_from_raw(tmp: Path, name: str, start: float, duration: float) -> Path:
    out = tmp / f"{name}.mp4"
    vf = (
        f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30"
    )
    _run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            str(start),
            "-t",
            str(duration),
            "-i",
            str(RAW_VIDEO),
            "-an",
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            out.as_posix(),
        ]
    )
    return out


def _video_clip_from_image(tmp: Path, image: Path, name: str, duration: float) -> Path:
    out = tmp / f"{name}.mp4"
    _run(
        [
            "ffmpeg",
            "-y",
            "-loop",
            "1",
            "-t",
            str(duration),
            "-i",
            str(image),
            "-an",
            "-vf",
            "fps=30,format=yuv420p",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            out.as_posix(),
        ]
    )
    return out


def _concat(clips: list[Path], output: Path) -> None:
    list_file = output.parent / "concat.txt"
    list_file.write_text("".join(f"file '{clip.as_posix()}'\n" for clip in clips), encoding="utf-8")
    _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_file.as_posix(), "-c", "copy", output.as_posix()])


def _mux(video: Path, audio: Path, srt: Path, output: Path) -> None:
    _run(
        [
            "ffmpeg",
            "-y",
            "-i",
            video.as_posix(),
            "-i",
            audio.as_posix(),
            "-i",
            srt.as_posix(),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-map",
            "2:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-c:s",
            "mov_text",
            "-metadata:s:s:0",
            "language=eng",
            output.as_posix(),
        ]
    )


def _burn_subtitles(source: Path, srt: Path, output: Path) -> None:
    srt_filter_path = srt.as_posix().replace(":", r"\:")
    _run(
        [
            "ffmpeg",
            "-y",
            "-i",
            source.as_posix(),
            "-vf",
            (
                f"subtitles='{srt_filter_path}':"
                "force_style='FontName=Arial,FontSize=13,PrimaryColour=&H00FFFFFF,"
                "OutlineColour=&HAA000000,BorderStyle=3,BackColour=&HAA000000,"
                "Outline=1,Shadow=0,MarginV=28'"
            ),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            output.as_posix(),
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Create the final mixed ShadowBuyer demo video.")
    parser.add_argument("--output", type=Path, default=OUTPUT_MP4)
    parser.add_argument("--captioned-output", type=Path, default=OUTPUT_CAPTIONED_MP4)
    parser.add_argument("--srt", type=Path, default=OUTPUT_SRT)
    args = parser.parse_args()

    for path in [RAW_VIDEO, *SCREENSHOTS]:
        if not path.exists():
            raise FileNotFoundError(path)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="shadowbuyer-final-video-") as tmp_name:
        tmp = Path(tmp_name)
        audio = tmp / "narration.wav"
        _write_narration_wav(audio)
        audio_duration = _wav_duration(audio)

        terminal_images = _make_annotated_screenshots(tmp)
        outro = _make_outro(tmp)

        raw_segments = [
            _video_clip_from_raw(tmp, "01_hero", 0, 12),
            _video_clip_from_raw(tmp, "02_two_layers", 15, 7),
            _video_clip_from_raw(tmp, "03_audit_output", 22, 5),
            _video_clip_from_raw(tmp, "04_agent_fanout", 27, 5.2),
        ]
        still_durations = [8.5, 10.0, 10.5]
        still_segments = [
            _video_clip_from_image(tmp, image, f"terminal_{idx}", duration)
            for idx, (image, duration) in enumerate(zip(terminal_images, still_durations), start=1)
        ]
        base_duration = 12 + 7 + 5 + 5.2 + sum(still_durations)
        outro_duration = max(6.0, audio_duration - base_duration + 1.0)
        outro_segment = _video_clip_from_image(tmp, outro, "outro", outro_duration)

        silent = tmp / "silent.mp4"
        _concat([*raw_segments, *still_segments, outro_segment], silent)

        total_duration = base_duration + outro_duration
        _write_srt(args.srt, total_duration)
        _mux(silent, audio, args.srt, args.output)
        _burn_subtitles(args.output, args.srt, args.captioned_output)

    print(args.output)
    print(args.captioned_output)
    print(args.srt)


if __name__ == "__main__":
    main()
