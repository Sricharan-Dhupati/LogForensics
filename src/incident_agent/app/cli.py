from pathlib import Path
from tempfile import TemporaryDirectory

import typer

from incident_agent.app.simulator import simulate
from incident_agent.config import Settings
from incident_agent.connectors.local import Local
from incident_agent.core.llm import Gemini
from incident_agent.graph.build import investigate
from incident_agent.reporting.render import markdown

app = typer.Typer(no_args_is_help=True)


@app.callback()
def root():
    """Read-only incident investigation."""


@app.command()
def demo(output: Path = Path("outputs"), live: bool = False, healthy: bool = False):
    """Run a disposable SQLite pipeline. Use --live for Gemini tool planning."""
    settings = Settings(IA_LLM="gemini" if live else "mock")
    if live and not settings.GEMINI_API_KEY:
        raise typer.BadParameter("Set GEMINI_API_KEY for --live")
    planner = Gemini(settings) if live else None
    try:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "platform.sqlite"
            signal = simulate(path, healthy)
            report = investigate(signal, Local(path), settings, planner)
    finally:
        if planner:
            planner.close()
    output.mkdir(parents=True, exist_ok=True)
    summary = markdown(report)
    (output / "report.json").write_text(report.model_dump_json(indent=2), encoding="utf-8")
    (output / "report.md").write_text(summary, encoding="utf-8")
    typer.echo(summary)
    if live and any("fallback" in t for t in report.trace):
        raise typer.Exit(2)
