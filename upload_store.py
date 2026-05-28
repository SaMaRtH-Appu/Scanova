"""Upload registry: list, add, delete uploaded files."""

import json
import time
import uuid
from pathlib import Path

REGISTRY_NAME = "upload_registry.json"


def _registry_path(uploads_root: Path) -> Path:
    return uploads_root / REGISTRY_NAME


def load_registry(uploads_root: Path) -> list:
    path = _registry_path(uploads_root)
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def save_registry(uploads_root: Path, items: list) -> None:
    uploads_root.mkdir(parents=True, exist_ok=True)
    _registry_path(uploads_root).write_text(
        json.dumps(items, indent=2), encoding="utf-8"
    )


def add_upload(uploads_root: Path, file_path: Path, original_name: str) -> dict:
    items = load_registry(uploads_root)
    entry = {
        "id": uuid.uuid4().hex[:12],
        "name": original_name,
        "path": str(file_path.resolve()),
        "size": file_path.stat().st_size if file_path.is_file() else 0,
        "uploaded_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    items.append(entry)
    save_registry(uploads_root, items)
    return entry


def delete_upload(uploads_root: Path, file_id: str) -> bool:
    items = load_registry(uploads_root)
    found = None
    kept = []
    for it in items:
        if it.get("id") == file_id:
            found = it
        else:
            kept.append(it)
    if not found:
        return False
    p = Path(found.get("path", ""))
    if p.is_file():
        try:
            p.unlink()
        except OSError:
            pass
    save_registry(uploads_root, kept)
    return True


def get_upload(uploads_root: Path, file_id: str):
    for it in load_registry(uploads_root):
        if it.get("id") == file_id:
            p = Path(it.get("path", ""))
            if p.is_file():
                return it
    return None


def clear_all(uploads_root: Path) -> int:
    items = load_registry(uploads_root)
    n = 0
    for it in items:
        p = Path(it.get("path", ""))
        if p.is_file():
            try:
                p.unlink()
                n += 1
            except OSError:
                pass
    save_registry(uploads_root, [])
    return n
