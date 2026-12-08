# LectureMind AI

LectureMind AI is a simple Streamlit application for students. It accepts a
recorded lecture, transcribes it with pretrained OpenAI Whisper, creates a
concise summary with a Hugging Face Transformer, and extracts important
keywords with TF-IDF.

## Problem statement

Long lecture recordings are difficult to review efficiently. This project
converts audio into searchable study notes while keeping the original
transcript available for reference.

## Objectives

- Accept common lecture audio formats.
- Perform automatic speech recognition without training a model.
- Apply conservative text preprocessing.
- Extract up to ten useful keywords or phrases.
- Summarize long transcripts in manageable chunks.
- Provide downloadable transcript, summary, and keyword files.

## Features

- MP3, WAV, and M4A upload validation.
- Audio playback in the browser when supported by Streamlit.
- Whisper model selection (`small`, `base`, or `tiny`), with English
  deterministic decoding enabled by default.
- Lazy, cached model loading to avoid unnecessary startup downloads.
- Friendly validation and model failure messages.
- Persistent history for reopening up to ten previously generated lectures.
  Transcripts, summaries, keywords, and flashcards are saved locally in
  `outputs/history.json`; uploaded audio remains temporary and is never saved.
- A left-side study-material menu keeps Transcript, Summary, Keywords, and
  Flashcards easy to find.
- Flashcards open as large, centered, playful cards with reveal and next-card
  controls.
- Separate Transcript, Summary, and Keywords tabs.
- Grounded flashcards with playful questions, difficulty levels, answer reveal,
  next-card navigation, and CSV export.
- Temporary audio storage with cleanup after processing.

## System workflow

1. The user uploads an audio file.
2. The file is validated and written to a temporary path.
3. Whisper converts the audio to the original transcript.
4. Whitespace is normalized in a separate cleaned copy.
5. `TfidfVectorizer` ranks unigrams and bigrams.
6. The Transformer summarizer processes transcript chunks.
7. Results are displayed, saved in the current session history, and can be
   downloaded as text files.
8. Important transcript sentences become study flashcards with Easy, Medium,
   or Hard difficulty labels.

## Architecture

`app.py` contains only the Streamlit workflow and presentation. The `modules`
package contains small, independently testable functions:

- `transcription.py`: cached Whisper loading and transcription.
- `text_processing.py`: conservative transcript cleaning.
- `keyword_extraction.py`: TF-IDF ranking.
- `summarization.py`: cached Transformer loading, chunking, and summarization.
- `flashcards.py`: transcript-grounded flashcard generation and CSV export.

There is no database, server API, authentication layer, or persistent audio
storage. Uploaded audio is removed after the request finishes.

## Technology stack

- Python 3.10 or newer
- Streamlit
- `openai-whisper`
- Hugging Face `transformers`
- PyTorch
- scikit-learn
- NLTK is included in the supported stack but is not required for the basic
  whitespace-only preprocessing used here.

## Folder structure

```text
LectureMind-AI/
├── app.py
├── requirements.txt
├── README.md
├── .gitignore
├── modules/
│   ├── __init__.py
│   ├── transcription.py
│   ├── summarization.py
│   ├── keyword_extraction.py
│   └── text_processing.py
├── tests/
│   ├── __init__.py
│   └── test_modules.py
└── outputs/
    └── .gitkeep
```

## Windows PowerShell installation

Run these required commands from PowerShell:

```powershell
$project = "C:\Users\Dell\OneDrive\Desktop\Projects\ASR"
New-Item -ItemType Directory -Force -Path $project | Out-Null
Set-Location $project
code .
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, either run this once in the current user
scope, or use the activation command from a terminal with an appropriate
execution policy:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Whisper also requires FFmpeg. Install it with `winget` if available:

```powershell
winget install --id Gyan.FFmpeg.Shared -e
ffmpeg -version
```

If `winget` is unavailable, install FFmpeg from a trusted distribution and add
its `bin` directory to `PATH`, then reopen VS Code. Verifying with
`ffmpeg -version` is required before using audio transcription.

Run the application:

```powershell
.\.venv\Scripts\Activate.ps1
streamlit run app.py
```

The first transcription or summarization may download several hundred
megabytes of pretrained weights, so an internet connection is required for
the first model load. memory and execution time depend on the selected model size. `small` is the
default for better accuracy; `tiny` is useful on low-memory laptops, but may
produce less accurate wording.

## Sample usage

1. Start Streamlit and open the displayed local URL.
2. Upload a lecture recording.
3. Select **Generate Lecture Notes**.
4. Review the transcript, summary, keywords, and flashcards in their tabs.
5. Reopen an earlier lecture from **Lecture history** in the sidebar.
6. Download each result as a `.txt` file.

## Testing

The lightweight tests do not load or download pretrained models:

```powershell
.\.venv\Scripts\Activate.ps1
python -m unittest discover -s tests -v
```

They cover preprocessing, TF-IDF extraction, empty input validation, and
module imports. Real audio transcription and Transformer summarization should
be smoke-tested manually after model downloads are available.

## Word Error Rate (WER)

WER measures ASR errors against a trusted reference transcript:

```text
WER = (substitutions + deletions + insertions) / number of reference words
```

For an actual evaluation, normalize both the reference and Whisper output in
the same way, align their word sequences, and report the resulting WER. This
project does **not** claim a measured WER because it does not ship a reference
transcript or benchmark audio.

## Limitations

- CPU transcription and summarization can be slow.
- Accents, background noise, overlapping speakers, and technical vocabulary
  can reduce transcript quality.
- M4A support depends on FFmpeg and the local codec installation.
- Chunk summaries are combined rather than globally re-summarized.
- Model downloads require internet access and local disk space.

## Future enhancements

- Add optional WER evaluation with user-provided reference transcripts.
- Add language selection and timestamp display.
- Add a configurable maximum audio duration.
- Add an optional second summarization pass for very long lectures.
- Add spaced-repetition progress tracking for flashcard review.
- Add integration tests using a short fixture audio file.

## Connection to the ASR syllabus

- **Automatic speech recognition:** Whisper converts recorded speech into text.
- **Text preprocessing and TF-IDF:** conservative cleaning prepares text and
  TF-IDF identifies informative terms and phrases.
- **Neural language models:** a pretrained Transformer generates summaries.
- **WER evaluation:** the README documents how to calculate WER when a
  reference transcript is available.

All models are integrated as pretrained components. No speech or language
model is trained or fine-tuned by this application.
