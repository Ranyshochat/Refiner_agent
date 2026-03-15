"""
Analysis package for refiner_agent.

Core ideas:
- MapStage produces structured summaries per file and per service.
- ReduceStage aggregates those into a system-level summary.

Additional expert agents (e.g., security, performance, data modeling)
can be added as separate modules that either decorate MapStage/ReduceStage
or plug into a higher-level orchestrator without changing the CLI.
"""

