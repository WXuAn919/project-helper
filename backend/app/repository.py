from __future__ import annotations

import hashlib
import re
import shutil
import stat
import subprocess
from pathlib import Path
from urllib.parse import urlparse

from .config import get_settings


GITHUB_RE = re.compile(r"^https://github\.com/[\w.-]+/[\w.-]+/?$")


def normalize_repo_url(repo_url: str) -> str:
    url = repo_url.strip()
    if url.endswith(".git"):
        url = url[:-4]
    url = url.rstrip("/")
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or parsed.netloc.lower() != "github.com":
        raise ValueError("目前仅支持 https://github.com/{owner}/{repo} 格式的仓库地址")
    if not GITHUB_RE.match(url):
        raise ValueError("GitHub 仓库地址格式不正确")
    return url


def repo_hash(repo_url: str) -> str:
    return hashlib.sha256(repo_url.encode("utf-8")).hexdigest()[:16]


def repo_local_path(repo_url: str) -> Path:
    settings = get_settings()
    parsed = urlparse(repo_url)
    owner, name = parsed.path.strip("/").split("/")[:2]
    return settings.repos_dir / f"{owner}__{name}__{repo_hash(repo_url)}"


def remove_tree(path: Path) -> bool:
    def on_error(func, target, _exc_info):
        try:
            Path(target).chmod(stat.S_IWRITE)
            func(target)
        except OSError:
            pass

    try:
        shutil.rmtree(path, onerror=on_error)
        return True
    except OSError:
        return False


def clone_or_refresh(repo_url: str, local_path: Path, force: bool = False) -> str:
    if local_path.exists() and (local_path / ".git").exists():
        if force:
            return "已复用本地仓库并重新分析"
        return "仓库已存在，复用本地副本"
    if local_path.exists():
        removed = remove_tree(local_path)
        if not removed:
            raise RuntimeError("本地仓库目录损坏且无法清理，请关闭占用该目录的程序后重试")
    local_path.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        ["git", "clone", "--depth", "1", f"{repo_url}.git", str(local_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git clone 失败")
    return "仓库克隆完成"
