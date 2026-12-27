"""Single source of truth for application version and identity."""

APP_NAME = "Sonu AI Portable Studio"
APP_ID = "sonu-ai-portable-studio"
VERSION = "1.0.0"
VERSION_TUPLE = (1, 0, 0)
BUILD_CHANNEL = "stable"
COPYRIGHT = "Copyright (c) 2026 Sonu AI Portable Studio contributors."
REPOSITORY = "https://github.com/sonu-ai/Sonu-AI-Portable-Studio"
MINIMUM_WINDOWS = (10, 0, 0)


def version_string() -> str:
    return f"{APP_NAME} v{VERSION} ({BUILD_CHANNEL})"
