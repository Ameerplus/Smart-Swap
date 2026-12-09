"""Folders linked to an account, so `smartswap run` in that folder (or any
folder inside it) uses that account."""

from pathlib import Path

from . import paths
from .files import read_json, write_json_atomic


def folders_file() -> Path:
    return paths.data_dir() / "folders.json"


def load() -> dict[str, str]:
    try:
        data = read_json(folders_file(), default={})
    except ValueError:
        return {}
    return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)} if isinstance(data, dict) else {}


def _save(data: dict[str, str]) -> None:
    paths.ensure_data_dir()
    write_json_atomic(folders_file(), data)


def link(folder: Path, uuid: str) -> Path:
    folder = folder.expanduser().resolve()
    data = load()
    data[str(folder)] = uuid
    _save(data)
    return folder


def unlink(folder: Path) -> bool:
    folder = folder.expanduser().resolve()
    data = load()
    removed = data.pop(str(folder), None) is not None
    if removed:
        _save(data)
    return removed


def forget(uuid: str) -> None:
    """Remove every folder link to the account."""
    data = load()
    kept = {folder: linked for folder, linked in data.items() if linked != uuid}
    if len(kept) != len(data):
        _save(kept)


def account_for(folder: Path) -> tuple[Path, str] | None:
    """The closest linked folder at or above `folder`, and its account."""
    data = load()
    folder = folder.expanduser().resolve()
    for candidate in (folder, *folder.parents):
        if str(candidate) in data:
            return candidate, data[str(candidate)]
    return None
