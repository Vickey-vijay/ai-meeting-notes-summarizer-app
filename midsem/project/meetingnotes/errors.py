"""Errors that carry a plain-English message for the user.

Every external failure (API, file, model) is turned into one of these so the
screen can show what went wrong and what to do next. Technical detail goes to
the log, not to the user.
"""
from __future__ import annotations

import re

# Keys must never reach the log, even inside an error body the service sends back.
_SECRET = re.compile(r"(AIza[0-9A-Za-z_\-]{20,}|nvapi-[0-9A-Za-z_\-]{10,}|Bearer\s+\S+)")


class AppError(Exception):
    """Base class. ``user_message`` is safe to show on screen."""

    user_message = "Something went wrong. Please try again."

    def __init__(self, user_message: str | None = None, detail: str = ""):
        super().__init__(detail or user_message or self.user_message)
        if user_message:
            self.user_message = user_message
        self.detail = _SECRET.sub("***", detail)


class MissingKeyError(AppError):
    user_message = "The API key is missing or not valid. Add it to the .env file and press Retry."


class RateLimitError(AppError):
    user_message = "The AI service is busy or the free limit is used up. Wait a few minutes and press Retry."


class ApiError(AppError):
    user_message = "The AI service returned an error. Press Retry in a moment."


class OfflineError(AppError):
    user_message = "Could not reach the AI service. Check the internet connection and press Retry."


class BadFileError(AppError):
    user_message = "This file could not be read. Check that it is a normal recording or transcript."


class EmptyInputError(AppError):
    user_message = "There is no text to summarize. The file or recording is empty."


class SilentAudioError(AppError):
    user_message = "The recording has no sound. Check that Share system audio was ticked and the microphone works."


class NotesInvalidError(AppError):
    user_message = "The model did not return usable notes after several tries. Press Retry."
