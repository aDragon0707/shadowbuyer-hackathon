"""Create the aligned v4 ShadowBuyer submission video.

v4 keeps prior outputs intact and prioritizes image/voice/subtitle alignment:
each narration sentence is synthesized as its own audio segment, padded to the
matching visual scene, then burned as hard English captions.
"""

from __future__ import annotations

import subprocess
import tempfile
import wave
from pathlib import Path

from PIL import Image, ImageDraw

from edit_mixed_demo_video import (
    DEMO_DIR,
    FONT,
    HEIGHT,
    SCREENSHOTS,
    WIDTH,
    _concat,
    _fit_image,
    _font,
    _label,
    _make_outro,
    _run,
    _video_clip_from_image,
    _video_clip_from_raw,
)


OUTPUT_MP4 = DEMO_DIR / "shadowbuyer_final_english_demo_v4.mp4"
OUTPUT_CAPTIONED = DEMO_DIR / "shadowbuyer_final_english_demo_v4_captioned.mp4"
OUTPUT_SRT = DEMO_DIR / "shadowbuyer_final_english_demo_v4.srt"

SCENES = [
    (0.0, 6.0, "ShadowBuyer is a Bright Data-powered Booking market transparency evidence agent."),
    (6.0, 14.0, "It turns country-targeted public web access into replayable audit evidence."),
    (
        14.0,
        22.0,
        "Two evidence layers: SG/US repeated replay is the main evidence;\nfour-country live proof is separate.",
    ),
    (22.0, 30.0, "The output is an audit package, not disposable scrape rows."),
    (30.0, 40.0, "The final submission check passes without reading secrets or running live capture."),
    (40.0, 50.0, "The demo runner replays the evidence package: 20/20 clean captures."),
    (
        50.0,
        62.0,
        "The review preserves p-value, repeated sampling, fingerprint control,\nand the taxes-and-fees condition gate.",
    ),
    (
        62.0,
        72.0,
        "Bounded transparency evidence only: no legal discrimination claim\nand no platform-wide conclusion.",
    ),
]


def _fmt_time(seconds: float) -> str:
    millis = int(round(seconds * 1000))
    hours, rem = divmod(millis, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02}:{minutes:02}:{secs:02},{ms:03}"


def _write_srt(path: Path) -> None:
    lines: list[str] = []
    for index, (start, end, text) in enumerate(SCENES, start=1):
        lines.extend([str(index), f"{_fmt_time(start)} --> {_fmt_time(end)}", text, ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def _wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wav:
        return wav.getnframes() / float(wav.getframerate())


def _write_tts_wav(text: str, path: Path) -> None:
    escaped_text = text.replace("'", "''")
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
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True)


def _make_narration(tmp: Path) -> Path:
    padded_segments: list[Path] = []
    for idx, (start, end, text) in enumerate(SCENES, start=1):
        raw = tmp / f"voice_raw_{idx:02}.wav"
        padded = tmp / f"voice_segment_{idx:02}.wav"
        duration = end - start
        _write_tts_wav(text.replace("\n", " "), raw)
        spoken_duration = _wav_duration(raw)
        if spoken_duration > duration - 0.2:
            raise RuntimeError(f"Narration segment {idx} is too long: {spoken_duration:.2f}s > {duration:.2f}s")
        _run(
            [
                "ffmpeg",
                "-y",
                "-i",
                raw.as_posix(),
                "-af",
                f"apad,atrim=0:{duration},asetpts=N/SR/TB",
                "-ar",
                "22050",
                "-ac",
                "1",
                padded.as_posix(),
            ]
        )
        padded_segments.append(padded)

    list_file = tmp / "audio_concat.txt"
    list_file.write_text("".join(f"file '{segment.as_posix()}'\n" for segment in padded_segments), encoding="utf-8")
    output = tmp / "narration_v4.wav"
    _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_file.as_posix(), "-c", "copy", output.as_posix()])
    return output


def _make_intro(tmp: Path) -> Path:
    img = Image.new("RGB", (WIDTH, HEIGHT), (6, 18, 16))
    draw = ImageDraw.Draw(img)
    for x in range(0, WIDTH, 72):
        draw.line((x, 0, x, HEIGHT), fill=(10, 35, 30), width=1)
    for y in range(0, HEIGHT, 72):
        draw.line((0, y, WIDTH, y), fill=(10, 35, 30), width=1)

    draw.rounded_rectangle((92, 74, 154, 136), radius=14, fill=(246, 251, 248))
    draw.text((108, 91), "SB", fill=(7, 16, 15), font=_font(26, bold=True))
    draw.text((172, 90), "ShadowBuyer", fill=(246, 251, 248), font=_font(34, bold=True))

    draw.text((92, 230), "Bright Data Web Data UNLOCKED", fill=(141, 224, 194), font=_font(30, bold=True))
    draw.text((92, 300), "Live web audits\nthat can prove\nwhat users saw.", fill=(246, 251, 248), font=_font(104, bold=True))
    draw.text(
        (92, 660),
        "A Booking market transparency evidence agent.",
        fill=(216, 230, 223),
        font=_font(38),
    )

    cards = [
        ("20/20", "clean SG/US replay captures"),
        ("4/4", "single-sample live expansion proof"),
        ("0", "legal or platform-wide conclusions"),
    ]
    y = 210
    for value, label in cards:
        draw.rounded_rectangle((1265, y, 1830, y + 180), radius=18, fill=(4, 20, 16), outline=(55, 82, 72), width=2)
        draw.text((1298, y + 28), value, fill=(255, 209, 102), font=_font(58, bold=True))
        draw.text((1298, y + 103), label, fill=(233, 244, 239), font=_font(28))
        y += 216

    out = tmp / "intro_v4.png"
    img.save(out)
    return out


def _make_annotated_screenshots(tmp: Path) -> list[Path]:
    annotations = [
        ("Final submission check: OK", "No secrets read. No live capture.", (930, 105), (245, 198, 88)),
        ("20/20 clean replay evidence", "SG/US repeated sampling with target-block crops.", (930, 105), (141, 224, 194)),
        ("Review + condition gate", "p-value, fingerprint control, and taxes/fees boundary.", (930, 105), (255, 209, 102)),
    ]
    outputs: list[Path] = []
    for idx, (src, annotation) in enumerate(zip(SCREENSHOTS, annotations), start=1):
        title, subtitle, xy, color = annotation
        img = _fit_image(src)
        draw = ImageDraw.Draw(img)
        _label(draw, title, xy, color)
        draw.text((xy[0], xy[1] + 75), subtitle, fill=(230, 238, 233), font=_font(32))
        out = tmp / f"terminal_v4_{idx}.png"
        img.save(out)
        outputs.append(out)
    return outputs


def _burn_subtitles_video_only(source: Path, srt: Path, output: Path) -> None:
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
                "force_style='FontName=Arial,FontSize=11,PrimaryColour=&H00FFFFFF,"
                "OutlineColour=&HAA000000,BorderStyle=3,BackColour=&HAA000000,"
                "Outline=1,Shadow=0,MarginV=34'"
            ),
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            output.as_posix(),
        ]
    )


def _mux_audio(video: Path, audio: Path, output: Path) -> None:
    _run(
        [
            "ffmpeg",
            "-y",
            "-i",
            video.as_posix(),
            "-i",
            audio.as_posix(),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-shortest",
            output.as_posix(),
        ]
    )


def main() -> None:
    OUTPUT_MP4.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="shadowbuyer-polished-v4-") as tmp_name:
        tmp = Path(tmp_name)
        audio = _make_narration(tmp)
        _write_srt(OUTPUT_SRT)

        intro_image = _make_intro(tmp)
        terminal_images = _make_annotated_screenshots(tmp)
        outro_image = _make_outro(tmp)

        clips = [
            _video_clip_from_image(tmp, intro_image, "00_intro", 6.0),
            _video_clip_from_raw(tmp, "01_hero", 0, 8.0),
            _video_clip_from_raw(tmp, "02_two_layers", 15, 8.0),
            _video_clip_from_raw(tmp, "03_audit_output", 22, 8.0),
            _video_clip_from_image(tmp, terminal_images[0], "04_terminal_check", 10.0),
            _video_clip_from_image(tmp, terminal_images[1], "05_terminal_replay", 10.0),
            _video_clip_from_image(tmp, terminal_images[2], "06_terminal_review", 12.0),
            _video_clip_from_image(tmp, outro_image, "07_outro", 10.0),
        ]
        silent = tmp / "silent_v4.mp4"
        _concat(clips, silent)

        burned_video = tmp / "burned_video_only.mp4"
        _burn_subtitles_video_only(silent, OUTPUT_SRT, burned_video)
        _mux_audio(burned_video, audio, OUTPUT_CAPTIONED)
        _mux_audio(silent, audio, OUTPUT_MP4)

    print(OUTPUT_MP4)
    print(OUTPUT_CAPTIONED)
    print(OUTPUT_SRT)


if __name__ == "__main__":
    main()
