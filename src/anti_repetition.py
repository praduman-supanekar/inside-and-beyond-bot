"""Anti-Repetition & CEO Directives Guard for @Inside_And_Beyond_01 (v3)."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Hard 30-day cooldown on burned deep-ocean / repetitive tropes seen in YT Studio audit
HARD_COOLDOWN_TERMS: tuple[str, ...] = (
    "11,000",
    "11000",
    "11km",
    "11 km",
    "mariana",
    "hydrothermal",
    "volcanic vent",
    "volcanic vents",
    "deep-sea wave",
    "deep sea wave",
    "2-km wave",
    "2 km wave",
    "giant squid",
    "squid",
    "8,000m",
    "8000m",
    "8,000 m",
    "midnight zone",
    "lanternfish",
    "whale",
    "whales",
    "submarine",
    "saturn's rings",
    "saturn rings",
)

STOPWORDS: set[str] = {
    "what", "happens", "when", "your", "body", "inside", "with", "from", "that",
    "this", "into", "over", "under", "about", "after", "before", "could", "would",
    "should", "there", "their", "they", "them", "then", "than", "just", "only",
    "even", "more", "most", "very", "here", "where", "which", "while", "how",
    "why", "who", "shorts", "short", "science", "secret", "hidden", "truth",
    "impossible", "wilder", "actually", "really", "every", "second", "seconds",
    "minute", "minutes", "human", "earth", "space", "ocean", "deep", "extreme",
}

SNAKE_CASE_RE = re.compile(r"\b[a-z0-9]+(?:_[a-z0-9]+)+\b")


def load_ceo_directives(repo_root: Path) -> dict[str, Any]:
    """Read optional config/ceo_directives.json pushed by youtube-empire-ceo."""
    path = repo_root / "config" / "ceo_directives.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def sanitize_title(raw_title: str, fallback: str = "What Happens Inside Extreme Physics #Shorts") -> str:
    """Clean accidental snake_case pillar/slug leaks, normalize spacing, and enforce #Shorts."""
    txt = str(raw_title or "").strip()
    txt = SNAKE_CASE_RE.sub("", txt)
    txt = re.sub(r"\s{2,}", " ", txt).strip(" -|:,")
    if len(txt) < 8:
        txt = fallback
    if "#shorts" not in txt.lower():
        txt = f"{txt[:84].rstrip()} #Shorts"
    if len(txt) > 95:
        base = re.sub(r"#shorts\b", "", txt, flags=re.IGNORECASE).strip()
        txt = f"{base[:85].rstrip()} #Shorts"
    return txt


def extract_science_entities(text: str) -> set[str]:
    """Extract normalized meaningful tokens (scientific nouns, numbers, units)."""
    lowered = str(text or "").lower()
    tokens = re.findall(r"[a-z0-9]{3,}", lowered)
    return {t for t in tokens if t not in STOPWORDS}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def _recent_history_items(history: list[dict[str, Any]], lookback_days: int = 30) -> list[dict[str, Any]]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    recent: list[dict[str, Any]] = []
    for item in history[-60:]:
        if not isinstance(item, dict):
            continue
        pub = str(item.get("published_at") or "").strip()
        if pub:
            try:
                dt = datetime.fromisoformat(pub.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                if dt < cutoff:
                    continue
            except Exception:
                pass
        recent.append(item)
    return recent


def validate_science_candidate(
    candidate: dict[str, Any],
    history: list[dict[str, Any]],
    used_topics: list[str],
    directives: dict[str, Any] | None = None,
    lookback_days: int = 30,
) -> tuple[bool, str]:
    """Validate a candidate science short against burned tropes, CEO bans, and 30-day history."""
    title = str(candidate.get("title") or "")
    hook = str(candidate.get("hook") or "")
    slug = str(candidate.get("topic_slug") or "")
    scenes = candidate.get("scenes") or []
    narration = " ".join(str(s.get("narration") or "") for s in scenes if isinstance(s, dict))
    combined_lower = f"{title} {hook} {slug} {narration}".lower()

    # 1. Hard cooldown on burned deep-ocean & overused tropes
    for term in HARD_COOLDOWN_TERMS:
        if term in combined_lower:
            return False, f"burned_trope:{term}"

    # 2. CEO directive banned topics
    ceo = directives or {}
    for banned in ceo.get("banned_topics") or []:
        b_clean = str(banned or "").strip().lower()
        if len(b_clean) >= 3 and b_clean in combined_lower:
            return False, f"ceo_banned:{b_clean}"

    # 3. Title snake_case leak check
    if SNAKE_CASE_RE.search(title):
        return False, "snake_case_title_leak"

    # 4. Semantic entity overlap & Jaccard check against 30-day history + used_topics
    cand_entities = extract_science_entities(f"{title} {slug} {hook}")
    recent_items = _recent_history_items(history, lookback_days=lookback_days)

    for item in recent_items:
        past_text = f"{item.get('title', '')} {item.get('topic', '')}"
        past_entities = extract_science_entities(past_text)
        overlap = cand_entities & past_entities
        jac = _jaccard(cand_entities, past_entities)
        if len(overlap) >= 2 and jac >= 0.30:
            return False, f"history_entity_overlap:{','.join(sorted(overlap)[:4])}"
        if jac >= 0.42:
            return False, f"history_jaccard:{jac:.2f}"

    for past_slug in used_topics[-30:]:
        past_entities = extract_science_entities(str(past_slug).replace("-", " "))
        overlap = cand_entities & past_entities
        jac = _jaccard(cand_entities, past_entities)
        if len(overlap) >= 2 and jac >= 0.35:
            return False, f"used_topic_overlap:{past_slug}"

    return True, "ok"
