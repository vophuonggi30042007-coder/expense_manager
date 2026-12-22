import json
import os
import tempfile
from pathlib import Path

from i18n import available_languages


def load_settings(
    path: str | Path = "settings.json",
) -> dict[str, str]:
    """Đọc cài đặt ngôn ngữ hoặc trả về tiếng Việt mặc định."""
    try:
        with open(path, encoding="utf-8-sig") as settings_file:
            settings = json.load(settings_file)
    except (OSError, ValueError):
        return {"language": "vi"}

    if not isinstance(settings, dict):
        return {"language": "vi"}
    language = settings.get("language")
    if (
        not isinstance(language, str)
        or language not in available_languages()
    ):
        return {"language": "vi"}
    return {"language": language}


def save_settings(
    settings: dict[str, str],
    path: str | Path = "settings.json",
) -> None:
    """Lưu cài đặt ngôn ngữ bằng cách thay file nguyên tử."""
    if not isinstance(settings, dict):
        raise ValueError("settings phải là dict")
    language = settings.get("language")
    if not isinstance(language, str) or language not in available_languages():
        raise ValueError("language không được hỗ trợ")

    destination = Path(path)
    temporary_path: str | None = None
    descriptor: int | None = None
    try:
        descriptor, temporary_path = tempfile.mkstemp(
            dir=destination.parent,
        )
        with os.fdopen(descriptor, "w", encoding="utf-8") as temporary_file:
            descriptor = None
            json.dump(
                {"language": language},
                temporary_file,
                ensure_ascii=False,
                indent=2,
            )
        os.replace(temporary_path, destination)
        temporary_path = None
    except BaseException:
        if descriptor is not None:
            os.close(descriptor)
        if temporary_path is not None:
            try:
                os.remove(temporary_path)
            except OSError:
                pass
        raise
