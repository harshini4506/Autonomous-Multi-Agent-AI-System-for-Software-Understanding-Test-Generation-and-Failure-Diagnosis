"""Whisper model loading and audio transcription."""

from functools import lru_cache
import os
from pathlib import Path
import shutil

SUPPORTED_AUDIO_TYPES = frozenset({"mp3", "wav", "m4a"})


def _ensure_ffmpeg_available() -> None:
    """Make common Windows winget FFmpeg installations visible to Whisper."""
    if shutil.which("ffmpeg") is not None:
        return

    winget_packages = (
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages",
        Path(os.environ.get("ProgramFiles", "")) / "ffmpeg",
    )
    for package_root in winget_packages:
        if not package_root.exists():
            continue
        for executable in package_root.glob("**/bin/ffmpeg.exe"):
            os.environ["PATH"] = f"{executable.parent}{os.pathsep}{os.environ['PATH']}"
            if shutil.which("ffmpeg") is not None:
                return


@lru_cache(maxsize=3)
def load_whisper_model(model_size: str = "base"):
    """Load and cache a Whisper model only when transcription is requested."""
    if model_size not in {"tiny", "base", "small", "medium", "large"}:
        raise ValueError("Unsupported Whisper model size.")

    try:
        import whisper
    except ImportError as error:
        raise RuntimeError(
            "openai-whisper is not installed. Install the dependencies from requirements.txt."
        ) from error

    try:
        return whisper.load_model(model_size)
    except Exception as error:
        raise RuntimeError(
            f"Whisper model '{model_size}' could not be loaded. "
            "Check your internet connection and available memory."
        ) from error


def transcribe_audio(
    audio_path: str, model_size: str = "small", language: str = "en"
) -> str:
    """Transcribe an audio path using deterministic English decoding."""
    if not audio_path:
        raise ValueError("An audio file path is required.")
    _ensure_ffmpeg_available()
    if shutil.which("ffmpeg") is None:
        raise RuntimeError(
            "FFmpeg is required to decode audio but was not found on PATH. "
            "Install FFmpeg and restart VS Code or the terminal before trying again."
        )

    model = load_whisper_model(model_size)
    try:
        result = model.transcribe(
            audio_path,
            task="transcribe",
            language=language,
            temperature=0,
            beam_size=5,
            best_of=5,
            condition_on_previous_text=False,
            fp16=False,
        )
    except Exception as error:
        raise RuntimeError(f"Audio transcription failed: {error}") from error

    transcript = result.get("text", "") if isinstance(result, dict) else ""
    if not isinstance(transcript, str):
        raise RuntimeError("Whisper returned an unexpected transcription result.")
    return transcript.strip()
