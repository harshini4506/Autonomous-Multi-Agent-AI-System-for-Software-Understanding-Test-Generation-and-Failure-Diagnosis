"""Lazy Hugging Face Transformer summarization."""

from functools import lru_cache

DEFAULT_MODEL = "sshleifer/distilbart-cnn-12-6"
MAX_INPUT_WORDS = 850


@lru_cache(maxsize=2)
def load_summarizer(model_name: str = DEFAULT_MODEL):
    """Load and cache a summarization pipeline on demand."""
    if not model_name.strip():
        raise ValueError("A summarization model name is required.")
    try:
        from transformers import pipeline
    except ImportError as error:
        raise RuntimeError(
            "transformers is not installed. Install the dependencies from requirements.txt."
        ) from error

    try:
        return pipeline("summarization", model=model_name)
    except Exception as error:
        raise RuntimeError(
            f"Summarization model '{model_name}' could not be loaded. "
            "Check the model name, internet connection, and available memory."
        ) from error


def _chunks(text: str, words_per_chunk: int = MAX_INPUT_WORDS) -> list[str]:
    words = text.split()
    return [
        " ".join(words[start : start + words_per_chunk])
        for start in range(0, len(words), words_per_chunk)
    ]


def summarize_text(text: str, model_name: str = DEFAULT_MODEL) -> str:
    """Summarize text in chunks and combine the resulting summaries."""
    if not isinstance(text, str):
        raise TypeError("Text must be a string.")
    if not text.strip():
        raise ValueError("Cannot summarize empty text.")

    summarizer = load_summarizer(model_name)
    summaries: list[str] = []
    for chunk in _chunks(text):
        try:
            result = summarizer(
                chunk,
                max_length=130,
                min_length=25 if len(chunk.split()) > 45 else 5,
                do_sample=False,
                truncation=True,
            )
        except Exception as error:
            raise RuntimeError(f"Summary generation failed: {error}") from error
        if not result or not isinstance(result[0], dict):
            raise RuntimeError("The summarization model returned no usable summary.")
        summary = result[0].get("summary_text", "").strip()
        if summary:
            summaries.append(summary)

    if not summaries:
        raise RuntimeError("The summarization model returned an empty summary.")
    return " ".join(summaries)
