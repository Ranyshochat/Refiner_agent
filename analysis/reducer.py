from __future__ import annotations

from pathlib import Path

from core.llm_client import LLMClient
from .models import MapResult, ServiceSummary, SystemSummary
from .prompts import build_system_aggregation_prompt


class ReduceStage:
    """
    Stage 2 (Reduce): aggregate service summaries into a system-level report.
    """

    def __init__(self, client: LLMClient) -> None:
        self._client = client

    def run(self, map_result: MapResult) -> SystemSummary:
        if not map_result:
            raise ValueError("Map result is empty; nothing to aggregate.")

        # All services should share the same root structure; pick the first as reference.
        first: ServiceSummary = next(iter(map_result.values()))
        system_root = first.service.root_path.parents[0]

        prompt = build_system_aggregation_prompt(
            system_root=system_root,
            service_summaries=map_result.values(),
        )
        full_report_md = self._client.complete(prompt, max_tokens=4096)

        # For now, store the entire aggregated markdown in executive_summary_markdown,
        # since the report already contains all required sections.
        system = SystemSummary(
            root_path=system_root,
            provider=self._client.config.provider,
            model=self._client.config.model,
            services=list(map_result.values()),
            executive_summary_markdown=full_report_md,
        )
        return system

