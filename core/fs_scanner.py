from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Optional, Set


CODE_EXTENSIONS: Set[str] = {
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".go",
    ".java",
    ".cs",
    ".rb",
    ".php",
    ".rs",
    ".groovy",
}

CONFIG_FILENAMES: Set[str] = {
    "docker-compose.yml",
    "docker-compose.yaml",
}


@dataclass
class FileUnit:
    path: Path
    is_config: bool = False

    @property
    def language(self) -> str:
        if self.is_config:
            return "config"
        suffix = self.path.suffix.lower()
        return suffix.lstrip(".") if suffix else "unknown"


@dataclass
class ServiceUnit:
    id: str
    name: str
    root_path: Path
    code_files: List[Path] = field(default_factory=list)
    config_files: List[Path] = field(default_factory=list)


def _iter_files(root: Path) -> Iterable[Path]:
    if root.is_file():
        yield root
        return

    for path in root.rglob("*"):
        if path.is_file():
            yield path


def _classify_file(path: Path) -> Optional[FileUnit]:
    name = path.name
    suffix = path.suffix.lower()

    if name.startswith("Dockerfile"):
        return FileUnit(path=path, is_config=True)
    if name in CONFIG_FILENAMES:
        return FileUnit(path=path, is_config=True)

    if suffix in CODE_EXTENSIONS:
        return FileUnit(path=path, is_config=False)

    return None


def scan_path(root: Path, max_files: Optional[int] = None) -> List[ServiceUnit]:
    """
    Discover code and configuration files under the given root and group them
    into coarse-grained 'services' based on directory structure.
    """
    root = root.resolve()
    services: dict[str, ServiceUnit] = {}

    def ensure_service(dir_path: Path) -> ServiceUnit:
        rel = dir_path.relative_to(root) if dir_path != root else Path(".")
        service_id = str(rel)
        if service_id not in services:
            name = rel.name if rel != Path(".") else root.name
            services[service_id] = ServiceUnit(
                id=service_id,
                name=name,
                root_path=dir_path,
            )
        return services[service_id]

    count = 0
    for path in _iter_files(root):
        classified = _classify_file(path)
        if classified is None:
            continue

        count += 1
        if max_files is not None and count > max_files:
            break

        service_dir = path.parent
        service = ensure_service(service_dir)

        if classified.is_config:
            service.config_files.append(path)
        else:
            service.code_files.append(path)

    return list(services.values())

