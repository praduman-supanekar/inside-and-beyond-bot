"""Unit tests for Inside & Beyond v3 Anti-Repetition & Anti-AI-Slop Science Shorts Factory."""

import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from main import build_synced_caption_chunks, build_zero_gap_scenes
from src.anti_repetition import sanitize_title, validate_science_candidate
from src.anti_slop_engine import (
    SCIENCE_VISUAL_STYLES,
    SCIENCE_VOICE_PROFILES,
    choose_visual_style,
    choose_voice_profile,
    inspect_frames_with_gemini_vision,
)
from src.generate_art import _clean_prompt, _get_cf_accounts
from src.generate_script import SCIENCE_PILLARS, choose_pillar_rotated
from src.generate_voice import _clean_tts_text, _ordered_voices
from src.render_video import build_scifi_ambient_pad, pick_bgm_track


class TestScienceFactory(unittest.TestCase):
    def test_four_science_pillars(self) -> None:
        self.assertEqual(len(SCIENCE_PILLARS), 4)

    def test_zero_gap_scenes(self) -> None:
        imgs = [f"art/scene_{i+1}.jpg" for i in range(6)]
        timings = [{"start": i * 5.0, "end": i * 5.0 + 4.8, "duration": 4.8} for i in range(8)]
        payload = build_zero_gap_scenes(imgs, timings, 40.0)
        self.assertEqual(payload[0]["start"], 0.0)
        self.assertEqual(payload[-1]["end"], 40.0)
        for i in range(len(payload) - 1):
            self.assertEqual(payload[i]["end"], payload[i + 1]["start"])

    def test_live_caption_chunker(self) -> None:
        segs = ["What happens inside Saturn's rings?", "Ice rocks moving faster than bullets."]
        timings = [{"start": 0.0, "end": 2.5, "duration": 2.5}, {"start": 2.8, "end": 6.0, "duration": 3.2}]
        chunks = build_synced_caption_chunks(segs, timings, words_per_chunk=4)
        self.assertTrue(chunks[-1]["isClimax"])
        self.assertFalse(chunks[0]["isClimax"])

    def test_bgm_and_scifi_pad(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bgm = Path(td) / "bgm"
            bgm.mkdir()
            self.assertIsNone(pick_bgm_track(bgm))
            wav_out = Path(td) / "pad.wav"
            build_scifi_ambient_pad(10.0, wav_out)
            self.assertGreater(wav_out.stat().st_size, 50_000)

    def test_sanitizers(self) -> None:
        self.assertGreater(len(_clean_prompt("")), 20)
        self.assertEqual(_clean_tts_text("11,000 meters\u2014crushing!"), "11,000 meters, crushing!")

    def test_burned_deep_ocean_tropes_blocked(self) -> None:
        bad_candidates = [
            {"title": "How 11,000 m Pressure Turns Water Into Glass #Shorts", "hook": "At 11,000 meters...", "topic_slug": "water-glass", "scenes": []},
            {"title": "Volcanic Vents: Ocean's Hidden Power Plants #Shorts", "hook": "Superheated vents...", "topic_slug": "ocean-vents", "scenes": []},
            {"title": "Impossible Deep-Sea Wave Explained #Shorts", "hook": "An invisible wave...", "topic_slug": "deep-wave", "scenes": []},
            {"title": "Can a Giant Squid See in Total Darkness? #Shorts", "hook": "A giant squid eye...", "topic_slug": "squid-eye", "scenes": []},
        ]
        for cand in bad_candidates:
            ok, reason = validate_science_candidate(cand, history=[], used_topics=[])
            self.assertFalse(ok, f"Expected rejection for {cand['title']}")
            self.assertTrue(reason.startswith("burned_trope:"), reason)

    def test_history_overlap_and_ceo_ban(self) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        history = [{"title": "What Happens If Earth Stops Spinning For 1 Second #Shorts", "topic": "earth-stops-spinning", "published_at": now_iso}]
        dup = {
            "title": "If Earth Stops Spinning For One Second #Shorts",
            "hook": "Imagine Earth stops spinning right now.",
            "topic_slug": "earth-stops-spinning-fast",
            "scenes": [{"narration": "Everything flies east at 1,000 mph."}],
        }
        ok, reason = validate_science_candidate(dup, history=history, used_topics=[])
        self.assertFalse(ok)
        self.assertIn("history_", reason)

        fresh = {
            "title": "Why Glass Rain Falls Sideways on HD 189733b #Shorts",
            "hook": "On this blue exoplanet, rain slices through steel at 5,400 mph.",
            "topic_slug": "glass-rain-exoplanet",
            "scenes": [{"narration": "Silicate clouds condense at 1,800 degrees Fahrenheit."}],
        }
        ok_fresh, _ = validate_science_candidate(fresh, history=history, used_topics=[])
        self.assertTrue(ok_fresh)

        ok_ceo, ceo_reason = validate_science_candidate(fresh, history=[], used_topics=[], directives={"banned_topics": ["glass rain"]})
        self.assertFalse(ok_ceo)
        self.assertTrue(ceo_reason.startswith("ceo_banned:"))

    def test_title_sanitizer_strips_snake_case(self) -> None:
        cleaned = sanitize_title("STOP Missing This deep_ocean_3d Secret")
        self.assertNotIn("deep_ocean_3d", cleaned)
        self.assertIn("#Shorts", cleaned)

    def test_pillar_rotation_never_repeats_consecutive(self) -> None:
        history = [
            {"pillar": "deep_ocean_3d", "views": 5000},
            {"pillar": "deep_ocean_3d", "views": 9000},
        ]
        for _ in range(25):
            p = choose_pillar_rotated(history=history)
            self.assertNotEqual(p, "deep_ocean_3d")

    def test_visual_style_and_voice_rotation(self) -> None:
        self.assertEqual(len(SCIENCE_VISUAL_STYLES), 4)
        self.assertEqual(len(SCIENCE_VOICE_PROFILES), 3)
        hist = [
            {"visual_style": "macro_electron_microscope", "voice_profile": "eric_crisp"},
            {"visual_style": "nasa_space_cinematic", "voice_profile": "guy_documentary"},
        ]
        for _ in range(15):
            st = choose_visual_style(hist)
            self.assertNotIn(st["id"], {"macro_electron_microscope", "nasa_space_cinematic"})
            vp = choose_voice_profile(hist)
            self.assertNotEqual(vp["id"], "guy_documentary")
        ordered = _ordered_voices(("en-US-SteffanNeural", "+1%", "+1Hz"))
        self.assertEqual(ordered[0][0], "en-US-SteffanNeural")
        self.assertEqual(len(ordered), 3)

    def test_three_cloudflare_accounts_failover(self) -> None:
        env = {
            "CLOUDFLARE_ACCOUNT_ID": "a1", "CLOUDFLARE_API_TOKEN": "t1",
            "CLOUDFLARE_ACCOUNT_ID_2": "a2", "CLOUDFLARE_API_TOKEN_2": "t2",
            "CLOUDFLARE_ACCOUNT_ID_3": "a3", "CLOUDFLARE_API_TOKEN_3": "t3",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            accs = _get_cf_accounts()
            self.assertEqual([a[0] for a in accs], ["CF#1", "CF#2", "CF#3"])

    def test_vision_inspector_skips_without_key(self) -> None:
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False):
            res = inspect_frames_with_gemini_vision([], title="Test", style_id="nasa_space_cinematic")
            self.assertEqual(res["status"], "skipped")


    def test_v31_seamless_loop_strips_yes_or_no_subscribe_outro(self):
        from src.generate_script import strip_robotic_outro
        dirty = "And that invisible pressure wave is why the ocean never truly sleeps. Would you try this for $10 million? Comment YES or NO! Subscribe for tomorrow's 3D science breakdown."
        cleaned = strip_robotic_outro(dirty)
        self.assertIn("ocean never truly sleeps", cleaned)
        self.assertNotIn("subscribe", cleaned.lower())
        self.assertNotIn("yes or no", cleaned.lower())

        main_src = Path("main.py").read_text(encoding="utf-8")
        self.assertNotIn('growth.get("combined_outro")', main_src)


if __name__ == "__main__":
    unittest.main()
