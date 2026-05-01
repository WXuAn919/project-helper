from __future__ import annotations

from pathlib import Path
from typing import Any

from .indexer import SKIP_DIRS, is_code_file, safe_read


def project_root(project: dict[str, Any]) -> Path:
    return Path(project["local_path"]).resolve()


def ensure_inside_root(root: Path, relative_path: str) -> Path:
    target = (root / relative_path).resolve()
    if root != target and root not in target.parents:
        raise ValueError("文件路径越界")
    return target


def list_source_files(root: Path, max_files: int = 1000) -> list[dict[str, Any]]:
    if not root.exists():
        return []

    files: list[dict[str, Any]] = []
    for path in root.rglob("*"):
        if len(files) >= max_files:
            break
        rel = path.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if path.is_file() and is_code_file(path):
            files.append(
                {
                    "path": rel.as_posix(),
                    "name": path.name,
                    "size": path.stat().st_size,
                    "extension": path.suffix.lower(),
                }
            )
    return sorted(files, key=lambda item: item["path"].lower())


def read_source_file(root: Path, relative_path: str, limit: int = 300_000) -> dict[str, Any]:
    target = ensure_inside_root(root, relative_path)
    if not target.exists() or not target.is_file():
        raise FileNotFoundError(relative_path)
    if not is_code_file(target):
        raise ValueError("该文件类型暂不支持直接阅读")
    content = safe_read(target, limit)
    if content == "" and target.stat().st_size > limit:
        raise ValueError("文件过大，暂不支持直接打开")
    return {
        "path": target.relative_to(root).as_posix(),
        "name": target.name,
        "size": target.stat().st_size,
        "content": content,
    }
