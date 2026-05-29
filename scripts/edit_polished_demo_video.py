"""Create the HyperFrames-polished v2 ShadowBuyer demo video.

Keeps the prior v1 output intact and writes:
- demo/shadowbuyer_final_english_demo_v2.mp4
- demo/shadowbuyer_final_english_demo_v2_captioned.mp4
- demo/shadowbuyer_final_english_demo_v2.srt
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from edit_mixed_demo_video import (
    DEMO_DIR,
    _burn_subtitles,
    _concat,
    _make_annotated_screenshots,
    _mux,
    _run,
    _video_clip_from_image,
    _video_clip_from_raw,
    _wav_duration,
    _write_narration_wav,
    _write_srt,
)


HYPERFRAMES_POLISH = DEMO_DIR / "hyperframes_shadowbuyer_v2" / "rendered" / "shadowbuyer_polish.mp4"
OUTPUT_MP4 = DEMO_DIR / "shadowbuyer_final_english_demo_v2.mp4"
OUTPUT_CAPTIONED = DEMO_DIR / "shadowbuyer_final_english_demo_v2_captioned.mp4"
OUTPUT_SRT = DEMO_DIR / "shadowbuyer_final_english_demo_v2.srt"


def _video_clip_from_polish(tmp: Path, name: str, start: float, duration: float) -> Path:
    out = tmp / f"{name}.mp4"
    _run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            str(start),
            "-t",
            str(duration),
            "-i",
            HYPERFRAMES_POLISH.as_posix(),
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


def main() -> None:
    if not HYPERFRAMES_POLISH.exists():
        raise FileNotFoundError(HYPERFRAMES_POLISH)

    with tempfile.TemporaryDirectory(prefix="shadowbuyer-polished-video-") as tmp_name:
        tmp = Path(tmp_name)
        audio = tmp / "narration.wav"
        _write_narration_wav(audio)
        audio_duration = _wav_duration(audio)

        terminal_images = _make_annotated_screenshots(tmp)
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
        outro_duration = max(5.0, audio_duration - base_duration + 1.0)
        outro = _video_clip_from_polish(tmp, "99_hyperframes_outro", 4.0, min(6.0, outro_duration))

        silent = tmp / "silent_v2.mp4"
        _concat([intro, *raw_segments, *still_segments, outro], silent)

        total_duration = base_duration + min(6.0, outro_duration)
        _write_srt(OUTPUT_SRT, total_duration)
        _mux(silent, audio, OUTPUT_SRT, OUTPUT_MP4)
        _burn_subtitles(OUTPUT_MP4, OUTPUT_SRT, OUTPUT_CAPTIONED)

    print(OUTPUT_MP4)
    print(OUTPUT_CAPTIONED)
    print(OUTPUT_SRT)


if __name__ == "__main__":
    main()
