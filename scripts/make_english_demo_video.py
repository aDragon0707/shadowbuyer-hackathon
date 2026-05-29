"""Generate a local English narrated demo video.

This script is intentionally local-only:
- no live Booking capture
- no .env reads
- no network calls beyond localhost
- no external recording service
"""

from __future__ import annotations

import argparse
import html
import socket
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

from playwright.sync_api import sync_playwright


REPO_ROOT = Path(__file__).resolve().parents[1]
DEMO_DIR = REPO_ROOT / "demo"
OUTPUT = DEMO_DIR / "shadowbuyer_english_demo.mp4"
PORT = 8765

NARRATION = """ShadowBuyer is a Bright Data powered Booking market transparency evidence agent.
Most agents simply scrape rows. ShadowBuyer produces an evidence package that can be reviewed after the run.

Bright Data is the sensing layer. It gives the agent country targeted public web access, Web Unlocker routing, and geo preflight before any sample is labeled clean evidence.

The demo separates two evidence layers. The main evidence is the stable Singapore and United States replay: twenty out of twenty clean captures, repeated sampling, screenshots, target crops, hashes, and a condition gate.

The live expansion proof is separate. The United States, Singapore, Great Britain, and Germany probe produced four out of four clean captures, but it is single sample live proof. It is not a statistical conclusion.

ShadowBuyer keeps raw HTML, rendered screenshots, target crops, SHA two fifty six hashes, extraction provenance, manifest, report, and claim boundaries. Dirty, blocked, timeout, or geo mismatched samples stay in the trail and are not relabeled as clean.

For the replay evidence, the displayed price lens and the gross estimate lens differ between Singapore and the United States. The tax and fee condition is also different: Singapore shows included, while the United States path is excluded or not included. That is why the condition gate blocks a naive same-offer comparison.

The business value is simple. Hotel revenue teams can audit how online travel agencies display the same room, taxes, fees, promotions, inventory signals, and conditions across markets. Policy teams can inspect public fee transparency patterns with conservative methodology notes.

ShadowBuyer does not claim legal discrimination or platform wide conclusions. It reports bounded consumer facing transparency evidence backed by Bright Data and replayable artifacts.
"""


def _port_is_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.25)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _start_server(port: int) -> subprocess.Popen[str] | None:
    if _port_is_open(port):
        return None
    return subprocess.Popen(
        [
            sys.executable,
            "-m",
            "http.server",
            str(port),
            "--bind",
            "127.0.0.1",
            "--directory",
            str(DEMO_DIR),
        ],
        cwd=REPO_ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )


def _write_narration_wav(path: Path, voice: str = "Microsoft Zira Desktop") -> None:
    escaped_text = NARRATION.replace("'", "''")
    escaped_path = str(path).replace("'", "''")
    escaped_voice = voice.replace("'", "''")
    script = f"""
Add-Type -AssemblyName System.Speech
$s = [System.Speech.Synthesis.SpeechSynthesizer]::new()
$s.SelectVoice('{escaped_voice}')
$s.Rate = 0
$s.Volume = 100
$s.SetOutputToWaveFile('{escaped_path}')
$s.Speak('{escaped_text}')
$s.Dispose()
"""
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True)


def _wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wav:
        return wav.getnframes() / float(wav.getframerate())


def _stage_html() -> str:
    terminal = """$ python scripts\\final_submission_check.py
OK: required assets present and current public docs pass claim-boundary scan.

$ python scripts\\demo_all.py
Captures: 20/20 clean
Primary p-value: 1.593791168806624e-05
Boundary: bounded consumer-facing transparency audit."""
    return f"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<title>ShadowBuyer English Demo Stage</title>
<style>
  :root {{ color-scheme: dark; font-family: Inter, Segoe UI, Arial, sans-serif; }}
  body {{ margin: 0; background: #07100f; color: #f7fbf8; }}
  .stage {{ min-height: 100vh; display: grid; grid-template-columns: 1.2fr .8fr; gap: 24px; padding: 28px; box-sizing: border-box; }}
  iframe {{ width: 100%; height: calc(100vh - 56px); border: 1px solid rgba(255,255,255,.18); border-radius: 14px; background: white; }}
  aside {{ display: flex; flex-direction: column; gap: 16px; }}
  h1 {{ font-size: 36px; line-height: 1.05; margin: 0; }}
  h2 {{ font-size: 18px; margin: 0 0 8px; color: #8de0c2; }}
  p, li {{ font-size: 18px; line-height: 1.45; color: #dce8e1; }}
  .card {{ border: 1px solid rgba(255,255,255,.16); border-radius: 12px; padding: 18px; background: rgba(255,255,255,.06); }}
  .metric {{ display: grid; grid-template-columns: 92px 1fr; gap: 12px; align-items: center; }}
  .metric b {{ font-size: 34px; color: #ffd166; }}
  pre {{ white-space: pre-wrap; font-size: 15px; line-height: 1.45; color: #d7ffdf; background: #02110b; padding: 16px; border-radius: 10px; border: 1px solid rgba(141,224,194,.35); }}
  .boundary {{ color: #ffdf99; }}
</style>
<body>
  <main class="stage">
    <iframe src="/index.html" title="ShadowBuyer demo page"></iframe>
    <aside>
      <h1>ShadowBuyer</h1>
      <p>Bright Data-powered Booking market transparency evidence agent.</p>
      <section class="card">
        <h2>Two Evidence Layers</h2>
        <div class="metric"><b>20/20</b><span>SG/US clean replay captures with repeated sampling.</span></div>
        <div class="metric"><b>4/4</b><span>US/SG/GB/DE single-sample live expansion proof.</span></div>
      </section>
      <section class="card">
        <h2>Local Demo Receipt</h2>
        <pre>{html.escape(terminal)}</pre>
      </section>
      <section class="card boundary">
        No legal discrimination claim. No platform-wide conclusion. Four-country live proof is not statistical inference.
      </section>
    </aside>
  </main>
</body>
</html>"""


def _record_stage(url: str, out_dir: Path, duration: float) -> Path:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1600, "height": 900},
            record_video_dir=str(out_dir),
            record_video_size={"width": 1600, "height": 900},
        )
        page = context.new_page()
        page.set_content(_stage_html(), wait_until="load")
        page.wait_for_timeout(1000)

        iframe = page.frame_locator("iframe").locator("body")
        steps = [
            (0, 0.18),
            (650, 0.18),
            (1150, 0.18),
            (1850, 0.18),
            (2600, 0.18),
            (3350, 0.18),
            (4200, 0.10),
        ]
        elapsed = 0.0
        for y, fraction in steps:
            page.frame_locator("iframe").locator("body").evaluate(
                "(body, y) => window.scrollTo({ top: y, behavior: 'smooth' })",
                y,
            )
            wait = max(1.5, duration * fraction)
            page.wait_for_timeout(int(wait * 1000))
            elapsed += wait
        if elapsed < duration:
            page.wait_for_timeout(int((duration - elapsed) * 1000))

        video_path = Path(page.video.path())
        context.close()
        browser.close()
    return video_path


def _mux(video: Path, audio: Path, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video),
            "-i",
            str(audio),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(output),
        ],
        check=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a local English narrated ShadowBuyer demo video.")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()

    server = _start_server(PORT)
    if server is not None:
        time.sleep(1)

    with tempfile.TemporaryDirectory(prefix="shadowbuyer-video-") as tmp:
        tmp_dir = Path(tmp)
        narration = tmp_dir / "narration.wav"
        _write_narration_wav(narration)
        duration = _wav_duration(narration)
        video = _record_stage(f"http://127.0.0.1:{PORT}/index.html", tmp_dir, duration)
        _mux(video, narration, args.output)

    if server is not None:
        server.terminate()

    print(args.output)


if __name__ == "__main__":
    main()
