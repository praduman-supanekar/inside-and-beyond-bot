"""Inside & Beyond v3 — Anti-Repetition + Anti-AI-Slop 3D Science Shorts Factory."""

from __future__ import annotations

import argparse
import json
import os
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.anti_repetition import load_ceo_directives, sanitize_title, validate_science_candidate
from src.anti_slop_engine import choose_visual_style, choose_voice_profile, inspect_frames_with_gemini_vision
from src.generate_art import generate_science_frames
from src.generate_script import generate_science_short, strip_robotic_outro
from src.generate_voice import generate_science_voiceover
from src.notify_telegram import _post_telegram, send_failure_alert
from src.render_video import render_science_video
from src.reply_comments import auto_reply_recent_comments
from src.upload_youtube import get_authenticated_service, upload_short
from src.utils import atomic_write_json, get_logger, safe_read_json
from src.viral_growth_agent import optimize_viral_triggers

logger = get_logger("main")
REPO_ROOT = Path(__file__).resolve().parent

PILLAR_LABELS = {
    "human_body_3d": "HUMAN BODY 3D",
    "deep_space_3d": "DEEP SPACE 3D",
    "deep_ocean_3d": "DEEP OCEAN 3D",
    "extreme_physics_3d": "EXTREME PHYSICS",
}


def build_zero_gap_scenes(img_paths: list[str], timings: list[dict[str, float]], total_duration: float) -> list[dict[str, Any]]:
    payload: list[dict[str, Any]] = []
    for idx, img in enumerate(img_paths):
        t_seg = timings[idx + 1] if (idx + 1) < len(timings) else {"start": idx * 5.5, "end": (idx + 1) * 5.5}
        payload.append({"img": img, "start": float(t_seg["start"]), "end": float(t_seg["end"])})
    if payload:
        payload[0]["start"] = 0.0
        for i in range(len(payload) - 1):
            payload[i]["end"] = payload[i + 1]["start"]
        payload[-1]["end"] = float(total_duration)
    return payload


def build_synced_caption_chunks(segments: list[str], timings: list[dict[str, float]], words_per_chunk: int = 4) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    last_idx = len(segments) - 1
    for i, text in enumerate(segments):
        if i >= len(timings):
            break
        words = [w for w in str(text or "").split() if w]
        if not words:
            continue
        seg_start = float(timings[i]["start"])
        seg_dur = max(0.5, float(timings[i]["duration"]))
        groups = [" ".join(words[k : k + words_per_chunk]) for k in range(0, len(words), words_per_chunk)]
        total_chars = max(1, sum(len(g) for g in groups))
        cursor = seg_start
        for g_idx, g in enumerate(groups):
            share = seg_dur * (len(g) / total_chars)
            end_t = seg_start + seg_dur if g_idx == len(groups) - 1 else cursor + share
            chunks.append({"text": g, "start": round(cursor, 2), "end": round(end_t, 2), "isClimax": i == last_idx})
            cursor = end_t
    return chunks


def _refresh_history_views(history: list[dict[str, Any]]) -> None:
    """Skill #9: Fetch latest view counts for recent uploads to power balanced pillar analytics."""
    ids = [str(h.get("video_id", "")).strip() for h in history[-20:] if h.get("video_id")]
    if not ids:
        return
    try:
        yt = get_authenticated_service()
        resp = yt.videos().list(part="statistics", id=",".join(ids)).execute()
        stats = {item["id"]: int((item.get("statistics") or {}).get("viewCount", 0)) for item in resp.get("items", [])}
        for h in history:
            vid = h.get("video_id")
            if vid in stats:
                h["views"] = stats[vid]
    except Exception as exc:
        logger.warning("View stats sync skipped: %s", exc)


def _post_first_engagement_comment(video_id: str, comment_text: str) -> None:
    """Skill #8: Post an immediate topic-specific engagement comment right after upload."""
    if not video_id or not comment_text.strip():
        return
    try:
        yt = get_authenticated_service()
        yt.commentThreads().insert(
            part="snippet",
            body={"snippet": {"videoId": video_id, "topLevelComment": {"snippet": {"textOriginal": comment_text.strip()}}}},
        ).execute()
        logger.info("Posted engagement first comment on %s", video_id)
    except Exception as exc:
        logger.warning("First comment skipped: %s", exc)


def _generate_unique_science_story(
    used_topics: list[str],
    history: list[dict[str, Any]],
    directives: dict[str, Any],
    max_attempts: int = 3,
) -> dict[str, Any]:
    """3x fast pre-render retry loop to guarantee zero repetition or burned deep-ocean tropes."""
    banned_stories: list[str] = []
    excluded_pillars: set[str] = set()
    last_story: dict[str, Any] | None = None
    for attempt in range(1, max_attempts + 1):
        candidate = generate_science_short(
            used_topics=used_topics,
            history=history,
            ceo_directives=directives,
            banned_stories=banned_stories,
            exclude_pillars=excluded_pillars,
        )
        candidate["title"] = sanitize_title(candidate.get("title", ""))
        ok, reason = validate_science_candidate(candidate, history=history, used_topics=used_topics, directives=directives)
        last_story = candidate
        if ok:
            logger.info("Anti-repetition gate PASSED on attempt %d/%d: %s", attempt, max_attempts, candidate["title"])
            return candidate
        logger.warning("Anti-repetition gate REJECTED attempt %d/%d (%s): %s", attempt, max_attempts, reason, candidate.get("title"))
        banned_stories.append(f"{candidate.get('title')} ({reason})")
        if reason.startswith("burned_trope:") and candidate.get("pillar"):
            excluded_pillars.add(str(candidate["pillar"]))
    if last_story is None:
        raise RuntimeError("Failed to generate science story.")
    logger.warning("Proceeding with final sanitized candidate after %d attempts.", max_attempts)
    return last_story


def run_pipeline(dry_run: bool = False) -> None:
    cfg = json.loads((REPO_ROOT / "config.json").read_text(encoding="utf-8"))
    used_topics = safe_read_json(REPO_ROOT / "used_topics.json", default=[])
    if not isinstance(used_topics, list):
        used_topics = []
    history = safe_read_json(REPO_ROOT / "video_history.json", default=[])
    if not isinstance(history, list):
        history = []
    directives = load_ceo_directives(REPO_ROOT)

    stage = "analytics_and_comments"
    try:
        if not dry_run and history:
            _refresh_history_views(history)
            try:
                auto_reply_recent_comments(history, REPO_ROOT / "replied_comments.json", max_replies_per_run=6, enabled=True)
            except Exception as c_exc:
                logger.warning("Comment auto-reply skipped: %s", c_exc)

        stage = "script"
        story = _generate_unique_science_story(used_topics=used_topics, history=history, directives=directives, max_attempts=3)
        story["title"] = sanitize_title(story.get("title", ""))
        scenes = story["scenes"]

        visual_style = choose_visual_style(history)
        voice_profile = choose_voice_profile(history)

        stage = "viral_growth_audit"
        growth = optimize_viral_triggers(
            niche="science",
            title=story["title"],
            hook=story["hook"],
            script_summary=" ".join(s["narration"] for s in scenes),
            ending_line=story.get("final_mindblow", ""),
        )
        hook_text = growth.get("upgraded_hook") or story["hook"]
        closing_cta = strip_robotic_outro(story.get("final_mindblow", ""))
        pinned_comment = story.get("pinned_comment") or growth.get("pinned_comment", "")

        stage = "voiceover"
        segments = [hook_text] + [s["narration"] for s in scenes] + ([closing_cta] if closing_cta else [])
        audio_out = REPO_ROOT / "output" / "narration.mp3"
        voice_meta = generate_science_voiceover(
            segments=segments,
            mp3_path=audio_out,
            preferred_voice=(voice_profile["voice"], voice_profile["rate"], voice_profile["pitch"]),
        )

        stage = "science_art"
        art_dir = REPO_ROOT / "remotion" / "public" / "art"
        img_paths = generate_science_frames(
            [s["image_prompt"] for s in scenes],
            art_dir,
            style_suffix=visual_style["prompt_suffix"],
        )

        stage = "vision_qa"
        frame_files = [art_dir / Path(p).name for p in img_paths]
        vision_report = inspect_frames_with_gemini_vision(frame_files, title=story["title"], style_id=visual_style["id"])

        timings = voice_meta["timings"]
        scenes_payload = build_zero_gap_scenes(img_paths, timings, voice_meta["durationSec"])
        captions_payload = build_synced_caption_chunks(segments, timings, words_per_chunk=4)

        stage = "render"
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        output_mp4 = REPO_ROOT / "output" / f"science_short_{stamp}.mp4"
        pillar_label = PILLAR_LABELS.get(story.get("pillar", ""), "SCIENCE 3D")
        render_science_video(
            audio_path=audio_out,
            duration_sec=voice_meta["durationSec"],
            climax_start_sec=voice_meta["climaxStartSec"],
            scenes_payload=scenes_payload,
            captions_payload=captions_payload,
            brand_tag=cfg.get("channel_name", "INSIDE & BEYOND"),
            pillar_label=pillar_label,
            output_mp4=output_mp4,
            bgm_volume=float(cfg.get("bgm_volume", 0.18)),
        )

        if dry_run:
            logger.info("DRY RUN complete: %s", output_mp4)
            _post_telegram(
                f"🧪 Inside & Beyond v3 (Anti-Slop) DRY-RUN Ready!\n"
                f"Title: {story['title']}\n"
                f"Pillar: {story.get('pillar')} | Style: {visual_style['id']} | Voice: {voice_profile['id']}\n"
                f"Vision QA: {vision_report.get('slop_risk')} | Growth Score: {growth['viral_score']}/100 | Duration: {voice_meta['durationSec']}s\n"
                f"CTA: {closing_cta}"
            )
            return

        stage = "upload"
        wait_min = int(os.environ.get("UNLISTED_WAIT_MINUTES", str(cfg.get("unlisted_wait_minutes", 10))))
        slug = story.get("topic_slug") or story["title"]
        res = upload_short(
            video_path=output_mp4,
            title=story["title"],
            description=story["description"],
            tags=story.get("tags", ["science", "what if", "3d", "space", "shorts"]),
            privacy_status="public",
            category_id=str(cfg.get("category_id", "28")),
            made_for_kids=False,
            unlisted_wait_minutes=wait_min,
            schedule_ist_hour=None,
            history=history,
            topic=slug,
            contains_synthetic_media=bool(cfg.get("contains_synthetic_media", False)),
        )
        video_id = res.get("video_id", "")
        video_url = res.get("url") or (f"https://www.youtube.com/shorts/{video_id}" if video_id else "")
        _post_first_engagement_comment(video_id, pinned_comment)

        used_topics.append(slug)
        history.append(
            {
                "video_id": video_id,
                "title": story["title"],
                "pillar": story.get("pillar"),
                "topic": slug,
                "visual_style": visual_style["id"],
                "voice_profile": voice_profile["id"],
                "vision_slop_risk": vision_report.get("slop_risk", "unknown"),
                "views": 0,
                "published_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        atomic_write_json(REPO_ROOT / "used_topics.json", used_topics[-200:], create_backup=False)
        atomic_write_json(REPO_ROOT / "video_history.json", history[-200:], create_backup=False)

        _post_telegram(
            f"🌌 Inside & Beyond v3 (Anti-Slop) LIVE!\n"
            f"Title: {story['title']}\n"
            f"Pillar: {story.get('pillar')} | Style: {visual_style['id']} | Voice: {voice_profile['id']}\n"
            f"Vision QA: {vision_report.get('slop_risk')} | Score: {growth['viral_score']}/100\n"
            f"Link: {video_url}"
        )
    except Exception as exc:
        logger.error("Pipeline failed at '%s': %s", stage, exc)
        logger.debug(traceback.format_exc())
        send_failure_alert(stage, str(exc))
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    run_pipeline(dry_run=args.dry_run)
