"""Streamlit user interface for LectureMind AI."""

from datetime import datetime
from html import escape
import json
from pathlib import Path
import tempfile

import streamlit as st

from modules.keyword_extraction import extract_keywords
from modules.flashcards import Flashcard, flashcards_to_csv, generate_flashcards
from modules.summarization import DEFAULT_MODEL, summarize_text
from modules.text_processing import clean_transcript
from modules.transcription import SUPPORTED_AUDIO_TYPES, transcribe_audio


st.set_page_config(page_title="LectureMind AI", page_icon="🎓", layout="wide")

MAX_HISTORY_ITEMS = 10
HISTORY_FILE = Path(__file__).resolve().parent / "outputs" / "history.json"


def _reset_results() -> None:
    for key in (
        "original_transcript",
        "cleaned_transcript",
        "summary",
        "keywords",
        "flashcards",
        "flashcard_index",
        "flashcard_revealed",
    ):
        st.session_state.pop(key, None)


def _save_history_entry(
    file_name: str,
    original: str,
    cleaned: str,
    summary: str,
    keywords: list[str],
    flashcards: list[Flashcard],
) -> None:
    history = st.session_state.setdefault("history", [])
    history.insert(
        0,
        {
            "id": datetime.now().isoformat(timespec="microseconds"),
            "file_name": file_name,
            "created_at": datetime.now().strftime("%b %d, %Y at %I:%M %p"),
            "original_transcript": original,
            "cleaned_transcript": cleaned,
            "summary": summary,
            "keywords": keywords,
            "flashcards": flashcards,
        },
    )
    del history[MAX_HISTORY_ITEMS:]
    _persist_history(history)


def _persist_history(history: list[dict]) -> None:
    """Persist generated notes without storing the uploaded audio file."""
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    serializable_history = []
    for entry in history:
        serializable_entry = dict(entry)
        serializable_entry["flashcards"] = [
            {
                "question": card.question,
                "answer": card.answer,
                "difficulty": card.difficulty,
                "hint": card.hint,
            }
            for card in entry["flashcards"]
        ]
        serializable_history.append(serializable_entry)

    temporary_file = HISTORY_FILE.with_suffix(".tmp")
    try:
        temporary_file.write_text(
            json.dumps(serializable_history, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary_file.replace(HISTORY_FILE)
    except OSError as error:
        raise RuntimeError(f"Could not save lecture history: {error}") from error


def _load_history() -> list[dict]:
    """Load persisted notes and reconstruct flashcards for the current session."""
    if not HISTORY_FILE.exists():
        return []

    try:
        saved_history = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        st.warning(f"Saved lecture history could not be loaded: {error}")
        return []

    if not isinstance(saved_history, list):
        st.warning("Saved lecture history has an invalid format and was ignored.")
        return []

    history: list[dict] = []
    for entry in saved_history[:MAX_HISTORY_ITEMS]:
        if not isinstance(entry, dict):
            continue
        try:
            flashcards = [
                Flashcard(**card)
                for card in entry.get("flashcards", [])
                if isinstance(card, dict)
            ]
            history.append(
                {
                    "id": str(entry["id"]),
                    "file_name": str(entry["file_name"]),
                    "created_at": str(entry["created_at"]),
                    "original_transcript": str(entry["original_transcript"]),
                    "cleaned_transcript": str(entry["cleaned_transcript"]),
                    "summary": str(entry["summary"]),
                    "keywords": [str(keyword) for keyword in entry["keywords"]],
                    "flashcards": flashcards,
                }
            )
        except (KeyError, TypeError):
            st.warning("One saved lecture history entry was invalid and was skipped.")
    return history


if "history" not in st.session_state:
    st.session_state.history = _load_history()


def _restore_history_entry(entry: dict) -> None:
    for key in (
        "original_transcript",
        "cleaned_transcript",
        "summary",
        "keywords",
        "flashcards",
    ):
        st.session_state[key] = entry[key]
    st.session_state.flashcard_index = 0
    st.session_state.flashcard_revealed = False


def _display_results() -> None:
    original = st.session_state.get("original_transcript", "")
    cleaned = st.session_state.get("cleaned_transcript", "")
    summary = st.session_state.get("summary", "")
    keywords = st.session_state.get("keywords", [])
    flashcards: list[Flashcard] = st.session_state.get("flashcards", [])

    if not original:
        return

    st.markdown(
        """
        <style>
        .result-card {
            background: linear-gradient(135deg, #fff8e7 0%, #ffffff 100%);
            border: 2px solid #f0c36d;
            border-radius: 22px;
            box-shadow: 0 12px 30px rgba(58, 42, 24, 0.14);
            margin: 20px auto;
            max-width: 700px;
            padding: 38px 42px;
            text-align: center;
        }
        .result-card .eyebrow {
            color: #b26a00;
            font-size: 0.82rem;
            font-weight: 700;
            letter-spacing: 0.12em;
            text-transform: uppercase;
        }
        .result-card .question {
            color: #252525;
            font-size: 1.65rem;
            font-weight: 700;
            line-height: 1.35;
            margin: 18px 0 12px;
        }
        .result-card .hint {
            color: #6b6257;
            font-size: 1rem;
            margin: 0;
        }
        .result-card.answer {
            background: linear-gradient(135deg, #eaf8ed 0%, #ffffff 100%);
            border-color: #79b987;
        }
        .result-card.answer .eyebrow {
            color: #28743a;
        }
        .result-card.answer .question {
            font-size: 1.25rem;
            font-weight: 500;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    section = st.sidebar.radio(
        "Study materials",
        ["📝 Transcript", "📚 Summary", "🔑 Keywords", "🃏 Flashcards"],
        key="active_section",
        help="Choose one study material. Flashcards open in the center for easier reading.",
    )

    if section == "📝 Transcript":
        st.subheader("Full transcript")
        st.text_area("Transcript", original, height=360, label_visibility="collapsed")
        st.download_button(
            "Download transcript",
            data=original,
            file_name="lecture_transcript.txt",
            mime="text/plain",
        )
        if cleaned != original:
            with st.expander("View cleaned transcript used for NLP"):
                st.write(cleaned)

    elif section == "📚 Summary":
        st.subheader("Generated summary")
        if summary:
            st.write(summary)
            st.download_button(
                "Download summary",
                data=summary,
                file_name="lecture_summary.txt",
                mime="text/plain",
            )
        else:
            st.info("No summary was generated.")

    elif section == "🔑 Keywords":
        st.subheader("Important keywords and phrases")
        if keywords:
            st.markdown("\n".join(f"- {keyword}" for keyword in keywords))
            st.download_button(
                "Download keywords",
                data="\n".join(keywords),
                file_name="lecture_keywords.txt",
                mime="text/plain",
            )
        else:
            st.info("No keywords could be extracted from this transcript.")

    else:
        st.subheader("🃏 Flashcard challenge")
        st.caption(
            "Pick a card, think like a genius, then reveal the answer. "
            "No judgment if your brain needs a snack first."
        )
        if not flashcards:
            st.info("No suitable flashcards could be created from this transcript.")
            return

        index = st.session_state.get("flashcard_index", 0) % len(flashcards)
        card = flashcards[index]
        st.progress((index + 1) / len(flashcards), text=f"Card {index + 1} of {len(flashcards)}")
        if st.session_state.get("flashcard_revealed", False):
            st.markdown(
                f"""
                <div class="result-card answer">
                    <div class="eyebrow">{escape(card.difficulty)} card · answer unlocked</div>
                    <div class="question">{escape(card.answer)}</div>
                    <p class="hint">💡 {escape(card.hint)}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f"""
                <div class="result-card">
                    <div class="eyebrow">{escape(card.difficulty)} card · brain boost</div>
                    <div class="question">{escape(card.question)}</div>
                    <p class="hint">The answer is hiding like a ninja. Take your best guess!</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

        reveal_col, next_col = st.columns(2)
        with reveal_col:
            if st.button(
                "🙈 Hide answer" if st.session_state.get("flashcard_revealed", False)
                else "👀 Reveal answer",
                key="reveal_flashcard",
            ):
                st.session_state.flashcard_revealed = not st.session_state.get(
                    "flashcard_revealed", False
                )
                st.rerun()
        with next_col:
            if st.button("➡️ Next card", key="next_flashcard"):
                st.session_state.flashcard_index = (index + 1) % len(flashcards)
                st.session_state.flashcard_revealed = False
                st.rerun()

        st.download_button(
            "Download flashcards (CSV)",
            data=flashcards_to_csv(flashcards),
            file_name="lecture_flashcards.csv",
            mime="text/csv",
        )


st.title("🎓 LectureMind AI")
st.write(
    "Turn a recorded lecture into readable study notes with pretrained "
    "speech recognition and language models."
)

st.markdown(
    """
    <style>
    [data-testid="stSidebar"] h2,
    [data-testid="stSidebar"] h3 {
        font-size: 1.35rem;
    }
    [data-testid="stSidebar"] .stRadio label p,
    [data-testid="stSidebar"] .stSelectbox label,
    [data-testid="stSidebar"] .stButton button {
        font-size: 1.08rem;
        font-weight: 600;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.header("Lecture history")
    history = st.session_state.get("history", [])
    if history:
        history_options = ["Current notes"] + [
            f"{entry['file_name']} · {entry['created_at']}" for entry in history
        ]
        selected_history = st.selectbox(
            "Recheck an earlier lecture",
            history_options,
            help="Choose a previous lecture to review its transcript, summary, keywords, and flashcards again.",
        )
        if selected_history != "Current notes":
            selected_index = history_options.index(selected_history) - 1
            selected_id = history[selected_index]["id"]
            if st.session_state.get("selected_history_id") != selected_id:
                _restore_history_entry(history[selected_index])
                st.session_state.selected_history_id = selected_id
                st.rerun()
        if st.button("Clear history"):
            st.session_state.history = []
            try:
                _persist_history([])
            except RuntimeError as error:
                st.error(str(error))
            st.session_state.pop("selected_history_id", None)
            _reset_results()
            st.rerun()
    else:
        st.caption("Your generated lectures will appear here for quick review.")

    if st.button("Clear current notes"):
        _reset_results()
        st.session_state.pop("selected_history_id", None)
        st.rerun()

    whisper_model = st.selectbox(
        "Whisper model size",
        options=["small", "base", "tiny"],
        index=0,
        help="Small is more accurate. Base and tiny use less memory but may make more errors.",
    )
    model_descriptions = {
        "small": "Balanced accuracy and speed. Recommended for most lectures.",
        "base": "Uses less memory and runs faster, with slightly more errors.",
        "tiny": "Fastest and lightest option, but may make more mistakes.",
    }
    st.caption(model_descriptions[whisper_model])

    st.divider()

st.header("1. Upload lecture audio")
uploaded_file = st.file_uploader(
    "Choose an MP3, WAV, or M4A file",
    type=list(SUPPORTED_AUDIO_TYPES),
    help="The file is stored temporarily only while it is being processed.",
)

if uploaded_file is not None:
    st.audio(uploaded_file)
    st.caption(f"Selected file: **{uploaded_file.name}**")

    if uploaded_file.size == 0:
        st.error("The uploaded file is empty. Please choose a valid audio file.")
    elif st.button("Generate Lecture Notes", type="primary"):
        suffix = Path(uploaded_file.name).suffix.lower()
        temp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_audio:
                temp_audio.write(uploaded_file.getbuffer())
                temp_path = temp_audio.name

            with st.status("Generating lecture notes...", expanded=True) as status:
                st.write("Transcribing audio with Whisper...")
                transcript = transcribe_audio(
                    temp_path, model_size=whisper_model, language="en"
                )
                if not transcript.strip():
                    raise ValueError(
                        "Whisper returned an empty transcript. Please try a clearer recording."
                    )

                cleaned = clean_transcript(transcript)
                st.write("Extracting keywords...")
                keywords = extract_keywords(cleaned, top_n=10)

                st.write("Generating summary with Transformers...")
                summary = summarize_text(cleaned, model_name=DEFAULT_MODEL)
                st.write("Creating fun study flashcards...")
                flashcards = generate_flashcards(cleaned)

                st.session_state.original_transcript = transcript
                st.session_state.cleaned_transcript = cleaned
                st.session_state.keywords = keywords
                st.session_state.summary = summary
                st.session_state.flashcards = flashcards
                st.session_state.flashcard_index = 0
                st.session_state.flashcard_revealed = False
                st.session_state.active_section = "📝 Transcript"
                st.session_state.pop("selected_history_id", None)
                _save_history_entry(
                    uploaded_file.name,
                    transcript,
                    cleaned,
                    summary,
                    keywords,
                    flashcards,
                )
                status.update(label="Lecture notes generated.", state="complete")
        except (OSError, RuntimeError, ValueError) as error:
            st.error(f"Could not generate lecture notes: {error}")
        finally:
            if temp_path:
                try:
                    Path(temp_path).unlink(missing_ok=True)
                except OSError:
                    st.warning("The temporary audio file could not be removed automatically.")

_display_results()
