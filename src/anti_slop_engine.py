"""Anti-AI-Slop Engine for @Inside_And_Beyond_01: rotating visual styles, voice profiles, and Gemini Vision QA."""

from __future__ import annotations

import base64
import json
import os
import random
import urllib.request
from pathlib import Path
from typing import Any

from src.utils import get_logger

logger = get_logger("science_antislop")

# 4 genuinely distinct visual treatments so thumbnails & frames never look photocopied
SCIENCE_VISUAL_STYLES: list[dict[str, str]] = [
    {
        "id": "macro_electron_microscope",
        "label": "Macro Electron Lab",
        "prompt_suffix": (
            "photorealistic scanning electron microscope and studio macro scientific photography, "
            "crisp silver cobalt and teal rim lighting, razor-sharp shallow depth of field, "
            "dark obsidian optical stage, vertical 9:16 composition, strictly no text, no labels, no letters, no watermark"
        ),
    },
    {
        "id": "nasa_space_cinematic",
        "label": "IMAX Documentary",
        "prompt_suffix": (
            "IMAX documentary realism cinematography, authentic optical lens flare and high-contrast natural lighting, "
            "deep velvet shadow backdrop, realistic physical textures and atmospheric dust, "
            "vertical 9:16 composition, strictly no text, no labels, no letters, no watermark"
        ),
    },
    {
        "id": "architectural_cutaway_3d",
        "label": "Museum Cutaway 3D",
        "prompt_suffix": (
            "museum-grade physical glass and brushed-metal cutaway cross-section model on slate-graphite studio table, "
            "warm tungsten key light with cool sapphire fill, ultra-clean precision engineering aesthetic, "
            "vertical 9:16 composition, strictly no text, no labels, no letters, no watermark"
        ),
    },
    {
        "id": "xray_anatomical_lab",
        "label": "Optical X-Ray Lab",
        "prompt_suffix": (
            "high-end medical optical tomography and translucent glass laboratory visualization, "
            "subtle amber and ice-blue subsurface scattering, clean dark-room studio background, "
            "vertical 9:16 composition, strictly no text, no labels, no letters, no watermark"
        ),
    },
]

# 3 rotating Edge-TTS voice profiles so audio never sounds monotonous across uploads
SCIENCE_VOICE_PROFILES: list[dict[str, str]] = [
    {"id": "eric_crisp", "voice": "en-US-EricNeural", "rate": "+2%", "pitch": "+0Hz"},
    {"id": "guy_documentary", "voice": "en-US-GuyNeural", "rate": "+0%", "pitch": "-1Hz"},
    {"id": "steffan_curious", "voice": "en-US-SteffanNeural", "rate": "+1%", "pitch": "+1Hz"},
]


def choose_visual_style(history: list[dict[str, Any]] | None = None) -> dict[str, str]:
    """Rotate visual style, avoiding the last 2 styles used in video_history.json."""
    recent_ids = {
        str(h.get("visual_style") or "").strip()
        for h in (history or [])[-2:]
        if isinstance(h, dict) and h.get("visual_style")
    }
    candidates = [s for s in SCIENCE_VISUAL_STYLES if s["id"] not in recent_ids]
    chosen = random.choice(candidates or SCIENCE_VISUAL_STYLES)
    logger.info("Selected anti-slop visual style: %s", chosen["id"])
    return chosen


def choose_voice_profile(history: list[dict[str, Any]] | None = None) -> dict[str, str]:
    """Rotate narrator voice profile, never repeating the immediately previous voice."""
    last_id = ""
    if history:
        for item in reversed(history):
            if isinstance(item, dict) and item.get("voice_profile"):
                last_id = str(item["voice_profile"]).strip()
                break
    candidates = [v for v in SCIENCE_VOICE_PROFILES if v["id"] != last_id]
    chosen = random.choice(candidates or SCIENCE_VOICE_PROFILES)
    logger.info("Selected anti-slop voice profile: %s (%s)", chosen["id"], chosen["voice"])
    return chosen


def inspect_frames_with_gemini_vision(
    frame_paths: list[Path],
    title: str,
    style_id: str,
    max_frames: int = 2,
) -> dict[str, Any]:
    """Pre-upload Gemini Vision QA check for garbled text, visual glitches, or AI-slop repetition."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or api_key.startswith("gsk_"):
        return {"status": "skipped", "reason": "no_valid_gemini_key", "slop_risk": "unknown"}

    valid_files = [p for p in frame_paths if p.exists() and p.is_file()][:max_frames]
    if not valid_files:
        return {"status": "skipped", "reason": "no_frames", "slop_risk": "unknown"}

    parts: list[dict[str, Any]] = [
        {
            "text": (
                f"You are a YouTube Shorts visual quality auditor for a science channel. "
                f"Title: '{title}'. Target style: '{style_id}'. "
                "Inspect these generated frames and return STRICT JSON: "
                '{"slop_risk": "low|medium|high", "has_garbled_text": true/false, "notes": "short 1-sentence verdict"}.'
            )
        }
    ]
    for fp in valid_files:
        b64 = base64.b64encode(fp.read_bytes()).decode("ascii")
        mime = "image/png" if fp.suffix.lower() == ".png" else "image/jpeg"
        parts.append({"inline_data": {"mime_type": mime, "data": b64}})

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
    }
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        text = (
            (((raw.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [{}])[0].get("text") or "{}"
        )
        parsed = json.loads(text)
        result = {
            "status": "checked",
            "slop_risk": str(parsed.get("slop_risk") or "low").lower(),
            "has_garbled_text": bool(parsed.get("has_garbled_text", False)),
            "notes": str(parsed.get("notes") or "").strip()[:180],
        }
        logger.info("Gemini Vision QA: risk=%s garbled=%s — %s", result["slop_risk"], result["has_garbled_text"], result["notes"])
        return result
    except Exception as exc:
        logger.warning("Gemini Vision QA skipped gracefully: %s", exc)
        return {"status": "skipped", "reason": str(exc)[:120], "slop_risk": "unknown"}
