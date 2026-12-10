"""Declared architecture layers, read from `.sarand.toml` (R14-B).

    [architecture]
    layers = [
      { name = "interface", modules = ["sarand.cli", "sarand.renderers.*"] },
      { name = "core", modules = ["sarand.core.*"] },
      { name = "foundation", modules = ["sarand.models.*", "sarand.constants"] },
    ]

The list is ordered from the top down: a module of a layer may depend on its own layer
and on the layers below it; a dependency on a layer above is a violation
(`ARCH-LAYER`, docs/R14B_PLAN.md section 3.5). `modules` are `fnmatch` patterns over
dotted module names (case-sensitive; `*` also crosses `.`). Layers are never guessed
from names: without this table there are no layer findings.

As with `[todo]`, `[licenses]` and `[secrets]`, anything wrong (an unknown key, a bad
type, invalid TOML, an empty or duplicate name, a pattern that matches every module) is
an error; the CLI turns it into a warning and runs without layers.

لایه‌های معماریِ اعلام‌شده، از `.sarand.toml`. لایه هرگز از روی نام حدس زده نمی‌شود؛
بدون این جدول یافته‌ی لایه‌ای وجود ندارد. هر اشتباه خطاست و CLI آن را به هشدار تبدیل
می‌کند و بدون لایه ادامه می‌دهد.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

from sarand.core.license_policy import POLICY_FILENAME

_ARCHITECTURE_KEYS = {"layers"}
_LAYER_KEYS = {"name", "modules"}
MAX_LAYERS = 64


class ArchitectureConfigError(ValueError):
    """The `[architecture]` table of `.sarand.toml` is invalid (or ambiguous)."""


@dataclass(frozen=True)
class Layer:
    """One declared layer: a name and the module patterns that belong to it."""

    name: str
    patterns: tuple[str, ...]


def _matches_everything(pattern: str) -> bool:
    return all(ch in "*" for ch in pattern)


def parse_layers(text: str) -> tuple[Layer, ...]:
    """Parse the file's text. Empty tuple when there is no `[architecture]` table."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ArchitectureConfigError(f"invalid TOML: {exc}") from exc
    table = data.get("architecture")
    if table is None:
        return ()
    if not isinstance(table, dict):
        raise ArchitectureConfigError("`architecture` must be a table")
    unknown_keys = set(table) - _ARCHITECTURE_KEYS
    if unknown_keys:
        raise ArchitectureConfigError(
            f"[architecture] unknown key(s): {', '.join(sorted(unknown_keys))} "
            f"(expected: {', '.join(sorted(_ARCHITECTURE_KEYS))})"
        )
    raw = table.get("layers", [])
    if not isinstance(raw, list):
        raise ArchitectureConfigError("[architecture] layers must be a list of tables")
    if len(raw) > MAX_LAYERS:
        raise ArchitectureConfigError(
            f"[architecture] layers: at most {MAX_LAYERS} layers"
        )
    layers: list[Layer] = []
    names: set[str] = set()
    for number, entry in enumerate(raw, start=1):
        label = f"[architecture] layer #{number}"
        if not isinstance(entry, dict):
            raise ArchitectureConfigError(f"{label} must be a table")
        unknown = set(entry) - _LAYER_KEYS
        if unknown:
            raise ArchitectureConfigError(
                f"{label}: unknown key(s) {', '.join(sorted(unknown))} "
                f"(expected: {', '.join(sorted(_LAYER_KEYS))})"
            )
        name = entry.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ArchitectureConfigError(f"{label}: name must be a non-empty string")
        name = name.strip()
        if name in names:
            raise ArchitectureConfigError(f"{label}: the name {name!r} is used twice")
        names.add(name)
        modules = entry.get("modules")
        if not isinstance(modules, list) or not modules:
            raise ArchitectureConfigError(
                f"{label} ({name}): modules must be a non-empty list of strings"
            )
        patterns: list[str] = []
        for item in modules:
            if not isinstance(item, str) or not item.strip():
                raise ArchitectureConfigError(
                    f"{label} ({name}): modules must be non-empty strings"
                )
            pattern = item.strip()
            if _matches_everything(pattern):
                raise ArchitectureConfigError(
                    f"{label} ({name}): the pattern {item!r} would match every module"
                )
            patterns.append(pattern)
        layers.append(Layer(name=name, patterns=tuple(patterns)))
    return tuple(layers)


def load_layers(root: Path) -> tuple[Layer, ...]:
    """The project's declared layers (empty when there is no file or table).

    Raises ArchitectureConfigError when the file exists but is invalid.
    """
    path = root / POLICY_FILENAME
    if not path.is_file():
        return ()
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ArchitectureConfigError(f"cannot read {POLICY_FILENAME}: {exc}") from exc
    try:
        return parse_layers(text)
    except ArchitectureConfigError as exc:
        raise ArchitectureConfigError(f"{POLICY_FILENAME}: {exc}") from exc


def assign_layers(layers: tuple[Layer, ...], modules: list[str]) -> dict[str, int]:
    """Module name to the index of its layer (0 is the top layer).

    A module that matches no layer is left out; a module that matches two layers is an
    error, because its place would be a guess.
    """
    assigned: dict[str, int] = {}
    for module in modules:
        matching = [
            index
            for index, layer in enumerate(layers)
            if any(fnmatchcase(module, pattern) for pattern in layer.patterns)
        ]
        if len(matching) > 1:
            names = ", ".join(layers[i].name for i in matching)
            raise ArchitectureConfigError(
                f"[architecture] the module {module!r} matches more than one layer "
                f"({names})"
            )
        if matching:
            assigned[module] = matching[0]
    return assigned
