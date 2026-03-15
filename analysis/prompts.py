from __future__ import annotations

from pathlib import Path
from typing import Iterable

from core.fs_scanner import ServiceUnit
from .models import FileSummary, ServiceSummary


def build_file_analysis_prompt(
    file_path: Path,
    language: str,
    relative_path: Path,
    content_snippet: str,
) -> str:
    return f"""
You are an expert software architect advising a VP R&D.

Analyze the following single {language} file at relative path `{relative_path}`.
Focus on high-level behavior and architectural implications, NOT line-by-line commentary.

File content (may be truncated):
```{language}
{content_snippet}
```

Provide a concise markdown analysis with the following sections:

1. **Functionality (Business Logic)** – What is this file responsible for? What business or technical capability does it implement?
2. **Architecture & Flow** – How does this file fit into a larger system? What are the main components, data flows, and control flows?
3. **External Interactions** – Which external APIs, databases, queues, or network calls does it rely on or expose?
4. **Risks & Technical Debt** – Scalability concerns, tight coupling, fragile assumptions, or red flags you can infer from the structure and patterns.

Be concise but specific. Write for a Director/VP audience who understands architecture but not this particular codebase.
""".strip()


def build_service_analysis_prompt(
    service: ServiceUnit,
    file_summaries: Iterable[FileSummary],
) -> str:
    summaries_md = "\n\n".join(
        f"### File: `{fs.file_path.name}`\n\n{fs.summary_markdown}"
        for fs in file_summaries
    )
    return f"""
You are reviewing a logical *service* within a larger software system.

Service name: `{service.name}`
Service root: `{service.root_path}`

Below are per-file architectural summaries for files that belong to this service.

{summaries_md}

Synthesize a **service-level** markdown summary with these sections:

1. **Service Role & Responsibilities** – What does this service do for the business or platform?
2. **Internal Architecture & Data Flow** – Key components, layering, major flows between modules, and any noteworthy patterns. You MUST add a short Mermaid flowchart in a fenced code block (language mermaid) showing the main steps with arrows (e.g. A --> B --> C). Use simple node IDs without spaces so the diagram always renders. Immediately after the diagram, add a bullet list with one line per node: **NodeName**: brief description of what that node does or represents (so readers can interpret the arrows).
3. **External Interfaces & Dependencies** – Other services, databases, message brokers, external APIs, queues, or file systems touched by this service.
4. **Deployment Context** – Based on hints in the summaries (and filenames like Dockerfile, compose files), infer how this service is likely deployed (e.g., \"Python FastAPI microservice in Docker\", \"Node.js API in container\", \"Go binary in Kubernetes pod\").
5. **Service-Level Risks & Technical Debt** – Where this service may struggle under scale, evolution, or operational pressure. Mention observability, reliability, and coupling concerns where relevant.

Keep the tone executive but grounded in the evidence from the file summaries.
""".strip()


def build_system_aggregation_prompt(
    system_root: Path,
    service_summaries: Iterable[ServiceSummary],
) -> str:
    services_md = []
    for ss in service_summaries:
        services_md.append(
            f"## Service: `{ss.service.name}` ({ss.service.root_path})\n\n"
            f"{ss.service_summary_markdown or '*No service-level summary available.*'}"
        )
    services_block = "\n\n".join(services_md)

    return f"""
You are acting as a chief architect advisor for a VP R&D.

Project root: `{system_root}`

You are given high-level summaries for multiple services in this system:

{services_block}

Using this information, produce a **single consolidated markdown report** with these sections:

0. **Key takeaways** (required, first): Right at the top, write a short "Key takeaways" section with 3–5 bullet points: one sentence on what the system does, one on the main flow, the top 2–3 risks, and 2–3 must-ask questions for the team. This is for directors who need the gist in one screen. Then continue with the sections below.

1. **Executive Summary** – 3–6 paragraphs that describe:
   - What the overall system appears to do.
   - The main components/services and how they relate.
   - The dominant architectural style (e.g., microservices, modular monolith, batch jobs).
2. **Architecture Overview** – A more detailed walkthrough of:
   - Key services and their roles.
   - Core data flows and request paths.
   - Cross-cutting concerns (authentication, logging, observability, configuration).
   - **High-level flow diagram** (required): You MUST include a Mermaid flowchart in a fenced code block with language `mermaid`. Use flowchart LR or TD with simple node IDs (e.g. Build, Artifactory, Xray, Report) and arrows (-->). Show the main steps and components so a reader sees at a glance what happens and in what order. Right after the diagram, add a short bullet list: one line per node, e.g. **NodeName**: what it does (so the diagram is self-explanatory).
3. **Director’s Risks & Red Flags** – A prioritized list of risks and potential bottlenecks:
   - Scalability and performance concerns.
   - Reliability, failure modes, and operational risks.
   - Code and architecture-level technical debt that will slow future change.
4. **The Interviewer’s Toolkit – Hard Questions** – 3–5 tough, actionable questions a Director/VP should ask the engineering team about:
   - Scalability and capacity planning.
   - Resilience and incident handling.
   - Architecture decision rationale and trade-offs.
   - Testing, observability, and release practices.

Write in polished, executive-friendly markdown. Avoid repeating low-level details; instead, reason from them to system-level insights.
""".strip()

