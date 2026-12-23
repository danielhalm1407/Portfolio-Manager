"""Local speech-to-text — ffmpeg decodes the audio, faster-whisper transcribes it.

THE TWO STAGES, AND WHY ffmpeg DOES THE FIRST
---------------------------------------------
1. Decode: an MP3 is compressed audio. Whisper wants raw samples — 16 kHz, mono, 32-bit
   floats. faster-whisper normally does this step itself through PyAV (Python bindings to
   ffmpeg's libraries), but PyAV 19 dropped the `metadata_errors` argument faster-whisper
   1.2.1 still passes, so its built-in loader raises TypeError. Calling the ffmpeg binary
   directly does the same conversion with no Python binding in between to drift out of step.
2. Transcribe: faster-whisper runs OpenAI's open Whisper model through CTranslate2, with int8
   quantisation — the same model weights, several times faster on a CPU than the reference
   implementation.

Heavy imports (numpy, faster_whisper) are inside the functions, so importing this module costs
nothing and a checkout without the `transcribe` extra still imports portutils.ingestion.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

# Whisper was trained on 16 kHz mono audio; feeding anything else makes it resample or misread.
_SAMPLE_RATE = 16_000

# One loaded model per (name, compute_type), reused across episodes in a run: loading small.en
# takes a few seconds, transcribing a 12-minute episode about two minutes.
_MODEL_CACHE: dict[tuple[str, str], object] = {}


def decode_audio(path: str | Path):
    # ============================================================================
    # MP3 (or any format ffmpeg reads) -> float32 numpy array at 16 kHz mono.
    # Raw samples go to stdout (`-f f32le pipe:1`) so no intermediate file is
    # written. Raises with ffmpeg's own message if the binary is missing or fails.
    # ============================================================================
    import numpy as np

    # Fail with an actionable message rather than FileNotFoundError from subprocess.
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg not found on PATH — install it (e.g. `winget install ffmpeg`,"
                           " `brew install ffmpeg`, `apt-get install ffmpeg`).")
    cmd = [
        "ffmpeg", "-nostdin", "-loglevel", "error",
        "-i", str(path),
        # -ac 1: downmix to mono; -ar: resample to Whisper's rate; f32le: little-endian floats,
        # exactly the dtype numpy reads below.
        "-ac", "1", "-ar", str(_SAMPLE_RATE), "-f", "f32le", "pipe:1",
    ]
    proc = subprocess.run(cmd, capture_output=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed on {path}: {proc.stderr.decode(errors='replace')}")
    return np.frombuffer(proc.stdout, dtype=np.float32)


def transcribe_audio(path: str | Path, model: str = "small.en", compute_type: str = "int8",
                     beam_size: int = 1) -> str:
    # ============================================================================
    # AUDIO FILE -> TRANSCRIPT TEXT, one Whisper segment per line.
    # Called by the pipeline only when a source has no feed or show-notes
    # transcript. CPU-bound; ~110 s for 12 min of audio with small.en on 4 cores.
    # ============================================================================
    from faster_whisper import WhisperModel

    audio = decode_audio(path)

    # Load once per run and cache — see _MODEL_CACHE.
    key = (model, compute_type)
    if key not in _MODEL_CACHE:
        _MODEL_CACHE[key] = WhisperModel(model, device="cpu", compute_type=compute_type)
    whisper = _MODEL_CACHE[key]

    # vad_filter drops silence and music beds before decoding, which both saves time and stops
    # Whisper "hallucinating" words into the intro jingle. beam_size 1 (greedy) is ~2x faster
    # than the default 5 and was indistinguishable on a test episode.
    segments, _info = whisper.transcribe(audio, beam_size=beam_size, vad_filter=True)
    # `segments` is a lazy generator: the transcription actually runs while this join consumes it.
    return "\n".join(s.text.strip() for s in segments if s.text.strip())
