"""Generate lightweight, study-friendly flashcards from a transcript."""

from dataclasses import asdict, dataclass
import csv
import io
import re

from modules.keyword_extraction import extract_keywords


@dataclass(frozen=True)
class Flashcard:
    """A question, answer, difficulty label, and encouraging study hint."""

    question: str
    answer: str
    difficulty: str
    hint: str


_DIFFICULTIES = ("Easy", "Medium", "Hard")
_QUESTION_TEMPLATES = (
    "Quick brain warm-up: what does this lecture teach about “{keyword}”?",
    "The knowledge gremlin asks: why is “{keyword}” important here?",
    "Boss-level challenge: explain “{keyword}” using this lecture's idea.",
)


def _sentences(text: str) -> list[str]:
    return [
        sentence.strip(" -")
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", text)
        if sentence.strip()
    ]


def generate_flashcards(text: str, top_n: int = 8) -> list[Flashcard]:
    """Create cards from the most informative transcript sentences.

    Answers remain grounded in the transcript: each answer is the complete
    source sentence containing the selected keyword.
    """
    if not isinstance(text, str):
        raise TypeError("Text must be a string.")
    if top_n <= 0 or not text.strip():
        return []

    sentences = _sentences(text)
    keywords = extract_keywords(text, top_n=max(top_n * 2, 10))
    cards: list[Flashcard] = []
    used_sentences: set[str] = set()

    for keyword in keywords:
        source = next(
            (
                sentence
                for sentence in sentences
                if keyword.lower() in sentence.lower()
                and sentence not in used_sentences
                and len(sentence.split()) >= 5
            ),
            None,
        )
        if source is None:
            continue

        word_count = len(source.split())
        difficulty = (
            "Easy" if word_count <= 14 else "Medium" if word_count <= 25 else "Hard"
        )
        index = _DIFFICULTIES.index(difficulty)
        cards.append(
            Flashcard(
                question=_QUESTION_TEMPLATES[index].format(keyword=keyword),
                answer=source,
                difficulty=difficulty,
                hint=(
                    "You’ve got this—spot the key idea!"
                    if difficulty == "Easy"
                    else "Take a breath and connect the concepts."
                    if difficulty == "Medium"
                    else "Final boss mode: break it into smaller ideas."
                ),
            )
        )
        used_sentences.add(source)
        if len(cards) >= top_n:
            break

    return cards


def flashcards_to_csv(cards: list[Flashcard]) -> str:
    """Serialize flashcards for spreadsheet or flashcard-app import."""
    output = io.StringIO()
    writer = csv.DictWriter(
        output, fieldnames=["question", "answer", "difficulty", "hint"]
    )
    writer.writeheader()
    writer.writerows(asdict(card) for card in cards)
    return output.getvalue()
