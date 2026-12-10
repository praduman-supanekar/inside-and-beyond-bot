"""Generate viral 38-46s 3D Science Shorts with Anti-Repetition Pillar Rotation + Human Authorship Rules."""

from __future__ import annotations

import random
import re
from typing import Any

from src.anti_repetition import HARD_COOLDOWN_TERMS, sanitize_title
from src.llm_router import call_llm_json
from src.utils import get_logger

logger = get_logger("science_script")

OUTRO_BAN_RE = re.compile(
    r"\b(subscribe|yes or no|comment below|comment yes|follow for more|thanks for watching)\b",
    re.IGNORECASE,
)


def strip_robotic_outro(text: str) -> str:
    """Strip any robotic 'yes or no / subscribe / comment' outro so the Short ends on a clean seamless loop."""
    clean = str(text or "").strip()
    if not clean:
        return ""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean) if s.strip()]
    kept = [s for s in sentences if not OUTRO_BAN_RE.search(s)]
    return " ".join(kept).strip()

SCIENCE_PILLARS: dict[str, str] = {
    "human_body_3d": (
        "Mind-blowing 3D human anatomy 'What happens if...' breakdown "
        "(e.g., holding breath for 90s, 48h without sleep, brain freeze mechanics, "
        "why eyes twitch, bone healing timelapse, stomach acid vs metal)."
    ),
    "deep_space_3d": (
        "Extreme cosmic 'What happens if...' scenario "
        "(e.g., falling into Jupiter's metallic hydrogen core, glass-rain exoplanet HD 189733b, "
        "stepping outside a spacesuit for 2 seconds, neutron star teaspoon density, tidally locked worlds)."
    ),
    "deep_ocean_3d": (
        "Surprising oceanography & underwater physics phenomena "
        "(e.g., underwater brine pool lakes, Denmark Strait underwater waterfall, "
        "sunken shipwreck reef transformation, ocean acoustic shadow zones, tectonic trench subduction). "
        "STRICTLY AVOID Mariana Trench 11,000m pressure, hydrothermal vents, deep-sea waves, giant squids, whales, or submarines."
    ),
    "extreme_physics_3d": (
        "Mind-bending Earth & physics 'What happens if...' "
        "(e.g., Earth stops spinning for 1 second, oxygen vanishes for 5 seconds, "
        "dropping a tungsten rod from orbit, lightning striking sand to form fulgurite, superheated water flash-boiling)."
    ),
}

SYSTEM_PROMPT = """You are an elite viral Science YouTube Shorts scriptwriter for @Inside_And_Beyond_01 (USA/Global audience).
Follow the EXACT Short-Form Storytelling Framework (zero fluff, simple everyday words, clear sentence-to-sentence logic):

HUMAN AUTHORSHIP & ANTI-AI-SLOP RULES (MANDATORY):
- Explain the REAL physical/biological cause-and-effect mechanism using at least 2 concrete real-world measurements (exact temperatures, speeds, forces, timescales, or percentages).
- NEVER use lazy generic filler phrases like "next is even wilder", "you won't believe what happens next", or vague sci-fi hype. Every sentence must advance a real scientific chain reaction.
- Vary your hook style across runs (surprising question, counter-intuitive myth bust, micro-experiment, or dramatic scale comparison).
- NEVER include raw snake_case identifiers (like deep_ocean_3d) in the title or narration.

MANDATORY 6-SCENE STRUCTURE (105-125 spoken words total, ~40-46 seconds):
- "hook" (Four S's: Subject in sentence 1, clear Stakes, Simple words, Superclear): 8-13 words that stop the scroll in 2 seconds.
- Scene 1 (LOCK-IN ZONE): Clarify the surprising contrast vs common belief and set up the exact physical chain reaction.
- Scene 2 & Scene 3 (BODY BLOCK 1 — Dopamine Hit #1): Reveal the first surprising physical/scientific chain reaction with exact numbers.
- Scene 4 (20-25s REHOOK — Attention Reset): Pivot to a deeper, non-obvious secondary effect using a specific scientific detail (NO generic "even wilder" filler).
- Scene 5 & Scene 6 (BODY BLOCK 2 — Dopamine Hit #2): Deliver the second non-obvious scientific payoff with a Content Sandwich mini-hook every 7-10 seconds (e.g. "Unless...", "Except one detail changes everything...").
- "final_mindblow" (SEAMLESS LOOP PAYOFF — ZERO OUTRO): End with 1 punchy scientific payoff line (10-16 words) that flows naturally back into "hook" so viewers rewatch past 100% APV. NEVER say "subscribe", "yes or no", "comment below", or "follow for more"!

CAPTIONS THAT CONVERT RULE:
- "description" (High-RPM US STEM Authority): Cite 1 real scientific source/agency/study (e.g. NASA, NOAA, Nature, MIT) + 1 bonus scientific fact NOT spoken in the audio + engaging question + 6 US-relevant hashtags.
- "pinned_comment": A punchy 1-line debate/question comment to post immediately after upload.

Output STRICT JSON with these exact keys:
{
  "title": "Sharp US curiosity-question science title under 56 chars (e.g. Why Does... / What Happens If...) + 1 emoji + #Shorts",
  "hook": "Four S's 2-second scroll-stopping hook (8-13 words)",
  "scenes": [
    {
      "role": "lock_in | body_1 | rehook | body_2",
      "narration": "1-2 simple, punchy, crystal-clear sentences (12-17 words)",
      "image_prompt": "Specific scientific visual subject matching this exact beat (strictly NO text, NO labels, NO gore)"
    }
  ],
  "final_mindblow": "Punchy seamless-loop closing line (10-16 words, ZERO subscribe/yes-or-no/comment CTA)",
  "description": "Bonus science fact + engaging question + 5 relevant hashtags",
  "pinned_comment": "Short engaging 1-line comment with 1 emoji to spark replies",
  "tags": ["science", "what if", "3d animation", "space", "human body", "physics", "shorts"],
  "topic_slug": "short-unique-kebab-slug"
}

Provide EXACTLY 6 scenes in "scenes". Strictly 100% advertiser-friendly.
"""


def choose_pillar_rotated(
    history: list[dict[str, Any]] | None = None,
    preferred_pillar: str | None = None,
    exclude_pillars: set[str] | None = None,
) -> str:
    """Balanced pillar rotation: NEVER repeats the same pillar 2 runs in a row and prevents single-pillar lock-in."""
    all_pillars = list(SCIENCE_PILLARS.keys())
    if preferred_pillar in SCIENCE_PILLARS and (not exclude_pillars or preferred_pillar not in exclude_pillars):
        return preferred_pillar

    blocked = set(exclude_pillars or set())
    recent_pillars: list[str] = []
    if history:
        for item in history[-4:]:
            if isinstance(item, dict) and item.get("pillar") in SCIENCE_PILLARS:
                recent_pillars.append(str(item["pillar"]))

    # Hard guard: never repeat the immediately previous pillar
    if recent_pillars:
        blocked.add(recent_pillars[-1])

    # Saturation guard: if any pillar appeared 2+ times in last 4 runs, cool it down
    for p in all_pillars:
        if recent_pillars.count(p) >= 2:
            blocked.add(p)

    # Also keep deep_ocean_3d deprioritized if history is empty (freshly recovering from 9/10 ocean saturation)
    eligible = [p for p in all_pillars if p not in blocked]
    if not eligible:
        eligible = [p for p in all_pillars if not recent_pillars or p != recent_pillars[-1]] or all_pillars

    # Mild 60/40 preference among ELIGIBLE pillars only (never overrides rotation guard)
    if history and len(eligible) > 1 and random.random() < 0.60:
        scores: dict[str, list[float]] = {}
        for item in history:
            p = item.get("pillar")
            v = item.get("views")
            if p in eligible and isinstance(v, (int, float)) and v > 0:
                scores.setdefault(str(p), []).append(float(v))
        if scores:
            best = max(scores.items(), key=lambda kv: sum(kv[1]) / len(kv[1]))[0]
            logger.info("Rotated analytics selected eligible pillar: %s (blocked=%s)", best, sorted(blocked))
            return best

    # Prefer least-recently-used eligible pillar
    non_recent = [p for p in eligible if p not in recent_pillars]
    chosen = random.choice(non_recent or eligible)
    logger.info("Rotated pillar selected: %s (blocked=%s)", chosen, sorted(blocked))
    return chosen


def choose_pillar_80_20(history: list[dict[str, Any]] | None = None, preferred_pillar: str | None = None) -> str:
    """Backwards-compatible alias delegating to the anti-lock-in pillar rotator."""
    return choose_pillar_rotated(history=history, preferred_pillar=preferred_pillar)


def generate_science_short(
    used_topics: list[str],
    preferred_pillar: str | None = None,
    history: list[dict[str, Any]] | None = None,
    ceo_directives: dict[str, Any] | None = None,
    banned_stories: list[str] | None = None,
    exclude_pillars: set[str] | None = None,
) -> dict[str, Any]:
    pillar = choose_pillar_rotated(history=history, preferred_pillar=preferred_pillar, exclude_pillars=exclude_pillars)
    recent = ", ".join(used_topics[-25:]) if used_topics else "none yet"
    ceo = ceo_directives or {}

    extra_blocks: list[str] = [
        f"HARD COOLDOWN — STRICTLY FORBIDDEN TOPICS/TERMS: {', '.join(HARD_COOLDOWN_TERMS[:14])}.",
    ]
    if banned_stories:
        extra_blocks.append(f"REJECTED DRAFTS FROM THIS RUN (pick a COMPLETELY different subject): {'; '.join(banned_stories)}")
    if ceo.get("banned_topics"):
        extra_blocks.append(f"CEO BANNED TOPICS: {', '.join(str(x) for x in ceo['banned_topics'][:10])}")
    if ceo.get("avoid_lessons"):
        extra_blocks.append(f"CEO AVOID LESSONS: {', '.join(str(x) for x in ceo['avoid_lessons'][:6])}")
    if ceo.get("winner_hooks"):
        extra_blocks.append(f"CEO HIGH-RETENTION HOOK PATTERNS (inspire structure, never copy topic): {', '.join(str(x) for x in ceo['winner_hooks'][:4])}")
    if ceo.get("radar_hint"):
        extra_blocks.append(f"CEO OPPORTUNITY RADAR HINT: {ceo['radar_hint']}")

    user_prompt = (
        f"Pillar: {pillar} — {SCIENCE_PILLARS[pillar]}\n"
        f"Already used topics (DO NOT repeat): {recent}\n"
        + "\n".join(extra_blocks)
        + "\nApply the 3-Second Hook -> Lock-In -> Content Sandwich Mini-Hooks every 7-10s -> Body Block 2 -> Seamless Loop Payoff (NO subscribe or yes/no outro)."
    )
    data = call_llm_json(SYSTEM_PROMPT, user_prompt, temperature=0.80, max_tokens=2600, tag="science_script")
    scenes = data.get("scenes") or []
    if len(scenes) < 6:
        raise ValueError(f"Expected 6 science scenes, got {len(scenes)}")
    data["scenes"] = scenes[:6]
    data["pillar"] = pillar
    data["title"] = sanitize_title(str(data.get("title", "")))
    data["final_mindblow"] = strip_robotic_outro(str(data.get("final_mindblow", "")))
    logger.info("Generated v3 anti-slop science short [%s]: %s", pillar, data["title"])
    return data
