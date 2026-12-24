from pathlib import Path
from tempfile import TemporaryDirectory

import typer

from incident_agent.app.simulator import simulate
from incident_agent.config import Settings
from incident_agent.connectors.fixtures import Fixture
from incident_agent.connectors.local import Local
from incident_agent.core.llm import Gemini
from incident_agent.core.store import save
from incident_agent.graph.build import investigate

app = typer.Typer(no_args_is_help=True)


@app.callback()
def root():
    """Read-only incident investigation."""


@app.command()
def demo(output: Path = Path("outputs"), live: bool = False, healthy: bool = False):
    """Run a disposable SQLite pipeline. Use --live for Gemini tool planning."""
    with TemporaryDirectory() as directory:
        path = Path(directory) / "platform.sqlite"
        signal = simulate(path, healthy)
        run(signal, Local(path), output, live)


@app.command("investigate")
def inspect_case(case: str, output: Path = Path("outputs"), live: bool = False):
    """Investigate a numbered snapshot in scenarios/."""
    try:
        source = Fixture.load(case)
    except ValueError:
        raise typer.BadParameter("Invalid or unavailable scenario") from None
    run(source.signal, source, output, live)


def run(signal, source, output, live):
    settings = Settings(IA_LLM="gemini" if live else "mock")
    if live and not settings.GEMINI_API_KEY:
        raise typer.BadParameter("Set GEMINI_API_KEY for --live")
    planner = Gemini(settings) if live else None
    try:
        report = investigate(signal, source, settings, planner)
    finally:
        if planner:
            planner.close()
    typer.echo(save(report, output))
    if live and any("fallback" in t for t in report.trace):
        raise typer.Exit(2)


@app.command()
def dashboard(output: Path = Path("outputs/dashboard.html"), reports: Path | None = None):
    """Export fixture replays, optionally substituting saved reports from ID/report.json."""
    from incident_agent.core.models import Diagnosis
    from incident_agent.reporting.dashboard import export

    results = {}
    for path in sorted(Path("scenarios").glob("[0-9]*.json")):
        case = path.stem
        source = Fixture.load(case)
        saved = reports / case / "report.json" if reports else None
        if saved and saved.is_file():
            report = Diagnosis.model_validate_json(saved.read_text(encoding="utf-8"))
            if report.signal != source.signal:
                raise typer.BadParameter("Saved report belongs to a different incident")
        else:
            report = investigate(source.signal, source, Settings(IA_LLM="mock"))
        results[case] = report
    if not results:
        raise typer.BadParameter("Run from the repository root containing scenarios/")
    export(results, output)
    typer.echo(str(output))
