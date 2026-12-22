import json
from pathlib import Path

import pytest

import settings as settings_module
from settings import load_settings, save_settings


def test_load_settings_returns_default_when_file_is_missing(
    tmp_path: Path,
) -> None:
    """Xác nhận file chưa tồn tại dùng ngôn ngữ mặc định."""
    assert load_settings(tmp_path / "settings.json") == {"language": "vi"}


@pytest.mark.parametrize("language", ["vi", "en", "zh_TW"])
def test_load_settings_returns_valid_language(
    tmp_path: Path,
    language: str,
) -> None:
    """Xác nhận đọc đúng từng mã ngôn ngữ hợp lệ."""
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps({"language": language}),
        encoding="utf-8",
    )

    assert load_settings(path) == {"language": language}


def test_load_settings_accepts_utf8_bom_file(tmp_path: Path) -> None:
    """Xác nhận file settings UTF-8 có BOM được đọc bình thường."""
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps({"language": "en"}),
        encoding="utf-8-sig",
    )

    assert load_settings(path) == {"language": "en"}


@pytest.mark.parametrize(
    "content",
    [
        pytest.param("{", id="invalid-json"),
        pytest.param("", id="empty-file"),
        pytest.param("[]", id="list"),
        pytest.param('"vi"', id="string"),
        pytest.param("5", id="number"),
        pytest.param("null", id="null"),
        pytest.param("{}", id="missing-language"),
        pytest.param('{"language": 5}', id="language-number"),
        pytest.param('{"language": null}', id="language-null"),
        pytest.param('{"language": ["vi"]}', id="language-list"),
        pytest.param('{"language": {"a": 1}}', id="language-object"),
        pytest.param('{"language": "fr"}', id="unsupported-fr"),
        pytest.param('{"language": "VI"}', id="unsupported-uppercase"),
        pytest.param('{"language": "zh_tw"}', id="unsupported-locale-case"),
        pytest.param('{"language": ""}', id="empty-language"),
    ],
)
def test_load_settings_returns_default_for_invalid_contents(
    tmp_path: Path,
    content: str,
) -> None:
    """Xác nhận nội dung sai luôn trả cấu hình mặc định."""
    path = tmp_path / "settings.json"
    path.write_text(content, encoding="utf-8")

    assert load_settings(path) == {"language": "vi"}


def test_load_settings_ignores_extra_keys_and_returns_fresh_dict(
    tmp_path: Path,
) -> None:
    """Xác nhận chỉ trả khóa language và không dùng lại dict nội bộ."""
    path = tmp_path / "settings.json"
    path.write_text(
        '{"language": "en", "theme": "dark"}',
        encoding="utf-8",
    )

    settings = load_settings(path)
    assert settings == {"language": "en"}
    settings["language"] = "fr"
    settings["extra"] = "changed"

    assert load_settings(path) == {"language": "en"}


@pytest.mark.parametrize("language", ["vi", "en", "zh_TW"])
def test_save_settings_writes_utf8_indented_json(
    tmp_path: Path,
    language: str,
) -> None:
    """Xác nhận ghi JSON UTF-8 có thụt lề và đọc lại được."""
    path = tmp_path / "settings.json"

    save_settings({"language": language}, path)

    content = path.read_text(encoding="utf-8")
    assert json.loads(content) == {"language": language}
    assert '\n  "language"' in content
    assert load_settings(path) == {"language": language}


def test_save_settings_ignores_extra_keys(tmp_path: Path) -> None:
    """Xác nhận chỉ ghi khóa language từ cấu hình đầu vào."""
    path = tmp_path / "settings.json"

    save_settings({"language": "en", "theme": "dark"}, path)

    assert json.loads(path.read_text(encoding="utf-8")) == {
        "language": "en"
    }


@pytest.mark.parametrize("as_string", [False, True])
def test_save_settings_overwrites_file_and_accepts_path_types(
    tmp_path: Path,
    as_string: bool,
) -> None:
    """Xác nhận ghi đè file và nhận cả str lẫn Path."""
    path = tmp_path / "settings.json"
    path.write_bytes(b"old settings")
    target: str | Path = str(path) if as_string else path

    save_settings({"language": "zh_TW"}, target)

    assert json.loads(path.read_text(encoding="utf-8")) == {
        "language": "zh_TW"
    }


@pytest.mark.parametrize(
    "settings",
    [
        pytest.param(None, id="none"),
        pytest.param([], id="list"),
        pytest.param("vi", id="string"),
        pytest.param({}, id="missing-language"),
        pytest.param({"language": 5}, id="language-number"),
        pytest.param({"language": None}, id="language-null"),
        pytest.param({"language": ["vi"]}, id="language-list"),
        pytest.param({"language": "fr"}, id="unsupported-fr"),
        pytest.param({"language": "VI"}, id="unsupported-uppercase"),
        pytest.param({"language": ""}, id="empty-language"),
    ],
)
@pytest.mark.parametrize("file_exists", [False, True])
def test_save_settings_rejects_invalid_values_without_touching_files(
    tmp_path: Path,
    settings: object,
    file_exists: bool,
) -> None:
    """Xác nhận cấu hình sai không tạo file hay làm đổi file cũ."""
    path = tmp_path / "settings.json"
    original = b"existing settings"
    if file_exists:
        path.write_bytes(original)

    with pytest.raises(ValueError):
        save_settings(settings, path)

    if file_exists:
        assert path.read_bytes() == original
        assert list(tmp_path.iterdir()) == [path]
    else:
        assert not path.exists()
        assert list(tmp_path.iterdir()) == []


def test_save_settings_does_not_create_missing_parent_directory(
    tmp_path: Path,
) -> None:
    """Xác nhận thư mục đích không tự được tạo."""
    path = tmp_path / "missing" / "settings.json"

    with pytest.raises(FileNotFoundError):
        save_settings({"language": "en"}, path)

    assert not path.parent.exists()


def test_save_settings_leaves_no_temporary_file_after_success(
    tmp_path: Path,
) -> None:
    """Xác nhận sau khi lưu chỉ còn file đích."""
    path = tmp_path / "settings.json"

    save_settings({"language": "en"}, path)

    assert list(tmp_path.iterdir()) == [path]


def test_save_settings_cleans_temporary_file_when_replace_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Xác nhận lỗi replace giữ file cũ và dọn file tạm."""
    path = tmp_path / "settings.json"
    original = b"existing settings"
    path.write_bytes(original)

    def fail_replace(source: object, destination: object) -> None:
        """Mô phỏng lỗi khi thay file đích."""
        raise OSError("replace failed")

    monkeypatch.setattr(settings_module.os, "replace", fail_replace)

    with pytest.raises(OSError, match="replace failed"):
        save_settings({"language": "zh_TW"}, path)

    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


def test_settings_default_paths_use_current_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Xác nhận đường dẫn mặc định trỏ đến thư mục hiện tại."""
    monkeypatch.chdir(tmp_path)

    save_settings({"language": "en"})

    assert (tmp_path / "settings.json").exists()
    assert load_settings() == {"language": "en"}
