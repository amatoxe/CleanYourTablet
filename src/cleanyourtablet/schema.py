"""Load and validate model lists and appliance profiles."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from cleanyourtablet.paths import lists_dir, profiles_dir

LIST_REQUIRED = (
    "id",
    "name",
    "category",
    "standard",
    "safety",
    "safety_source",
    "confidence",
    "confidence_source",
    "description",
)
PROFILE_KEEP_REQUIRED = ("package", "name", "needs")
SAFETY_LEVELS = {"recommended", "advanced", "expert", "unsafe", "unlisted"}
CONFIDENCE_LEVELS = {"high", "medium", "low"}
NEED_NAMES = {
    "webview",
    "play_services",
    "play_store",
    "documents",
    "vpn",
    "network",
    "accessibility",
    "kimi",
    "tts",
}


class SchemaError(ValueError):
    pass


@dataclass
class PackageEntry:
    id: str
    name: str
    category: str
    standard: bool
    safety: str
    safety_source: str
    confidence: str
    confidence_source: str
    description: str
    notes: str = ""


@dataclass
class ModelList:
    model: str
    product: str
    model_numbers: list[str]
    soc: str
    android: str
    notes: str
    sources: list[dict[str, str]]
    packages: list[PackageEntry]
    path: Path
    brand: str = ""
    skin: str = ""
    support: str = "supported"


@dataclass
class KeepApp:
    package: str
    name: str
    needs: list[str]
    notes: str = ""


@dataclass
class Profile:
    name: str
    description: str
    keep: list[KeepApp]
    extra_keep: list[str] = field(default_factory=list)
    also_keep: list[str] = field(default_factory=list)
    sources: list[dict[str, str]] = field(default_factory=list)
    path: Path | None = None


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SchemaError(f"File not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise SchemaError(f"Invalid JSON in {path}: {exc}") from exc


def load_list(path: Path) -> ModelList:
    data = _read_json(path)
    if not isinstance(data, dict):
        raise SchemaError(f"{path} must be a JSON object")
    for key in ("model", "product", "model_numbers", "soc", "android", "packages"):
        if key not in data:
            raise SchemaError(f"{path} is missing '{key}'")
    packages: list[PackageEntry] = []
    seen: set[str] = set()
    for index, raw in enumerate(data["packages"]):
        if not isinstance(raw, dict):
            raise SchemaError(f"{path} package #{index} must be an object")
        missing = [key for key in LIST_REQUIRED if key not in raw]
        if missing:
            raise SchemaError(f"{path} package #{index} is missing {', '.join(missing)}")
        package_id = str(raw["id"]).strip()
        if not package_id:
            raise SchemaError(f"{path} package #{index} has an empty id")
        if package_id in seen:
            raise SchemaError(f"{path} lists {package_id} twice")
        seen.add(package_id)
        safety = str(raw["safety"]).lower()
        confidence = str(raw["confidence"]).lower()
        if safety not in SAFETY_LEVELS:
            raise SchemaError(f"{package_id} has unknown safety '{raw['safety']}'")
        if confidence not in CONFIDENCE_LEVELS:
            raise SchemaError(f"{package_id} has unknown confidence '{raw['confidence']}'")
        if not isinstance(raw["standard"], bool):
            raise SchemaError(f"{package_id} standard must be true or false")
        packages.append(
            PackageEntry(
                id=package_id,
                name=str(raw["name"]),
                category=str(raw["category"]),
                standard=raw["standard"],
                safety=safety,
                safety_source=str(raw["safety_source"]),
                confidence=confidence,
                confidence_source=str(raw["confidence_source"]),
                description=str(raw["description"]),
                notes=str(raw.get("notes", "")),
            )
        )
    return ModelList(
        model=str(data["model"]),
        product=str(data["product"]),
        model_numbers=[str(item) for item in data["model_numbers"]],
        soc=str(data["soc"]),
        android=str(data["android"]),
        notes=str(data.get("notes", "")),
        sources=list(data.get("sources", [])),
        packages=packages,
        path=path,
        brand=str(data.get("brand", "")),
        skin=str(data.get("skin", "")),
        support=str(data.get("support", "supported")),
    )


def load_profile(path: Path) -> Profile:
    data = _read_json(path)
    if not isinstance(data, dict):
        raise SchemaError(f"{path} must be a JSON object")
    for key in ("name", "description", "keep"):
        if key not in data:
            raise SchemaError(f"{path} is missing '{key}'")
    keep: list[KeepApp] = []
    seen: set[str] = set()
    for index, raw in enumerate(data["keep"]):
        if not isinstance(raw, dict):
            raise SchemaError(f"{path} keep #{index} must be an object")
        missing = [key for key in PROFILE_KEEP_REQUIRED if key not in raw]
        if missing:
            raise SchemaError(f"{path} keep #{index} is missing {', '.join(missing)}")
        package_id = str(raw["package"]).strip()
        if package_id in seen:
            raise SchemaError(f"{path} keeps {package_id} twice")
        seen.add(package_id)
        needs = [str(item) for item in raw["needs"]]
        unknown = [item for item in needs if item not in NEED_NAMES]
        if unknown:
            raise SchemaError(f"{package_id} has unknown needs: {', '.join(unknown)}")
        keep.append(
            KeepApp(
                package=package_id,
                name=str(raw["name"]),
                needs=needs,
                notes=str(raw.get("notes", "")),
            )
        )
    extra = [str(item) for item in data.get("extra_keep", [])]
    also_keep = [str(item) for item in data.get("also_keep", [])]
    return Profile(
        name=str(data["name"]),
        description=str(data["description"]),
        keep=keep,
        extra_keep=extra,
        also_keep=also_keep,
        sources=list(data.get("sources", [])),
        path=path,
    )


def load_keep_groups(path: Path | None = None) -> dict[str, list[str]]:
    group_path = path or (lists_dir() / "keep-groups.json")
    data = _read_json(group_path)
    groups = data.get("groups") if isinstance(data, dict) else None
    if not isinstance(groups, dict):
        raise SchemaError(f"{group_path} must contain a 'groups' map")
    parsed: dict[str, list[str]] = {}
    for name, packages in groups.items():
        if not isinstance(packages, list):
            raise SchemaError(f"Keep group '{name}' must be a list of packages")
        parsed[str(name)] = [str(item) for item in packages]
    return parsed


def resolve_keep_groups(names: list[str], groups: dict[str, list[str]] | None = None) -> list[str]:
    catalog = groups if groups is not None else load_keep_groups()
    packages: list[str] = []
    unknown = [name for name in names if name not in catalog]
    if unknown:
        known = ", ".join(sorted(catalog)) or "(none)"
        raise SchemaError(f"Unknown keep group(s): {', '.join(unknown)}. Known groups: {known}")
    for name in names:
        packages.extend(catalog[name])
    return packages


def find_list(name: str) -> Path:
    directory = lists_dir()
    candidates = [
        directory / name,
        directory / f"{name}.json",
    ]
    for path in candidates:
        if path.is_file():
            return path
    matches = sorted(
        path for path in directory.glob("*.json") if path.stem not in {"floor", "devices"}
    )
    known = ", ".join(path.stem for path in matches) or "(none)"
    raise SchemaError(f"No list named {name}. Known lists: {known}")


def find_profile(name: str) -> Path:
    directory = profiles_dir()
    candidates = [
        directory / name,
        directory / f"{name}.json",
    ]
    for path in candidates:
        if path.is_file():
            return path
    matches = sorted(directory.glob("*.json"))
    known = ", ".join(path.stem for path in matches) or "(none)"
    raise SchemaError(f"No profile named {name}. Known profiles: {known}")
