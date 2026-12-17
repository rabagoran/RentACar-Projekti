"""
Verifikimi opsional me AI (Claude vision) i zonave që i gjeti OpenCV.

OpenCV tregon KU ka ndryshim; modeli AI shikon prerjen para/pas dhe thotë ÇFARË është:
dëm i vërtetë (gërvishtje, gropë ...) apo diçka e padëmshme (reflektim, pluhur, hije).
Aktivizohet me AI_VERIFICATION=on në .env. Nëse API nuk është e qasshme, sistemi vazhdon
vetëm me rezultatin e OpenCV.
"""
import base64
import json
import logging

import anthropic

from .. import config

log = logging.getLogger(__name__)

VERDICT_SCHEMA = {
    "type": "object",
    "properties": {
        "is_new_damage": {"type": "boolean"},
        "damage_type": {
            "type": "string",
            "enum": ["scratch", "dent", "paint_damage", "crack", "broken_part", "dirt_or_reflection", "none"],
        },
        "severity": {"type": "string", "enum": ["MINOR", "MODERATE", "SEVERE"]},
        "explanation": {"type": "string"},
    },
    "required": ["is_new_damage", "damage_type", "severity", "explanation"],
    "additionalProperties": False,
}

PROMPT = (
    "You inspect rental cars. Image 1 is a region of the car photographed at pick-up; image 2 is the "
    "same region at return (already aligned). Decide whether image 2 shows NEW physical damage that is "
    "not in image 1 (scratch, dent, paint damage, crack, broken part). Differences caused only by "
    "lighting, reflections, dirt, water or shadows are not damage. Explain your decision in one short "
    "sentence."
)

_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


def _image_block(data: bytes) -> dict:
    return {
        "type": "image",
        "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.standard_b64encode(data).decode()},
    }


def verify(before_crop: bytes, after_crop: bytes) -> dict | None:
    """Kthen vendimin e modelit si dict, ose None nëse AI është e çaktivizuar / nuk u përgjigj."""
    if not config.AI_VERIFICATION:
        return None
    try:
        response = _get_client().beta.messages.create(
            model=config.AI_MODEL,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": VERDICT_SCHEMA}},
            messages=[{
                "role": "user",
                "content": [_image_block(before_crop), _image_block(after_crop), {"type": "text", "text": PROMPT}],
            }],
        )
    except anthropic.AuthenticationError:
        log.warning("AI verification: invalid or missing API key")
        return None
    except anthropic.RateLimitError:
        log.warning("AI verification: rate limited, skipping")
        return None
    except anthropic.APIStatusError as e:
        log.warning("AI verification failed (%s): %s", e.status_code, e.message)
        return None
    except anthropic.APIConnectionError:
        log.warning("AI verification: no connection to the API")
        return None

    if response.stop_reason != "end_turn":
        log.warning("AI verification stopped with %s", response.stop_reason)
        return None
    text = next((b.text for b in response.content if b.type == "text"), None)
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        log.warning("AI verification returned invalid JSON")
        return None
