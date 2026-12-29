from pathlib import Path
from tempfile import TemporaryDirectory

import typer

from incident_agent.app.simulator import simulate
from incident_agent.config import Settings
from incident_agent.connectors.fixtures import Fixture
from incident_agent.connectors.local import Local
from incident_agent.core.llm import Gemini
from incident_agent.core.store import save
from incident_agent.graph.build import PlannerUnavailable, investigate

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
def inspect_case(
    case: str, output: Path = Path("outputs"), live: bool = False, review_root: Path | None = None
):
    """Investigate a numbered snapshot in scenarios/."""
    try:
        source = Fixture.load(case)
    except ValueError:
        raise typer.BadParameter("Invalid or unavailable scenario") from None
    report = run(source.signal, source, output, live)
    if review_root is not None:
        from incident_agent.review.workflow import review as start_review

        try:
            package = start_review(case, review_root, initial=report)
        except ValueError as exc:
            raise typer.BadParameter("Use a new review root for a new investigation.") from exc
        typer.echo(f"Review v{package.version} {package.status}")


def run(signal, source, output, live):
    settings = Settings(IA_LLM="gemini" if live else "mock")
    if live and not settings.GEMINI_API_KEY:
        raise typer.BadParameter("Set GEMINI_API_KEY for --live")
    planner = Gemini(settings) if live else None
    try:
        report = investigate(signal, source, settings, planner)
    except PlannerUnavailable as exc:
        raise typer.BadParameter(str(exc)) from None
    finally:
        if planner:
            planner.close()
    typer.echo(save(report, output))
    if live and any("fallback" in t for t in report.trace):
        raise typer.Exit(2)
    return report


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


def display_review(case, root, action=None, version=0, option=1, comment=""):
    from incident_agent.review.workflow import Decision, review

    try:
        choice = (
            Decision(action=action, version=version, option=option, comment=comment)
            if action
            else None
        )
        package = review(case, root, choice)
    except ValueError as exc:
        raise typer.BadParameter("Invalid scenario, decision, version or feedback") from exc
    path = root / case / f"v{package.version}" / "approval.md"
    typer.echo(path.read_text(encoding="utf-8"))
    typer.echo(str(path))


@app.command()
def review(case: str, root: Path = Path("outputs/reviews")):
    """Create or resume a review by case number or demo."""
    display_review(case, root)


@app.command()
def decide(
    case: str,
    action: str,
    version: int = typer.Option(...),
    option: int = 1,
    comment: str = "",
    root: Path = Path("outputs/reviews"),
):
    """Record approve, reject or revise. No deployment actions."""
    display_review(case, root, action, version, option, comment)


@app.command()
def desk(port: int = 8765, root: Path = Path("outputs/reviews")):
    """Launch a local, single-user review desk."""
    from incident_agent.review.server import serve

    serve(root, port)
