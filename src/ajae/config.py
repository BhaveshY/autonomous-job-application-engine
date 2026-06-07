"""Configuration loading helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.11+ is required.
    tomllib = None  # type: ignore[assignment]


def load_config(path: str | Path | None) -> dict[str, Any]:
    if not path:
        return {}
    config_path = Path(path)
    if tomllib is None:
        raise RuntimeError("tomllib is required to load TOML configuration")
    data = tomllib.loads(config_path.read_text(encoding="utf-8"))
    return _resolve_paths(data, base_dir=config_path.parent)


def _resolve_paths(data: dict[str, Any], *, base_dir: Path) -> dict[str, Any]:
    run = data.get("run")
    if not isinstance(run, dict):
        return data
    for key in ("cv", "jobs", "state_dir"):
        value = run.get(key)
        if isinstance(value, str) and value and not Path(value).is_absolute():
            run[key] = str((base_dir / value).resolve())
    return data
