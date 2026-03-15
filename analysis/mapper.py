from __future__ import annotations

from pathlib import Path
from typing import Iterable, List

from core.fs_scanner import ServiceUnit
from core.llm_client import LLMClient
from logging_utils.progress import log_info
from .models import FileSummary, MapResult, ServiceSummary
from .prompts import build_file_analysis_prompt, build_service_analysis_prompt


MAX_FILE_BYTES = 64 * 1024  # basic cap per file for prompts


def _read_text_safely(path: Path) -> str:
    try:
        raw = path.read_bytes()
    except OSError:
        return "<unreadable file>"

    if len(raw) > MAX_FILE_BYTES:
        head = raw[: MAX_FILE_BYTES // 2].decode(errors="replace")
        tail = raw[-MAX_FILE_BYTES // 2 :].decode(errors="replace")
        return (
            head
            + "\n\n...\n\n# [Content truncated for analysis]\n\n...\n\n"
            + tail
        )

    return raw.decode(errors="replace")


class MapStage:
    """
    Stage 1 (Map): per-file summaries, then per-service synthesis.
    """

    def __init__(self, client: LLMClient) -> None:
        self._client = client

    def run(self, services: Iterable[ServiceUnit], repo_root: Path) -> MapResult:
        services = list(services)
        file_summaries_by_service: dict[str, List[FileSummary]] = {}

        # Per-file analysis
        total_files = sum(len(s.code_files) + len(s.config_files) for s in services)
        index = 0
        for service in services:
            for path in list(service.code_files) + list(service.config_files):
                index += 1
                rel = path.relative_to(repo_root)
                log_info(f"Analyzing file {index}/{total_files}: {rel}")

                snippet = _read_text_safely(path)
                language = path.suffix.lstrip(".") or "text"
                prompt = build_file_analysis_prompt(
                    file_path=path,
                    language=language,
                    relative_path=rel,
                    content_snippet=snippet,
                )
                summary_md = self._client.complete(prompt)

                fs = FileSummary(
                    file_path=path,
                    language=language,
                    summary_markdown=summary_md,
                )
                file_summaries_by_service.setdefault(service.id, []).append(fs)

        # Per-service synthesis
        result: MapResult = {}
        for service in services:
            file_summaries = file_summaries_by_service.get(service.id, [])
            if not file_summaries:
                continue

            log_info(f"Synthesizing service-level summary for {service.name}")
            prompt = build_service_analysis_prompt(
                service=service,
                file_summaries=file_summaries,
            )
            service_summary_md = self._client.complete(prompt)

            result[service.id] = ServiceSummary(
                service=service,
                file_summaries=file_summaries,
                service_summary_markdown=service_summary_md,
            )

        return result

