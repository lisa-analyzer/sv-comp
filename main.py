#!/usr/bin/python3
# Standard library imports
import sys
from pathlib import Path

# Load vendored packages
from vendor.package_loader import load_packages
load_packages()

# Third-party imports
import rich
import typer

# Project-local imports
from cli.tools.tool import ToolError, available, select, selected
from cli.utils.util import get_meta_info

# the tool is selected first, from the name of the executable or from the first argument (see select)
try:
    ARGS = select(sys.argv)
except ToolError as e:
    rich.print(f"[bold red]Wrong tool definition:[/bold red] {e}")
    sys.exit(1)
TOOL = selected()

# CLI setup
cli = typer.Typer(
    name=TOOL.name if TOOL else get_meta_info("project.name"),
    rich_markup_mode="rich",
    help=(f"This CLI tool runs [bold]{TOOL.name}[/bold] on [bold]SV-COMP benchmark suites[/bold].\n\n" if TOOL else
          "This CLI tool runs LiSA-based tools on [bold]SV-COMP benchmark suites[/bold]. The first argument is "
          f"the tool: {', '.join(available()) or 'none is defined'}.\n\n"),
    no_args_is_help=True,
    add_completion=False,
    epilog=(
        "\n[dim]Developed and maintained by the[/dim] "
        "[bold blue][link=https://unive-ssv.github.io]Software and System Verification (SSV)[/link][/bold blue] group\n"
        "@ Università Ca' Foscari Venezia, Italy"
    )
)

@cli.callback(invoke_without_command=True)
def main(
    version: bool = typer.Option(
        False, "--version", "-v", help="Show the version of the tool and exit"
    ),
    home: Path = typer.Option(
        None, "--home", help="The folder of the tool, e.g. a development build (by default, the one of its "
                             "definition, in the archive)"
    ),
):
    if home is not None and TOOL is not None:
        TOOL.home_override = home
    if version:
        from cli.commands.version import version as vs
        vs()
        raise typer.Exit()

from cli.commands.setup import cli as setup
from cli.commands.harvest import cli as harvest
from cli.commands.analyse import cli as analyse
from cli.commands.check import cli as check
from cli.commands.validate import cli as validate
from cli.commands.components import cli as components
from cli.commands.statistics import cli as statistics
from cli.commands.compare import cli as compare
from cli.commands.version import cli as version

cli.add_typer(setup)
cli.add_typer(harvest)
cli.add_typer(analyse)
cli.add_typer(check)
cli.add_typer(validate)
cli.add_typer(components)
cli.add_typer(statistics)
cli.add_typer(compare)
cli.add_typer(version)

if __name__ == "__main__":
    try:
        cli(args=ARGS, prog_name=TOOL.name if TOOL else None)
    except ToolError as e:
        rich.print(f"[bold red]Error:[/bold red] {e}")
        sys.exit(1)
