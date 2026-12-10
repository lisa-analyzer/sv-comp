# Standard library imports
import csv
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from typing import Annotated, Optional

# Load vendored packages
from vendor.package_loader import load_packages

load_packages()

# Third-party imports
import rich
import typer

# Project-local imports
from cli.commands.harvest import fetch_tasks, get_tasks
from cli.models.config import Config
from cli.models.task_definition.task_definition import TaskDefinition
from cli.tools.runs import (VALIDATIONS, WITNESS_OF_VERDICT, check_command, is_confirmed, read_report, run,
                            validate, witness_path)
from cli.tools.tool import CHECK, Tool, current

# CLI setup
cli = typer.Typer()
config = Config.get()

# The folder of the results of the runs, in the folder of the tool: results/<task>/<property>
RESULTS_DIR = "results"
# The runs that timed out, one per line (<task>/<property>), in the folder of the tool
TIMED_OUT_FILE = "timed_out.txt"
# The results of the validations of the witnesses, in the folder of the tool
VALIDATIONS_FILE = "witness-validation.csv"
# The file, next to each witness, with the result of its validation (first line) and its reason
VALIDATION_FILE = "validation.txt"


def run_name(task: TaskDefinition, property_name: str) -> str:
    """
    The name of the run checking the given property of the task, that is, the folder of its results in the results
    of the tool: <task>/<property> (e.g. "Main.yml/valid-assert"), as each property of a task is checked by a run
    of its own, as in SV-COMP
    """
    return f"{task.file_name}/{property_name}"


class Run:
    """
    The check of a property of a task
    """

    def __init__(self, task: TaskDefinition, property_name: str, results: Path):
        self.task = task
        self.property_name = property_name
        self.property_file = task.property_file(property_name)
        self.name = run_name(task, property_name)
        self.output_dir = results / task.file_name / property_name


@cli.command()
def analyse(
    benchdir: Annotated[
        Optional[Path],
        typer.Option("--benchdir", "-b", help="Path to the SV-COMP benchmark directory (the tasks are harvested "
                                              "from it, instead of being read from tasks.json)"),
    ] = None,
    outdir: Annotated[
        Optional[Path],
        typer.Option("--outdir", "-o", help="Path to the output directory (the results go to the folder of the "
                                            "tool in it)"),
    ] = None,
    timeout: Annotated[
        int,
        typer.Option("--timeout", "-t", help="Timeout for each analysis in seconds, also given to the tool as its "
                                             "time limit"),
    ] = 300,  # 5 minutes
    max_memory: Annotated[
        int,
        typer.Option("--max-memory", "-m", help="Maximum memory for each analysis in GB"),
    ] = 10,  # 10 GB
    parallelism: Annotated[
        int,
        typer.Option("--parallelism", "-p", help="Number of parallel analyses to run"),
    ] = 1,
    validate_witnesses: Annotated[
        bool,
        typer.Option("--validate-witnesses", help="After the analyses, validate every witness written by the tool "
                                                  "(if the tool supports their validation)"),
    ] = False,
    z3: Annotated[
        Optional[str],
        typer.Option("--z3", help="Path to the z3 executable that the tool uses (by default, the one in the PATH)"),
    ] = None,
    tool_args: Annotated[
        Optional[list[str]],
        typer.Option("--tool-arg", "-X", help="An argument added to the command of the tool (can be repeated)"),
    ] = None,
):
    """
    Checks each property of each harvested task with the tool, one run for each
    """
    tool = current()
    if not tool.supports(CHECK):
        rich.print(f"[bold red]{tool.name} does not support check[/bold red]")
        raise typer.Exit(code=1)
    if outdir is not None:
        config.path_to_output_dir = outdir
    tasks = fetch_tasks(tool, benchdir) if benchdir is not None else get_tasks(tool)

    tool_dir = config.tool_dir(tool.name)
    results = tool_dir / RESULTS_DIR
    shutil.rmtree(results, ignore_errors=True)
    (tool_dir / TIMED_OUT_FILE).unlink(missing_ok=True)

    # one run for each property of each task, as in SV-COMP
    runs = [Run(task, name, results) for task in tasks for name in task.property_names()]
    start_time = time.time()
    timed_out = []
    lock = Lock()

    def perform(index: int, r: Run):
        try:
            r.output_dir.mkdir(parents=True, exist_ok=True)
            argv, env = check_command(tool, r.task.inputs(), r.property_name, r.property_file, r.output_dir,
                                      "ERROR", z3, timeout, max_memory, True, tool_args or [])
            rich.print(f"Running command {index}/{len(runs)}: [bold blue]{' '.join(argv)}[/bold blue]")
            code, _ = run(argv, env, timeout)
        except Exception as e:
            print(f"An unexpected error occurred: {e}", file=sys.stderr)
            code = -1
        elapsed = time.strftime("%H:%M:%S", time.gmtime(time.time() - start_time))
        if code is None:
            with lock:
                timed_out.append(r.name)
            rich.print(f"[yellow]Command {index} timed out. Elapsed time: {elapsed}[/yellow]")
        elif code != 0:
            rich.print(f"[red]Command {index} failed with exit code {code}. Elapsed time: {elapsed}[/red]")
        else:
            rich.print(f"[green]Command {index} successful. Elapsed time: {elapsed}[/green]")

    with ThreadPoolExecutor(max_workers=parallelism) as executor:
        for i, r in enumerate(runs, start=1):
            executor.submit(perform, i, r)

    if timed_out:
        rich.print("[red]The following runs timed out:[/red]")
        with open(tool_dir / TIMED_OUT_FILE, "w") as f:
            for t in timed_out:
                rich.print(f"[red]- {t}[/red]")
                f.write(f"{t}\n")

    if validate_witnesses:
        __validate_witnesses(tool, runs, set(timed_out), timeout, parallelism)


def __validate_witnesses(tool: Tool, runs: list[Run], timed_out: set[str], timeout: int, parallelism: int):
    """
    Validates the witnesses that the tool wrote with its verdicts (a violation witness with FALSE, a correctness
    witness with TRUE), if the tool supports their validation. Writes the result of each validation and its reason
    to validation.txt next to the witness (read by the statistics), and all of them to witness-validation.csv in
    the folder of the tool.
    """
    jobs = []
    for r in runs:
        if r.name in timed_out:
            continue
        try:
            verdict = read_report(r.output_dir).verdict()
        except (OSError, ValueError, TypeError):
            continue
        kind = WITNESS_OF_VERDICT.get(verdict)
        if kind is None or not tool.supports(VALIDATIONS[kind][0]):
            continue
        witness = witness_path(tool, kind, r.output_dir, r.property_name)
        if witness is not None and witness.is_file():
            jobs.append((r, kind, witness))

    rich.print(f"Validating {len(jobs)} witnesses with {tool.name}")

    def perform(job):
        r, kind, witness = job
        start = time.time()
        result, reason, _ = validate(tool, kind, str(witness.absolute()), r.property_file, r.task.inputs(), timeout)
        (witness.parent / VALIDATION_FILE).write_text(f"{result}\n{reason}\n")
        return r.task.file_name, r.property_name, kind, result, reason, round(time.time() - start, 1)

    with ThreadPoolExecutor(max_workers=parallelism) as executor:
        results = list(executor.map(perform, jobs))

    with open(config.tool_dir(tool.name) / VALIDATIONS_FILE, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Test case", "Property", "Witness", "Result", "Reason", "Seconds"])
        writer.writerows(results)

    confirmed = sum(is_confirmed(kind, result) for _, _, kind, result, _, _ in results)
    rich.print(f"Witnesses: {len(results)} validated, {confirmed} confirmed")


def read_validation(witness: Path) -> str:
    """
    The result of the validation of the given witness (first line of validation.txt next to it), or "" if the
    witness was not validated.
    """
    validation = witness.parent / VALIDATION_FILE
    if not validation.is_file():
        return ""
    with open(validation, encoding="utf-8") as f:
        return f.readline().strip()
