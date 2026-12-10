# Standard library imports
from pathlib import Path
import shutil
import sys

# Load vendored packages
from vendor.package_loader import load_packages

load_packages()

# Third-party imports
import rich
import typer

# Project-local imports
from cli.tools.runs import WITNESS_OF_VERDICT, check_command, read_report, run, witness_path
from cli.tools.tool import CHECK, ToolError, current
from cli.utils.util import bundled_z3

# CLI setup
cli = typer.Typer()

# The folder where the tool writes its results, in the working directory, where BenchExec collects the result files
OUTPUT_DIR = "outputs"
# The witness, in the working directory, where the validators of SV-COMP read it
WITNESS_FILE = "witness.yml"
# The maximum memory of the tool, in GB, when not given
MAX_MEMORY = 10


@cli.command()
def check(
        inputs: list[str] = typer.Argument(
            ...,
            help="The input files and directories of the task"),
        property: str = typer.Option(
            ...,
            "-p",
            "--property",
            help="The property file of the property to check (its name, without extension, must be one of the "
                 "properties of the tool)"),
        z3: str | None = typer.Option(
            None,
            "--z3",
            help="Path to the z3 executable that the tool uses (by default, the one shipped with the archive, if "
                 "any, otherwise the one in the PATH)"),
        time_limit: int | None = typer.Option(
            None,
            "--time-limit",
            help="Time limit of the tool, in seconds, that it uses to end in time (by default, the one of the tool, "
                 "if any)"),
        max_memory: int = typer.Option(
            MAX_MEMORY,
            "--max-memory",
            help="Maximum memory of the tool, in GB")):
    """
    Check the input files against a property; the last line of the output is the verdict (TRUE, FALSE or UNKNOWN)
    """

    tool = current()
    if not tool.supports(CHECK) or not tool.is_installed():
        print(f"{tool.name}: check is not supported by this build", file=sys.stderr)
        __print_verdict("UNKNOWN")
        raise typer.Exit(code=1)

    property_name = Path(property).stem
    if not Path(property).is_file():
        rich.print(f"[bold red]Property file not found:[/bold red] {property}")
        __print_verdict("UNKNOWN")
        raise typer.Exit(code=1)
    if property_name not in tool.properties:
        rich.print(f"[bold red]Property not supported by {tool.name}:[/bold red] {property_name}")
        __print_verdict("UNKNOWN")
        raise typer.Exit(code=1)
    for path in inputs:
        if not Path(path).exists():
            rich.print(f"[bold red]Input file not found:[/bold red] '{path}'")
            raise typer.Exit(code=1)

    output_dir = Path.cwd() / OUTPUT_DIR
    shutil.rmtree(output_dir, ignore_errors=True)
    output_dir.mkdir(parents=True)
    Path(WITNESS_FILE).unlink(missing_ok=True)

    # the paths are passed as they were given, since the tool may write them in its witnesses
    argv, env = check_command(tool, inputs, property_name, property, output_dir, "INFO", z3 or bundled_z3(),
                              time_limit or tool.operation(CHECK).time_limit, max_memory, False)
    verdict = __run(tool.name, argv, env, output_dir)
    __keep_witness(tool, output_dir, property_name, verdict)
    __print_verdict(verdict)


def __run(name: str, argv: list[str], env: dict[str, str], output_dir: Path) -> str:
    # the tool writes to the stdout and stderr of the launcher, so that whoever captures them also sees its output:
    # what the launcher printed so far is flushed first, to keep the order
    sys.stdout.flush()
    sys.stderr.flush()
    try:
        code, _ = run(argv, env)
    except OSError as e:
        rich.print(f"[bold red]{name} cannot run:[/bold red] {e}")
        return "UNKNOWN"
    if code != 0:
        rich.print(f"[bold red]{name} failed with exit code {code}[/bold red]")
        return "UNKNOWN"
    try:
        return read_report(output_dir).verdict()
    except (OSError, ValueError, TypeError) as e:
        rich.print(f"[bold red]{name} wrote no valid report:[/bold red] {e}")
        return "UNKNOWN"


def __keep_witness(tool, output_dir: Path, property_name: str, verdict: str):
    """
    The witness that goes with the verdict (a violation witness with FALSE, a correctness witness with TRUE) is
    moved to the working directory, if the tool wrote it; the other witnesses are removed.
    """
    for kind in ("violation", "correctness"):
        witness = witness_path(tool, kind, output_dir, property_name)
        if witness is None or not witness.is_file():
            continue
        if WITNESS_OF_VERDICT.get(verdict) == kind:
            shutil.move(witness, WITNESS_FILE)
        else:
            witness.unlink()


def __print_verdict(verdict: str):
    match verdict:
        case "TRUE":
            rich.print("[bold green]TRUE[/bold green]")
        case "FALSE":
            rich.print("[bold red]FALSE[/bold red]")
        case _:
            rich.print("[bold orange3]UNKNOWN[/bold orange3]")
