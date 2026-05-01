from __future__ import annotations

import json
import os
import re
from collections import Counter
from pathlib import Path
from typing import Any


SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".idea",
    ".vscode",
    "__pycache__",
    "node_modules",
    "dist",
    "build",
    "target",
    ".next",
    ".nuxt",
    ".venv",
    "venv",
    "env",
    ".pytest_cache",
    ".mypy_cache",
}

CODE_EXTENSIONS = {
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".vue",
    ".java",
    ".go",
    ".rs",
    ".c",
    ".cpp",
    ".h",
    ".hpp",
    ".cs",
    ".php",
    ".rb",
    ".swift",
    ".kt",
    ".kts",
    ".scala",
    ".sql",
    ".html",
    ".css",
    ".scss",
    ".sass",
    ".md",
    ".yaml",
    ".yml",
    ".toml",
    ".json",
    ".ini",
    ".sh",
    ".ps1",
    ".bat",
    ".dockerfile",
}

IMPORTANT_TEXT_FILES = {
    "README",
    "LICENSE",
    "CHANGELOG",
    "CONTRIBUTING",
    "NOTICE",
}

LANGUAGE_BY_EXT = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "React JSX",
    ".ts": "TypeScript",
    ".tsx": "React TSX",
    ".vue": "Vue",
    ".java": "Java",
    ".go": "Go",
    ".rs": "Rust",
    ".c": "C",
    ".cpp": "C++",
    ".h": "C/C++ Header",
    ".hpp": "C++ Header",
    ".cs": "C#",
    ".php": "PHP",
    ".rb": "Ruby",
    ".swift": "Swift",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".scala": "Scala",
    ".sql": "SQL",
    ".html": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".sass": "Sass",
    ".md": "Markdown",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".json": "JSON",
    ".sh": "Shell",
    ".ps1": "PowerShell",
    ".bat": "Batch",
}

MANIFESTS = {
    "package.json": "Node/Vue/React/前端工程",
    "pnpm-lock.yaml": "pnpm 依赖锁定",
    "yarn.lock": "Yarn 依赖锁定",
    "package-lock.json": "npm 依赖锁定",
    "pyproject.toml": "Python 项目配置",
    "requirements.txt": "Python 依赖",
    "Pipfile": "Python Pipenv",
    "poetry.lock": "Poetry 依赖锁定",
    "go.mod": "Go 模块",
    "Cargo.toml": "Rust 项目配置",
    "pom.xml": "Maven Java 项目",
    "build.gradle": "Gradle 项目",
    "Dockerfile": "容器镜像",
    "docker-compose.yml": "Docker Compose",
}

ENTRYPOINT_NAMES = {
    "main.py",
    "app.py",
    "server.py",
    "index.js",
    "main.js",
    "main.ts",
    "App.vue",
    "main.go",
    "lib.rs",
    "main.rs",
}


def is_code_file(path: Path) -> bool:
    if path.name == "Dockerfile":
        return True
    stem_upper = path.stem.upper()
    name_upper = path.name.upper()
    if name_upper in IMPORTANT_TEXT_FILES or stem_upper in IMPORTANT_TEXT_FILES:
        return True
    return path.suffix.lower() in CODE_EXTENSIONS


def should_skip(path: Path) -> bool:
    return any(part in SKIP_DIRS for part in path.parts)


def safe_read(path: Path, limit: int = 200_000) -> str:
    if path.stat().st_size > limit:
        return ""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def build_tree(root: Path, max_depth: int = 3, max_items: int = 350) -> list[str]:
    lines: list[str] = []
    root = root.resolve()

    def walk(current: Path, prefix: str, depth: int) -> None:
        if len(lines) >= max_items or depth > max_depth:
            return
        children = sorted(
            [child for child in current.iterdir() if not should_skip(child.relative_to(root))],
            key=lambda p: (not p.is_dir(), p.name.lower()),
        )
        for idx, child in enumerate(children):
            if len(lines) >= max_items:
                return
            connector = "`-- " if idx == len(children) - 1 else "|-- "
            rel_name = child.name + ("/" if child.is_dir() else "")
            lines.append(f"{prefix}{connector}{rel_name}")
            if child.is_dir() and depth < max_depth:
                extension = "    " if idx == len(children) - 1 else "|   "
                walk(child, prefix + extension, depth + 1)

    walk(root, "", 1)
    return lines


def detect_dependencies(root: Path) -> list[dict[str, Any]]:
    deps: list[dict[str, Any]] = []
    for path in root.rglob("*"):
        if path.is_dir() or should_skip(path.relative_to(root)):
            continue
        if path.name not in MANIFESTS:
            continue
        rel = path.relative_to(root).as_posix()
        item: dict[str, Any] = {"file": rel, "kind": MANIFESTS[path.name], "packages": []}
        text = safe_read(path, 80_000)
        if path.name == "package.json" and text:
            try:
                data = json.loads(text)
                packages = sorted(
                    {
                        *data.get("dependencies", {}).keys(),
                        *data.get("devDependencies", {}).keys(),
                    }
                )
                item["packages"] = packages[:40]
            except json.JSONDecodeError:
                pass
        elif path.name == "requirements.txt" and text:
            packages = []
            for line in text.splitlines():
                cleaned = line.strip()
                if cleaned and not cleaned.startswith("#"):
                    packages.append(re.split(r"[<>=~!]", cleaned, maxsplit=1)[0])
            item["packages"] = packages[:40]
        deps.append(item)
    return deps[:30]


def index_repository(root: Path) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    lang_counter: Counter[str] = Counter()
    entrypoints: list[str] = []
    total_bytes = 0

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name not in SKIP_DIRS]
        current = Path(dirpath)
        for filename in filenames:
            path = current / filename
            rel_path = path.relative_to(root)
            if should_skip(rel_path) or not is_code_file(path):
                continue
            size = path.stat().st_size
            total_bytes += size
            ext = path.suffix.lower()
            language = LANGUAGE_BY_EXT.get(ext, "Other")
            lang_counter[language] += 1
            if filename in ENTRYPOINT_NAMES:
                entrypoints.append(rel_path.as_posix())
            files.append(
                {
                    "path": rel_path.as_posix(),
                    "language": language,
                    "size": size,
                    "lines": safe_read(path, 250_000).count("\n") + 1 if size <= 250_000 else None,
                }
            )

    top_files = sorted(files, key=lambda item: item["size"], reverse=True)[:40]
    return {
        "root": str(root),
        "file_count": len(files),
        "total_bytes": total_bytes,
        "languages": lang_counter.most_common(),
        "tree": build_tree(root),
        "dependencies": detect_dependencies(root),
        "entrypoints": sorted(entrypoints)[:30],
        "top_files": top_files,
        "files": files[:2000],
    }


def search_code(root: Path, query: str, limit: int = 12) -> list[dict[str, Any]]:
    terms = [term.lower() for term in re.findall(r"[\w\u4e00-\u9fff]+", query) if len(term) > 1]
    if not terms:
        terms = [query.lower()]
    hits: list[dict[str, Any]] = []
    for path in root.rglob("*"):
        if path.is_dir() or should_skip(path.relative_to(root)) or not is_code_file(path):
            continue
        text = safe_read(path, 180_000)
        if not text:
            continue
        lower = text.lower()
        score = sum(lower.count(term) for term in terms)
        if score == 0:
            continue
        lines = text.splitlines()
        snippets = []
        for idx, line in enumerate(lines):
            if any(term in line.lower() for term in terms):
                start = max(0, idx - 2)
                end = min(len(lines), idx + 3)
                snippets.append(
                    {
                        "line": idx + 1,
                        "code": "\n".join(f"{i + 1}: {lines[i]}" for i in range(start, end)),
                    }
                )
                if len(snippets) >= 2:
                    break
        hits.append({"path": path.relative_to(root).as_posix(), "score": score, "snippets": snippets})
    return sorted(hits, key=lambda item: item["score"], reverse=True)[:limit]
