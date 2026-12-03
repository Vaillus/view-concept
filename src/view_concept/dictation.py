"""Dictation: the page records the user's voice and the server has it transcribed.

The server sends the recording to a transcription server that speaks OpenAI's API
(`POST <base>/audio/transcriptions`, a multipart form with `file` and `model`, answered
by `{"text": ...}`), named by VIEW_CONCEPT_STT_URL, its base address up to `/v1`. With
the variable unset dictation is off and the page shows no microphone. The browser never
talks to the transcription server: it may listen on this machine only.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
import uuid

URL_ENV = "VIEW_CONCEPT_STT_URL"
MODEL_ENV = "VIEW_CONCEPT_STT_MODEL"
KEY_ENV = "VIEW_CONCEPT_STT_KEY"
DEFAULT_MODEL = "whisper-1"
# OpenAI's own limit on a recording, and far above what a comment takes.
MAX_BYTES = 25 * 1024 * 1024
TIMEOUT = 120.0

# The file name's extension tells the transcription server the container of the recording.
EXTENSIONS = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mp4": "mp4",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
}


class DictationError(Exception):
    """The transcription server is not set, cannot be reached or refused the recording."""


def base_url() -> str:
    return os.environ.get(URL_ENV, "").strip().rstrip("/")


def enabled() -> bool:
    return bool(base_url())


def _form(audio: bytes, content_type: str, model: str) -> tuple[bytes, str]:
    """The multipart body of a transcription request and its Content-Type."""
    kind = content_type.split(";")[0].strip().lower()
    name = f"dictation.{EXTENSIONS.get(kind, 'webm')}"
    boundary = uuid.uuid4().hex
    head = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="model"\r\n\r\n{model}\r\n'
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
        f"Content-Type: {kind or 'application/octet-stream'}\r\n\r\n"
    ).encode()
    body = head + audio + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def transcribe(audio: bytes, content_type: str) -> str:
    """The text spoken in `audio`, a recording in the container `content_type` names."""
    base = base_url()
    if not base:
        raise DictationError(f"dictation is off: {URL_ENV} is not set")
    body, form_type = _form(audio, content_type, os.environ.get(MODEL_ENV) or DEFAULT_MODEL)
    headers = {"Content-Type": form_type}
    if key := os.environ.get(KEY_ENV):
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(f"{base}/audio/transcriptions", data=body, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            answer = json.load(response)
    except urllib.error.HTTPError as e:
        raise DictationError(f"the transcription server answered {e.code}") from e
    except (OSError, ValueError) as e:
        raise DictationError(f"the transcription server did not answer: {e}") from e
    text = answer.get("text") if isinstance(answer, dict) else None
    if not isinstance(text, str):
        raise DictationError("the transcription server sent no text")
    return text.strip()
