"""TF-IDF keyword and phrase extraction."""

from sklearn.feature_extraction.text import TfidfVectorizer


def extract_keywords(text: str, top_n: int = 10) -> list[str]:
    """Return up to top_n highest-scoring terms or phrases from text."""
    if not isinstance(text, str):
        raise TypeError("Text must be a string.")
    if not text.strip() or top_n <= 0:
        return []

    vectorizer = TfidfVectorizer(
        stop_words="english",
        ngram_range=(1, 2),
        max_features=5000,
    )
    try:
        matrix = vectorizer.fit_transform([text])
    except ValueError:
        return []

    terms = vectorizer.get_feature_names_out()
    scores = matrix.toarray()[0]
    ranked_indices = scores.argsort()[::-1]
    return [terms[index] for index in ranked_indices[:top_n] if scores[index] > 0]
