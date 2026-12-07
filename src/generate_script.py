"""Generate viral 38-46s 3D Science Shorts using Kallaway's Short-Form Storytelling + 9 Creator Skills."""

from __future__ import annotations

import random
from typing import Any

from src.llm_router import call_llm_json
from src.utils import get_logger

logger = get_logger("science_script")

import re

_BANNED_YESNO_RE = re.compile(r"(?:comment\s+)?(?:yes\s*(?:or|/|,)\s*no(?:\s+and\s+subscribe)?[?!.]*)", re.IGNORECASE)
def _strip_yesno(text: str) -> str:
    s = _BANNED_YESNO_RE.sub("", str(text or "")).strip()
    return re.sub(r"\s{2,}", " ", s).strip(" ,")

SCIENCE_PILLARS: dict[str, str] = {
    "human_body_3d": "Mind-blowing 3D human anatomy 'What happens if...' breakdown (e.g., holding breath, 48h no sleep, 5 energy drinks, eye twitching, cracking knuckles).",
    "deep_space_3d": "Extreme cosmic 'What happens if...' scenario (e.g., falling into Jupiter, touching Saturn's rings, glass-rain planet, stepping outside a spacesuit for 2 seconds).",
    "deep_ocean_3d": "Extreme deep-sea & Mariana Trench science (e.g., human body at 11,000 meters pressure, giant squid eyes, underwater volcanic vents, midnight zone bioluminescence).",
    "extreme_physics_3d": "Mind-bending Earth & physics 'What happens if...' (e.g., Earth stops spinning for 1 second, oxygen vanishes for 5 seconds, dropping steel into a volcano).",
}

SYSTEM_PROMPT = """You are an elite viral 3D Science YouTube Shorts scriptwriter for @Inside_And_Beyond_01 (USA/Global audience).
Follow the EXACT Short-Form Storytelling Framework (zero fluff, simple everyday words, clear sentence-to-sentence logic):

MANDATORY 6-SCENE STRUCTURE (105-125 spoken words total, ~40-46 seconds):
- "hook" (Four S's: Subject in sentence 1, clear Stakes, Simple words, Superclear): 8-13 words that stop the scroll in 2 seconds.
- Scene 1 (LOCK-IN ZONE): Convince the viewer the rest is worth watching (clarify contrast vs common belief, tease proof, or double down on the hook).
- Scene 2 & Scene 3 (BODY BLOCK 1 — Dopamine Hit #1): Reveal the first surprising physical/scientific chain reaction with exact numbers.
- Scene 4 (20-25s REHOOK — Attention Reset): Start with 1 clean contrast/curiosity pivot (e.g., "That sounds rough, but what happens to your brain next is even wilder...") to reset attention.
- Scene 5 & Scene 6 (BODY BLOCK 2 — Dopamine Hit #2): Deliver the second non-obvious scientific payoff so viewers feel compelled to subscribe.
- "final_mindblow" (DIRECT 1-LINE CTA — NO slow closing summary): Ask ONE sharp, curiosity-driven topic question (STRICTLY NEVER say "yes or no" or "comment yes or no") + natural subscribe line.

CAPTIONS THAT CONVERT RULE:
- "description": Do NOT just repeat the video. Add 1 bonus fascinating scientific fact not mentioned in the audio + natural question + 5 hashtags.
- "pinned_comment": A punchy 1-line debate/question comment to post immediately after upload.

Output STRICT JSON with these exact keys:
{
  "title": "Curiosity-gap science title under 56 chars + 1 emoji + #Shorts",
  "hook": "Four S's 2-second scroll-stopping hook (8-13 words)",
  "scenes": [
    {
      "role": "lock_in | body_1 | rehook | body_2",
      "narration": "1-2 simple, punchy, crystal-clear sentences (12-17 words)",
      "image_prompt": "Glowing 3D stylized scientific visualization matching this exact beat (strictly NO text, NO labels, NO gore)"
    }
  ],
  "final_mindblow": "Sharp topic-specific curiosity question + natural subscribe line, NO yes-or-no (14-20 words)",
  "description": "Bonus science fact + engaging question + 5 relevant hashtags",
  "pinned_comment": "Short engaging 1-line comment with 1 emoji to spark replies",
  "tags": ["science", "what if", "3d animation", "space", "human body", "deep ocean", "shorts"],
  "topic_slug": "short-unique-kebab-slug"
}

Provide EXACTLY 6 scenes in "scenes". Strictly 100% advertiser-friendly.
"""


def choose_pillar_80_20(history: list[dict[str, Any]] | None = None, preferred_pillar: str | None = None) -> str:
    """Skill #9: 80/20 winner-pillar exploitation once history has view stats, else balanced exploration."""
    if preferred_pillar in SCIENCE_PILLARS:
        return preferred_pillar
    if history and random.random() < 0.80:
        scores: dict[str, list[float]] = {}
        for item in history:
            p = item.get("pillar")
            v = item.get("views")
            if p in SCIENCE_PILLARS and isinstance(v, (int, float)) and v > 0:
                scores.setdefault(p, []).append(float(v))
        if scores:
            best = max(scores.items(), key=lambda kv: sum(kv[1]) / len(kv[1]))[0]
            logger.info("80/20 Analytics selected winning pillar: %s", best)
            return best
    return random.choice(list(SCIENCE_PILLARS.keys()))



def get_ceo_radar_hint() -> str:
    """Reads Master Empire CEO v6.0 directives & 8-Niche Competitor Radar angle (crash-safe)."""
    try:
        import json as _json
        from pathlib import Path as _Path
        p = _Path("config/ceo_directives.json")
        if not p.exists():
            return ""
        d = _json.loads(p.read_text(encoding="utf-8"))
        parts: list[str] = []
        angle = str((d.get("radar_opportunity") or {}).get("recommended_angle") or "").strip()
        if angle:
            parts.append(f"TRENDING NICHE DEMAND (100% original science mystery short, NEVER copy): {angle}")
        winners = [str(w) for w in (d.get("winner_hooks") or [])[-3:] if w]
        if winners:
            parts.append("PROVEN WINNER HOOKS TO EMULATE: " + " | ".join(winners))
        avoids = [str(a) for a in (d.get("avoid_lessons") or [])[-3:] if a]
        if avoids:
            parts.append("AVOID: " + " | ".join(avoids))
        return ("\n" + "\n".join(parts)) if parts else ""
    except Exception:
        return ""


def generate_science_short(
    used_topics: list[str],
    preferred_pillar: str | None = None,
    history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    pillar = choose_pillar_80_20(history, preferred_pillar)
    recent = ", ".join(used_topics[-25:]) if used_topics else "none yet"
    user_prompt = (
        f"Pillar: {pillar} — {SCIENCE_PILLARS[pillar]}\n"
        f"Already used topics (DO NOT repeat): {recent}\n"
        "Apply the Four S's Hook -> Lock-In Zone -> Body Block 1 -> 20s Rehook -> Body Block 2 -> Direct CTA."
    )
    user_prompt = user_prompt + get_ceo_radar_hint()
    data = call_llm_json(SYSTEM_PROMPT, user_prompt, temperature=0.78, max_tokens=2600, tag="science_script")
    scenes = data.get("scenes") or []
    if len(scenes) < 6:
        raise ValueError(f"Expected 6 science scenes, got {len(scenes)}")
    data["scenes"] = scenes[:6]
    data["pillar"] = pillar
    if "#Shorts" not in str(data.get("title", "")):
        data["title"] = f"{str(data.get('title', 'What Happens If')).strip()[:85]} #Shorts"
    logger.info("Generated 9-skill science short [%s]: %s", pillar, data["title"])
    return data
