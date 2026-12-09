"""Generate 6 Science Frames via Cloudflare FLUX.1-schnell with rotating anti-slop styles & 3-account failover."""

from __future__ import annotations

import base64
import json
import os
import random
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from src.utils import get_logger

logger = get_logger("science_art")

SCIENCE_3D_STYLE = (
    "ultra-detailed 3D stylized scientific visualization, glowing translucent cyan and amber volumetric lighting, "
    "clean dark cosmic navy studio background, high-end Pixar meets documentary 3D CGI render, "
    "vertical 9:16 composition, strictly no text, no labels, no letters, no watermark"
)

SAFE_SCIENCE_FALLBACKS = [
    "photorealistic macro cross-section of a glowing human neural synapse network in dark optical lab lighting",
    "cinematic IMAX view of Jupiter swirling storm bands illuminated by distant sunlight against deep starry space",
    "museum-grade glass cutaway of planet Earth revealing molten golden core and swirling blue atmosphere",
    "macro scientific studio shot of translucent crystalline ice lattices refracting crisp cobalt laser light",
    "high-speed optical photograph of a lightning bolt striking desert sand creating glowing molten glass veins",
    "vast luminous spiral galaxy nebula with silver and indigo cosmic dust clouds in vertical composition",
]


def _get_cf_accounts() -> list[tuple[str, str, str]]:
    accs: list[tuple[str, str, str]] = []
    if os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip() and os.environ.get("CLOUDFLARE_API_TOKEN", "").strip():
        accs.append(("CF#1", os.environ["CLOUDFLARE_ACCOUNT_ID"].strip(), os.environ["CLOUDFLARE_API_TOKEN"].strip()))
    if os.environ.get("CLOUDFLARE_ACCOUNT_ID_2", "").strip() and os.environ.get("CLOUDFLARE_API_TOKEN_2", "").strip():
        accs.append(("CF#2", os.environ["CLOUDFLARE_ACCOUNT_ID_2"].strip(), os.environ["CLOUDFLARE_API_TOKEN_2"].strip()))
    if os.environ.get("CLOUDFLARE_ACCOUNT_ID_3", "").strip() and os.environ.get("CLOUDFLARE_API_TOKEN_3", "").strip():
        accs.append(("CF#3", os.environ["CLOUDFLARE_ACCOUNT_ID_3"].strip(), os.environ["CLOUDFLARE_API_TOKEN_3"].strip()))
    return accs


def _clean_prompt(raw: str) -> str:
    txt = re.sub(r"[\r\n\t\"`]+", " ", str(raw or "")).strip()
    txt = re.sub(r"\s{2,}", " ", txt)
    return txt[:750] if len(txt) >= 12 else random.choice(SAFE_SCIENCE_FALLBACKS)


def _call_flux(acc_id: str, tok: str, prompt: str, steps: int = 5) -> bytes:
    url = f"https://api.cloudflare.com/client/v4/accounts/{acc_id}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    req = urllib.request.Request(
        url,
        data=json.dumps({"prompt": prompt[:1200], "steps": steps}).encode("utf-8"),
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json", "User-Agent": "inside-beyond-bot/3.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        if "image/" in resp.headers.get("Content-Type", ""):
            return raw
        b64 = (json.loads(raw.decode("utf-8")).get("result") or {}).get("image")
        if not b64:
            raise RuntimeError("No image returned")
        return base64.b64decode(b64)


def generate_science_frames(
    prompts: list[str],
    art_dir: Path,
    style_suffix: str | None = None,
) -> list[str]:
    art_dir.mkdir(parents=True, exist_ok=True)
    accounts = _get_cf_accounts()
    if not accounts:
        raise RuntimeError("CLOUDFLARE_ACCOUNT_ID / CLOUDFLARE_API_TOKEN missing.")

    active_style = (style_suffix or "").strip() or SCIENCE_3D_STYLE
    paths: list[str] = []
    active = 0
    for idx, p in enumerate(prompts, start=1):
        full_p = f"{_clean_prompt(p)}, {active_style}"
        fname = f"scene_{idx}.jpg"
        dest = art_dir / fname
        img_bytes: bytes | None = None
        retried_429_current = False

        while active < len(accounts) and img_bytes is None:
            label, aid, tok = accounts[active]
            if idx > 1:
                time.sleep(1.5)
            try:
                img_bytes = _call_flux(aid, tok, full_p, steps=5)
                logger.info("Science Frame %d/%d ready via %s (%.1f KB)", idx, len(prompts), label, len(img_bytes) / 1024.0)
            except urllib.error.HTTPError as err:
                if err.code == 429:
                    if not retried_429_current:
                        retried_429_current = True
                        logger.warning("[%s] Transient 429 on frame %d — waiting 3s before retry...", label, idx)
                        time.sleep(3.0)
                        continue
                    logger.warning("[%s] 429 persisted on frame %d — switching backup account...", label, idx)
                    active += 1
                    retried_429_current = False
                elif err.code in (400, 422):
                    safe_p = f"{SAFE_SCIENCE_FALLBACKS[(idx - 1) % len(SAFE_SCIENCE_FALLBACKS)]}, {active_style}"
                    logger.warning("[%s] HTTP %d on frame %d — retrying safe science fallback...", label, err.code, idx)
                    time.sleep(1.5)
                    img_bytes = _call_flux(aid, tok, safe_p, steps=5)
                    logger.info("Science Frame %d/%d ready via %s safe-retry (%.1f KB)", idx, len(prompts), label, len(img_bytes) / 1024.0)
                else:
                    raise
        if not img_bytes:
            raise RuntimeError(f"Failed to generate science frame {idx} across all {len(accounts)} Cloudflare accounts.")
        dest.write_bytes(img_bytes)
        paths.append(f"art/{fname}")
    return paths
