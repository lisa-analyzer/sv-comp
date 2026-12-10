# Standard library imports
import subprocess
import sys

# Load vendored packages
from vendor.package_loader import load_packages
load_packages()

# Third-party imports
import rich
import typer

# Project-local imports
from cli.tools.tool import current

# CLI setup
cli = typer.Typer()


@cli.command()
def version():
    """
        Shows the version of the tool in use
    """

    tool = current()
    command = tool.version_command()
    if command is None or not tool.is_installed():
        print(f"{tool.name}: no version available in this build", file=sys.stderr)
        raise typer.Exit(code=1)

    try:
        result = subprocess.run(command, check=True, capture_output=True, text=True)
        # the last part of the first line, after a colon if there is one (e.g. "JLiSA version: 0.1")
        line = result.stdout.strip().splitlines()[0]
        rich.print(f"[green]v{line.split(':')[-1].strip()}[/green]")
    except Exception as e:
        print(f"An unexpected error occurred: {e}", file=sys.stderr)
        raise typer.Exit(code=1)
