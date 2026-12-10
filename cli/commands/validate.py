# Standard library imports
import os
import sys
from pathlib import Path

# Load vendored packages
from vendor.package_loader import load_packages

load_packages()

# Third-party imports
import typer

# Project-local imports
from cli.tools.runs import CORRECTNESS, VALIDATIONS, VIOLATION, validate
from cli.tools.tool import current

# CLI setup
cli = typer.Typer()


def __validate(kind: str, witness: str, property: str, inputs: list[str]):
    """
    Validates a witness of the given kind, printing the result last, as SV-COMP validators do: TRUE, FALSE,
    UNKNOWN, or ERROR followed by why. The result is about the property: FALSE confirms a violation witness, TRUE a
    correctness witness.
    """
    tool = current()
    operation, _ = VALIDATIONS[kind]
    if not tool.supports(operation) or not tool.is_installed():
        print(f"{tool.name}: {operation} is not supported by this build", file=sys.stderr)
        print("UNKNOWN")
        raise typer.Exit(code=1)
    if not os.path.isfile(witness):
        print(f"witness file not found: {witness}", file=sys.stderr)
        raise typer.Exit(code=1)
    if not os.path.isfile(property):
        print(f"property file not found: {property}", file=sys.stderr)
        raise typer.Exit(code=1)

    # the paths of the task are passed as they were given, since the validator may compare them with the witness
    result, reason, output = validate(tool, kind, os.path.abspath(witness), property, inputs)
    # the output of the validator goes to stderr (in the log), before the result, which must be the last line
    print(output, end="", file=sys.stderr, flush=True)
    if reason:
        print(f"reason: {reason}", file=sys.stderr, flush=True)
    print(result)


@cli.command("validate-violation")
def validate_violation(
        witness: str = typer.Option(..., "-w", "--witness", help="The violation witness to validate"),
        property: str = typer.Option(..., "-p", "--property", help="The property file"),
        inputs: list[str] = typer.Argument(..., help="The input files and directories of the task")):
    """
    Validate a violation witness; the last line is FALSE (confirmed), TRUE (rejected), UNKNOWN or ERROR (...)
    """
    __validate(VIOLATION, witness, property, inputs)


@cli.command("validate-correctness")
def validate_correctness(
        witness: str = typer.Option(..., "-w", "--witness", help="The correctness witness to validate"),
        property: str = typer.Option(..., "-p", "--property", help="The property file"),
        inputs: list[str] = typer.Argument(..., help="The input files and directories of the task")):
    """
    Validate a correctness witness; the last line is TRUE (confirmed), FALSE (rejected), UNKNOWN or ERROR (...)
    """
    __validate(CORRECTNESS, witness, property, inputs)
