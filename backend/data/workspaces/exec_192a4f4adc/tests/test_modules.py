import unittest

from modules.keyword_extraction import extract_keywords
from modules.flashcards import flashcards_to_csv, generate_flashcards
from modules.summarization import summarize_text
from modules.text_processing import clean_transcript


class LectureMindModuleTests(unittest.TestCase):
    def test_clean_transcript_normalizes_whitespace(self):
        self.assertEqual(clean_transcript("  Hello \n world!\t"), "Hello world!")

    def test_clean_transcript_rejects_non_string(self):
        with self.assertRaises(TypeError):
            clean_transcript(None)

    def test_keyword_extraction_returns_terms(self):
        keywords = extract_keywords(
            "neural networks learn patterns. Neural networks support speech recognition."
        )
        self.assertIn("neural networks", keywords)
        self.assertLessEqual(len(keywords), 10)

    def test_keyword_extraction_handles_empty_input(self):
        self.assertEqual(extract_keywords(""), [])

    def test_summary_validates_empty_input_before_loading_model(self):
        with self.assertRaises(ValueError):
            summarize_text("")

    def test_flashcards_are_grounded_and_have_difficulty(self):
        cards = generate_flashcards(
            "Photosynthesis converts light energy into chemical energy. "
            "Chlorophyll absorbs sunlight in plant cells. "
            "The process supports food production for many ecosystems.",
            top_n=3,
        )
        self.assertTrue(cards)
        self.assertTrue(all(card.answer.endswith(".") for card in cards))
        self.assertTrue(all(card.difficulty in {"Easy", "Medium", "Hard"} for card in cards))

    def test_flashcards_export_to_csv(self):
        cards = generate_flashcards("Neural networks learn patterns from data.", top_n=1)
        exported = flashcards_to_csv(cards)
        self.assertIn("question,answer,difficulty,hint", exported)


if __name__ == "__main__":
    unittest.main()
