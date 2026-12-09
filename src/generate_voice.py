"""Crisp, engaging Science narrator with rotating anti-slop voice profiles, smart breath pacing & studio EQ."""

from __future__ import annotations

import asyncio
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from src.utils import get_logger

logger = get_logger("science_voice")

SCIENCE_VOICES = [
    ("en-US-EricNeural", "+1%", "+0Hz"),
    ("en-US-GuyNeural", "+0%", "+0Hz"),
    ("en-US-SteffanNeural", "+0%", "+0Hz"),
]


def _clean_tts_text(text: str) -> str:
    txt = str(text or "")
    txt = txt.replace("\u2014", ", ").replace("\u2013", ", ").replace("\u2018", "'").replace("\u2019", "'")
    txt = txt.replace("\u201c", '"').replace("\u201d", '"')
    txt = re.sub(r"[^\x20-\x7E]", " ", txt)
    txt = re.sub(r"\s{2,}", " ", txt).strip()
    return txt or "Here is what actually happens inside your body."


def _probe_duration(path: Path) -> float:
    return max(
        0.7,
        float(
            subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
                text=True,
            ).strip()
        ),
    )


async def _synth_once(text: str, voice: str, rate: str, pitch: str, out_mp3: Path) -> None:
    import edge_tts

    await edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch).save(str(out_mp3))


def _ordered_voices(preferred_voice: tuple[str, str, str] | None = None) -> list[tuple[str, str, str]]:
    if not preferred_voice:
        return list(SCIENCE_VOICES)
    ordered = [preferred_voice]
    for item in SCIENCE_VOICES:
        if item[0] != preferred_voice[0]:
            ordered.append(item)
    return ordered


def _synth_with_retry(
    text: str,
    out_mp3: Path,
    preferred_voice: tuple[str, str, str] | None = None,
) -> str:
    clean = _clean_tts_text(text)
    last_err: Exception | None = None
    for idx, (v, r, p) in enumerate(_ordered_voices(preferred_voice), start=1):
        try:
            if idx > 1:
                time.sleep(1.2)
            asyncio.run(_synth_once(clean, v, r, p, out_mp3))
            if out_mp3.exists() and out_mp3.stat().st_size > 1000:
                return v
        except Exception as exc:
            last_err = exc
            logger.warning("Edge-TTS attempt #%d (%s) failed: %s", idx, v, exc)
    raise RuntimeError(f"Edge-TTS failed across all voices: {last_err}")


def _make_silence(dur_sec: float, out_wav: Path) -> Path:
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", f"{dur_sec:.2f}", str(out_wav)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_wav


def _choose_pause_sec(seg_idx: int, total_segs: int, text: str) -> float:
    if seg_idx == total_segs - 1:
        return 0.0
    if seg_idx == total_segs - 2:
        return 0.42
    if seg_idx == 0:
        return 0.28
    return 0.10


def generate_science_voiceover(
    segments: list[str],
    mp3_path: Path,
    preferred_voice: tuple[str, str, str] | None = None,
) -> dict[str, Any]:
    mp3_path.parent.mkdir(parents=True, exist_ok=True)
    timings: list[dict[str, float]] = []
    with tempfile.TemporaryDirectory(prefix="sci_tts_") as td:
        tmp = Path(td)
        concat_lines: list[str] = []
        cursor = 0.0
        used_voice = preferred_voice[0] if preferred_voice else SCIENCE_VOICES[0][0]
        for i, seg_text in enumerate(segments):
            p_mp3 = tmp / f"s_{i}.mp3"
            p_wav = tmp / f"s_{i}.wav"
            used_voice = _synth_with_retry(seg_text, p_mp3, preferred_voice=preferred_voice)
            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", str(p_mp3),
                    "-af", "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_silence=0.06:start_threshold=-45dB,areverse",
                    "-ar", "24000", "-ac", "1", str(p_wav),
                ],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            dur = _probe_duration(p_wav)
            timings.append({"start": round(cursor, 2), "end": round(cursor + dur, 2), "duration": round(dur, 2)})
            concat_lines.append(f"file '{p_wav.as_posix()}'")
            cursor += dur
            pause = _choose_pause_sec(i, len(segments), seg_text)
            if pause > 0.0:
                g_wav = _make_silence(pause, tmp / f"gap_{i}.wav")
                concat_lines.append(f"file '{g_wav.as_posix()}'")
                cursor += pause

        concat = tmp / "concat.txt"
        concat.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")
        raw_wav = tmp / "raw.wav"
        subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat), "-c:a", "pcm_s16le", str(raw_wav)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        studio_af = "highpass=f=80,lowshelf=g=2.5:f=180,acompressor=threshold=-18dB:ratio=2.2:attack=15:release=160,loudnorm=I=-15:TP=-1.5:LRA=9"
        subprocess.run(["ffmpeg", "-y", "-i", str(raw_wav), "-af", studio_af, "-c:a", "libmp3lame", "-b:a", "192k", str(mp3_path)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    total_sec = round(cursor + 0.9, 2)
    climax_start = timings[-1]["start"] if timings else max(1.0, total_sec - 4.5)
    logger.info("Synthesized science narration (%s): %.1fs total", used_voice, total_sec)
    return {"durationSec": total_sec, "climaxStartSec": climax_start, "timings": timings, "voice": used_voice}
