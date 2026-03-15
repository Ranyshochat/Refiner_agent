from __future__ import annotations

from collections import Counter
from datetime import datetime
from pathlib import Path

from analysis.models import ServiceSummary, SystemSummary


class MarkdownReporter:
    def write_report(
        self,
        report_path: Path,
        aggregated: SystemSummary,
        brief: bool = False,
    ) -> None:
        timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")

        lines: list[str] = []
        lines.append("# System Architecture Analysis Report")
        lines.append("")
        lines.append(f"- **Generated at**: {timestamp}")
        lines.append(f"- **Analyzed root path**: `{aggregated.root_path}`")
        lines.append(f"- **LLM provider**: `{aggregated.provider}`")
        lines.append(f"- **Model**: `{aggregated.model}`")
        if brief:
            lines.append("- **Mode**: Brief (executive summary only)")
        lines.append("")
        lines.append("## Executive Summary")
        lines.append("")
        if aggregated.executive_summary_markdown:
            lines.append(aggregated.executive_summary_markdown)
        else:
            lines.append("_No executive summary available from analysis._")
        lines.append("")

        if brief:
            report_path.write_text("\n".join(lines), encoding="utf-8")
            return

        lines.append("## Table of Contents")
        lines.append("")
        lines.append("- [Executive Summary](#executive-summary)")
        lines.append("- [Per-Service Findings](#per-service-findings)")
        lines.append("- [Director’s Risks & Red Flags](#directors-risks--red-flags)")
        lines.append("- [The Interviewer’s Toolkit – Hard Questions](#the-interviewers-toolkit--hard-questions)")
        lines.append("")

        # Per-service details (disambiguate duplicate service names by parent path)
        lines.append("## Per-Service Findings")
        lines.append("")
        if not aggregated.services:
            lines.append("_No services were detected for this analysis._")
        else:
            name_counts = Counter(s.service.name for s in aggregated.services)
            for service_summary in aggregated.services:
                self._append_service_section(lines, service_summary, name_counts)
        lines.append("")

        # Risks and hard questions – may already be present in the executive summary,
        # but we keep dedicated sections for easier navigation.
        lines.append("## Director’s Risks & Red Flags")
        lines.append("")
        if aggregated.risks_markdown:
            lines.append(aggregated.risks_markdown)
        else:
            lines.append(
                "_See risk analysis embedded in the Executive Summary and per-service sections above._"
            )
        lines.append("")

        lines.append("## The Interviewer’s Toolkit – Hard Questions")
        lines.append("")
        if aggregated.hard_questions_markdown:
            lines.append(aggregated.hard_questions_markdown)
        else:
            lines.append(
                "_See the hard questions proposed in the consolidated system-level analysis above._"
            )
        lines.append("")

        report_path.write_text("\n".join(lines), encoding="utf-8")

    def _append_service_section(
        self,
        lines: list[str],
        service_summary: ServiceSummary,
        name_counts: Counter[str] | None = None,
    ) -> None:
        svc = service_summary.service
        if name_counts and name_counts[svc.name] > 1:
            display_name = f"{svc.name} ({svc.root_path.parent.name})"
        else:
            display_name = svc.name
        lines.append(f"### Service: `{display_name}`")
        lines.append("")
        lines.append(f"- **Root path**: `{svc.root_path}`")
        if svc.code_files:
            lines.append(
                f"- **Code files** ({len(svc.code_files)}): "
                + ", ".join(f"`{p.name}`" for p in svc.code_files[:10])
                + (" ..." if len(svc.code_files) > 10 else "")
            )
        if svc.config_files:
            lines.append(
                f"- **Config files** ({len(svc.config_files)}): "
                + ", ".join(f"`{p.name}`" for p in svc.config_files[:10])
                + (" ..." if len(svc.config_files) > 10 else "")
            )
        lines.append("")

        if service_summary.service_summary_markdown:
            lines.append(service_summary.service_summary_markdown)
        else:
            lines.append("_No high-level summary available for this service._")
        lines.append("")

