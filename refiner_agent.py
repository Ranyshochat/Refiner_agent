import argparse
import sys
from pathlib import Path
from typing import Optional

# Load .env from project root so OPENAI_API_KEY / ANTHROPIC_API_KEY can live in a file (gitignored)
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from core.fs_scanner import scan_path
from core.llm_client import LLMConfig, LLMClient
from analysis.mapper import MapStage
from analysis.reducer import ReduceStage
from reporting.markdown_reporter import MarkdownReporter
from logging_utils.progress import log_info, log_stage, log_error


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="refiner_agent",
        description=(
            "LLM-powered architectural analyzer that scans codebases and produces an "
            "executive system analysis report for R&D leadership."
        ),
    )
    parser.add_argument(
        "path",
        type=str,
        help="Path to a file or directory to analyze.",
    )
    parser.add_argument(
        "--provider",
        type=str,
        choices=["openai", "anthropic"],
        help=(
            "LLM provider to use. Optional – defaults to environment configuration "
            "(REFINER_PROVIDER or inferred from available API keys)."
        ),
    )
    parser.add_argument(
        "--model",
        type=str,
        help=(
            "Model name to use. Optional – defaults to REFINER_MODEL or a "
            "provider-specific safe default."
        ),
    )
    parser.add_argument(
        "--max-files",
        type=int,
        default=None,
        help=(
            "Optional upper bound on number of files to analyze, "
            "useful for very large repositories."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Scan and log what would be analyzed without calling the LLM.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)

    root_path = Path(args.path).expanduser().resolve()
    if not root_path.exists():
        log_error(f"Path does not exist: {root_path}")
        return 1

    log_stage("Initializing LLM configuration")
    try:
        llm_config = LLMConfig.from_env(
            provider_override=args.provider,
            model_override=args.model,
        )
    except Exception as exc:  # noqa: BLE001
        log_error(f"Failed to configure LLM client: {exc}")
        return 1

    log_stage(f"Scanning path: {root_path}")
    services = scan_path(root_path, max_files=args.max_files)
    if not services:
        log_error("No analyzable code or configuration files found.")
        return 1

    if args.dry_run:
        log_info("Dry-run mode enabled. Listing discovered services and files:")
        for service in services:
            log_info(f"- Service: {service.name} ({service.root_path})")
            for f in service.code_files:
                log_info(f"  - CODE: {f.relative_to(root_path)}")
            for f in service.config_files:
                log_info(f"  - CONFIG: {f.relative_to(root_path)}")
        return 0

    client = LLMClient(config=llm_config)

    log_stage("MAP: Per-file and per-service analysis")
    mapper = MapStage(client=client)
    map_result = mapper.run(services, repo_root=root_path)

    log_stage("REDUCE: Aggregating into system-level executive report")
    reducer = ReduceStage(client=client)
    aggregated = reducer.run(map_result)

    reporter = MarkdownReporter()
    log_stage("REPORT: Writing brief and full reports")
    reporter.write_report(
        report_path=Path("system_analysis_report_brief.md"),
        aggregated=aggregated,
        brief=True,
    )
    reporter.write_report(
        report_path=Path("system_analysis_report.md"),
        aggregated=aggregated,
        brief=False,
    )
    log_info("Reports written: system_analysis_report_brief.md, system_analysis_report.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

