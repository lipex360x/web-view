"""Install the skill bundled with the distribution into an agent's skill directory."""

from __future__ import annotations

import shutil
from contextlib import suppress
from importlib.resources import files
from pathlib import Path

from .cdp._shared import write_whole

_SKILL_FILES = ("SKILL.md", "agents/openai.yaml")


class SkillExistsError(FileExistsError):
    """The skill is already installed, and `force` was not given."""


def resolve_skill_dir(*, agent: str, scope: str, target: Path | None = None) -> Path:
    """Resolve a skill root, preserving any existing directory symlinks."""
    if target is not None:
        return target.expanduser().resolve() / "web-view"
    base = Path.cwd() if scope == "local" else Path.home()
    return (base / f".{agent}" / "skills").resolve() / "web-view"


def _backup_file(path: Path) -> Path:
    backup = path.with_name(f"{path.name}.bak")
    index = 1
    while backup.exists() or backup.is_symlink():
        backup = path.with_name(f"{path.name}.bak.{index}")
        index += 1
    try:
        shutil.copy2(path, backup)
    except OSError:
        with suppress(OSError):
            backup.unlink()
        raise
    return backup


def _restore(added: list[Path], backups: dict[Path, Path]) -> None:
    """Put the directory back as it was. A backup that cannot be copied back is kept."""
    for path, backup in backups.items():
        with suppress(OSError):
            if not path.exists() or path.read_bytes() != backup.read_bytes():
                shutil.copy2(backup, path)
            backup.unlink()
    for path in added:
        with suppress(OSError):
            path.unlink()


def install_skill(
    *, agent: str, scope: str, target: Path | None = None, force: bool = False
) -> Path:
    """Copy bundled skill files; explicit replacements retain numbered backups.

    When a file cannot be written, the files that were there are put back.
    """
    directory = resolve_skill_dir(agent=agent, scope=scope, target=target)
    contents = {
        directory / name: files("web_view.skill").joinpath(name).read_text(encoding="utf-8")
        for name in _SKILL_FILES
    }
    existing = [path for path in contents if path.exists()]
    if existing and not force:
        raise SkillExistsError(f"{existing[0]} already exists (use --force to back up and replace)")
    added = [path for path in contents if path not in existing]
    for path in contents:
        path.parent.mkdir(parents=True, exist_ok=True)
    backups: dict[Path, Path] = {}
    try:
        for path in existing:
            backups[path] = _backup_file(path)
        for path, content in contents.items():
            write_whole(path, content)
    except OSError:
        _restore(added, backups)
        raise
    return directory / "SKILL.md"
