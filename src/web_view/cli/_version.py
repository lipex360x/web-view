"""The version of the installed `web-view` distribution."""

from __future__ import annotations

from importlib import metadata


def resolve_version() -> str:
    try:
        return metadata.version("web-view")
    except metadata.PackageNotFoundError:
        return "unknown"
