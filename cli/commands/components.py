# Load vendored packages
from vendor.package_loader import load_packages
load_packages()

# Third-party imports
import typer

# Project-local imports
from cli.tools.tool import OPERATIONS, current

# CLI setup
cli = typer.Typer()


@cli.command()
def components():
    """
        Lists the operations of the tool included in this build, one per line: check, validate-violation and
        validate-correctness, among those that the tool supports
    """

    tool = current()
    if tool.is_installed():
        for operation in OPERATIONS:
            if tool.supports(operation):
                print(operation)
