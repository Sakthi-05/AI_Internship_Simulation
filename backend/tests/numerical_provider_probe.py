"""One explicitly requested native Gemini generation probe; no retries or secret output."""
import argparse
import re

import httpx

from app.core.config import settings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--confirm-single-request", action="store_true")
    args = parser.parse_args()
    if not args.confirm_single_request:
        raise SystemExit("No request sent. Confirm quota availability first, then use --confirm-single-request.")
    if not settings.GEMINI_API_KEY or not re.fullmatch(r"[A-Za-z0-9._-]+", settings.GEMINI_MODEL):
        raise SystemExit("No request sent. Gemini credentials or model configuration are missing or invalid.")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent"
    try:
        response = httpx.post(url, headers={"x-goog-api-key": settings.GEMINI_API_KEY},
                              json={"contents": [{"parts": [{"text": "Reply OK."}]}],
                                    "generationConfig": {"maxOutputTokens": 16}}, timeout=45)
    except httpx.RequestError:
        raise SystemExit("Request failed before an HTTP response. Check connectivity; no retry was made.") from None
    reason = "unknown"
    try:
        error = response.json().get("error") or {}
        reason = error.get("status", "unknown") if not response.is_success else "OK"
    except (ValueError, AttributeError):
        pass
    if not isinstance(reason, str) or not re.fullmatch(r"[A-Z_]{1,60}", reason):
        reason = "unknown"
    retry = response.headers.get("Retry-After")
    print(f"HTTP {response.status_code}; status {reason}; Retry-After: {retry if retry and len(retry) < 60 else 'not provided'}")
    if response.status_code == 429:
        raise SystemExit("Quota/rate limit remains exhausted. Stop and check Google AI Studio before retrying.")
    if not response.is_success:
        raise SystemExit("Probe failed. No retry was made.")


if __name__ == "__main__":
    main()
