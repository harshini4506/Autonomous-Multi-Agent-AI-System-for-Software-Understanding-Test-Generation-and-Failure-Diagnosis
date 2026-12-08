"""Small, conservative transcript-cleaning helpers."""

import re


def clean_transcript(text: str) -> str:
    """Normalize whitespace while preserving the transcript's words and punctuation."""
    if not isinstance(text, str):
        raise TypeError("Transcript must be a string.")
    return re.sub(r"\s+", " ", text).strip()
