from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List

from core.fs_scanner import ServiceUnit


@dataclass
class FileSummary:
    file_path: Path
    language: str
    summary_markdown: str


@dataclass
class ServiceSummary:
    service: ServiceUnit
    file_summaries: List[FileSummary] = field(default_factory=list)
    service_summary_markdown: str = ""


@dataclass
class SystemSummary:
    root_path: Path
    provider: str
    model: str
    services: List[ServiceSummary] = field(default_factory=list)
    executive_summary_markdown: str = ""
    risks_markdown: str = ""
    hard_questions_markdown: str = ""


MapResult = Dict[str, ServiceSummary]

