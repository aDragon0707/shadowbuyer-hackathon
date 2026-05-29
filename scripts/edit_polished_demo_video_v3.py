"""Create the polished v3 ShadowBuyer demo video without touching v1/v2 outputs.

This version keeps the HyperFrames intro/outro polish, real browser recording
segments, and terminal evidence screenshots, while avoiding duplicate subtitle
rendering by burning captions before muxing the narration audio.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from edit_mixed_demo_video import (
    DEMO_DIR,
    SCREENSHOTS,
    _concat,
    _fit_image,
    _font,
    _label,
    _make_outro,
    _run,
    _video_clip_from_image,
    _video_clip_from_raw,
    _wav_duration,
    _write_narration_wav,
)
from edit_polished_demo_video import HYPERFRAMES_POLISH, _video_clip_from_polish


OUTPUT_MP4 = DEMO_DIR / "shadowbuyer_final_english_demo_v3.mp4"
OUTPUT_CAPTIONED = DEMO_DIR / "shadowbuyer_final_english_demo_v3_captioned.mp4"
OUTPUT_SRT = DEMO_DIR / "shadowbuyer_final_english_demo_v3.srt"

V3_SRT_ITEMS = [
    (4.0, 7.0, "ShadowBuyer is a Bright Data-powered Booking market transparency evidence agent."),
    (7.0, 15.0, "It turns country-targeted public web access into replayable audit evidence."),
    (15.0, 24.0, "Two evidence layers: SG/US repeated replay is the main evidence; four-country live proof is separate."),
    (24.0, 32.0, "The output is an audit package, not disposable scrape rows."),
    (32.0, 42.0, "The final submission check passes without reading secrets or running live capture."),
    (42.0, 52.0, "The demo runner replays the evidence package: 20/20 clean captures."),
    (52.0, 64.0, "The review preserves p-value, repeated sampling, fingerprint control, and the taxes-and-fees condition gate."),
    (64.0, 74.0, "Bounded transparency evidence only: no legal discrimination claim and no platform-wide conclusion."),
]


def _fmt_time(seconds: float) -> str:
    millis = int(round(seconds * 1000))
    hours, rem = divmod(millis, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02}:{minutes:02}:{secs:02},{ms:03}"


def _write_v3_srt(path: Path, total_duration: float) -> None:
    items = list(V3_SRT_ITEMS)
    if total_duration > items[-1][1]:
        start, _, text = items[-1]
        items[-1] = (start, total_duration, text)
    lines: list[str] = []
    for index, (start, end, text) in enumerate(items, start=1):
        lines.extend([str(index), f"{_fmt_time(start)} --> {_fmt_time(end)}", text, ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def _make_v3_annotated_screenshots(tmp: Path) -> list[Path]:
    annotations = [
        ("Final submission check: OK", "No secrets read. No live capture.", (930, 105), (245, 198, 88)),
        ("20/20 clean replay evidence", "SG/US repeated sampling with target-block crops.", (930, 105), (141, 224, 194)),
        ("Review + condition gate", "p-value, fingerprint control, and taxes/fees boundary.", (930, 105), (255, 209, 102)),
    ]
    outputs: list[Path] = []
    for idx, (src, annotation) in enumerate(zip(SCREENSHOTS, annotations), start=1):
        from PIL import ImageDraw

        title, subtitle, xy, color = annotation
        img = _fit_image(src)
        draw = ImageDraw.Draw(img)
        _label(draw, title, xy, color)
        draw.text((xy[0], xy[1] + 75), subtitle, fill=(230, 238, 233), font=_font(32))
        out = tmp / f"terminal_v3_{idx}.png"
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
                "force_style='FontName=Arial,FontSize=12,PrimaryColour=&H00FFFFFF,"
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
    if not HYPERFRAMES_POLISH.exists():
        raise FileNotFoundError(HYPERFRAMES_POLISH)

    with tempfile.TemporaryDirectory(prefix="shadowbuyer-polished-v3-") as tmp_name:
        tmp = Path(tmp_name)
        audio = tmp / "narration.wav"
        _write_narration_wav(audio)
        audio_duration = _wav_duration(audio)

        terminal_images = _make_v3_annotated_screenshots(tmp)
        intro = _video_clip_from_polish(tmp, "00_hyperframes_intro", 0, 4.0)
        raw_segments = [
            _video_clip_from_raw(tmp, "01_hero", 0, 8),
            _video_clip_from_raw(tmp, "02_two_layers", 15, 7),
            _video_clip_from_raw(tmp, "03_audit_output", 22, 5),
            _video_clip_from_raw(tmp, "04_agent_fanout", 27, 5.2),
        ]
        still_durations = [7.5, 9.0, 9.5]
        still_segments = [
            _video_clip_from_image(tmp, image, f"terminal_{idx}", duration)
            for idx, (image, duration) in enumerate(zip(terminal_images, still_durations), start=1)
        ]

        base_duration = 4 + 8 + 7 + 5 + 5.2 + sum(still_durations)
        outro_duration = max(5.0, audio_duration - base_duration + 0.5)
        outro = _video_clip_from_polish(tmp, "99_hyperframes_outro", 4.0, min(6.0, outro_duration))

        if outro_duration > 6.0:
            outro_card = _make_outro(tmp)
            outro_still = _video_clip_from_image(tmp, outro_card, "99_outro_hold", outro_duration - 6.0)
            outro_segments = [outro, outro_still]
        else:
            outro_segments = [outro]

        silent = tmp / "silent_v3.mp4"
        _concat([intro, *raw_segments, *still_segments, *outro_segments], silent)

        total_duration = base_duration + outro_duration
        _write_v3_srt(OUTPUT_SRT, total_duration)
        burned_video = tmp / "burned_video_only.mp4"
        _burn_subtitles_video_only(silent, OUTPUT_SRT, burned_video)
        _mux_audio(burned_video, audio, OUTPUT_CAPTIONED)
        _mux_audio(silent, audio, OUTPUT_MP4)

    print(OUTPUT_MP4)
    print(OUTPUT_CAPTIONED)
    print(OUTPUT_SRT)


if __name__ == "__main__":
    main()
