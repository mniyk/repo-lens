from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import stat
from dataclasses import asdict, dataclass
from pathlib import Path

from repo_lens import config

GITHUB_URL = re.compile(r"^https://github\.com/([\w-]+)/([\w.-]+?)(?:\.git)?/?$")


class RepoError(Exception):
    pass


@dataclass(frozen=True)
class Repo:
    owner: str
    name: str

    @property
    def slug(self) -> str:
        return f"{self.owner}/{self.name}"


class RepoRegistry:
    def __init__(self, path: Path = config.REPOS_FILE) -> None:
        self.path = path
        self.repos: list[Repo] = []

    def load(self) -> None:
        if self.path.exists():
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.repos = [Repo(**r) for r in data]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = [asdict(r) for r in self.repos]
        self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def list(self) -> list[Repo]:
        return sorted(self.repos, key=lambda r: r.slug.lower())

    def clone_path(self, slug: str) -> Path:
        return config.CLONES_DIR / slug

    def parse(self, url: str) -> Repo:
        match = GITHUB_URL.match(url.strip())
        if not match:
            raise RepoError("Enter a URL like https://github.com/owner/repo")
        repo = Repo(*match.groups())
        if repo in self.repos:
            raise RepoError(f"{repo.slug} is already registered")
        return repo

    async def add(self, repo: Repo) -> None:
        try:
            await self.git(
                "clone",
                "--depth", "1",
                "--no-recurse-submodules",
                "--template=",
                f"https://github.com/{repo.slug}",
                str(self.clone_path(repo.slug)),
            )
        except RepoError:
            self.delete_clone(repo.slug)
            raise
        self.repos.append(repo)
        self.save()

    def remove(self, slug: str) -> None:
        self.repos = [r for r in self.repos if r.slug != slug]
        self.save()
        self.delete_clone(slug)
        self.history_path(slug).unlink(missing_ok=True)

    def history_path(self, slug: str) -> Path:
        return config.HISTORY_DIR / f"{slug}.json"

    def load_history(self, slug: str) -> list[tuple[str, str]]:
        path = self.history_path(slug)
        if not path.exists():
            return []
        data = json.loads(path.read_text(encoding="utf-8"))
        return [(h["question"], h["answer"]) for h in data]

    def save_history(self, slug: str, history: list[tuple[str, str]]) -> None:
        path = self.history_path(slug)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = [{"question": q, "answer": a} for q, a in history]
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    async def update(self, slug: str) -> None:
        path = str(self.clone_path(slug))
        await self.git("-C", path, "fetch", "--depth", "1", "--no-recurse-submodules", "origin")
        await self.git("-C", path, "reset", "--hard", "FETCH_HEAD")

    def delete_clone(self, slug: str) -> None:
        def make_writable(func, path, _exc):
            os.chmod(path, stat.S_IWRITE)
            func(path)

        path = self.clone_path(slug)
        if path.exists():
            shutil.rmtree(path, onexc=make_writable)

    async def git(self, *args: str) -> None:
        process = await asyncio.create_subprocess_exec(
            "git",
            *args,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
        _, stderr = await process.communicate()
        if process.returncode != 0:
            raise RepoError(stderr.decode(errors="replace").strip().splitlines()[-1])

