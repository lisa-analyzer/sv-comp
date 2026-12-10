# Standard library imports
import os
import json
from pathlib import Path
from typing import List, Optional

# Load vendored packages
from vendor.package_loader import load_packages
load_packages()

# Third-party imports
import yaml
import rich
import typer

# Project-local imports
from cli.models.config import Config
from cli.utils.util import json_serializer
from cli.models.task_definition.fields.property import Property
from cli.models.task_definition.task_definition import TaskDefinition
from cli.tools.tool import Tool, current

# CLI setup
cli = typer.Typer()
config = Config.get()


@cli.command()
def harvest(
    only: Optional[Path] = typer.Option(
        None, "--only",
        help="File with the tasks to keep, one per line: the name or the path of the .yml file "
             "(lines starting with # are skipped). Without it, all tasks are kept."
    )
):
    """
        Harvests the task definitions (.yml files) of the language of the tool, with the properties that it
        supports, and saves them in tasks.json, in the folder of the tool in the output directory
    """

    config.validate()
    tool = current()

    rich.print(f"[yellow]Harvesting the {tool.language} task definitions from SV-COMP benchmark directory...[/yellow]")

    definitions = fetch_tasks(tool)
    if only is not None:
        definitions = __keep_only(definitions, only)
    __save_tasks(tool, definitions)


def __keep_only(definitions: list[TaskDefinition], only: Path) -> list[TaskDefinition]:
    """
        Keeps the tasks listed in the given file, by the name or the path of their .yml file.
        A listed task that is not found is reported.
    """
    wanted = [line.strip() for line in only.read_text().splitlines()
              if line.strip() and not line.strip().startswith("#")]
    names = {Path(entry).name for entry in wanted}
    kept = [d for d in definitions if d.file_name in names]
    missing = names - {d.file_name for d in kept}
    for name in sorted(missing):
        rich.print(f"[red]Task not found:[/red] {name}")
    rich.print(f"[yellow]Kept {len(kept)} of {len(definitions)} tasks from[/yellow] [italic]{only}[/italic].")
    return kept

def fetch_tasks(tool: Tool, benchmark_dir_path_from_cli: Optional[Path] = None) -> list[TaskDefinition]:
    """
        Main function to harvest task definitions: those of the language of the tool, with only the properties
        that it supports (tasks with none of them are skipped). Left as public for other commands to use
    """
    raw_task_files = __harvest_tasks(tool, benchmark_dir_path_from_cli)
    definitions = __construct_task_definition(tool, raw_task_files)

    return [d for d in definitions if d.properties]


def tasks_file(tool: Tool) -> Path:
    """
        The tasks.json file of the given tool, in its folder in the output directory
    """

    return config.tool_dir(tool.name) / "tasks.json"


def get_tasks(tool: Tool) -> list[TaskDefinition]:
    """
        Returns the tasks of the given tool that have been harvested and saved in tasks.json
    """

    path = tasks_file(tool)
    if not path.is_file():
        rich.print(f"[bold red]No tasks for {tool.name}[/bold red] ({path} not found): run "
                   "[bold]harvest[/bold] first!")
        raise typer.Exit(code=1)
    with path.open(encoding="utf-8") as f:
        raw_tasks = json.load(f)

    return [TaskDefinition(**t) for t in raw_tasks]


def __harvest_tasks(tool: Tool, benchmark_dir_path_from_cli: Optional[Path] = None) -> list[str]:
    paths_to_definition_files: list[str] = []

    if benchmark_dir_path_from_cli:
        config.path_to_sv_comp_benchmark_dir = benchmark_dir_path_from_cli

    for root, dirs, files in os.walk(config.path_to_sv_comp_benchmark_dir / tool.language):
        for file in files:
            if file.endswith(".yml"):
                paths_to_definition_files.append(os.path.join(root, file))

    return paths_to_definition_files


def __construct_task_definition(tool: Tool, paths_to_definition_files: list[str]) -> list[TaskDefinition]:
    definitions: List[TaskDefinition] = []

    for path_str in paths_to_definition_files:
        path = Path(path_str)

        try:
            with path.open() as stream:
                task_data = yaml.safe_load(stream)
        except yaml.YAMLError as e:
            rich.print(f"[bold red]Error parsing YAML file:[/bold red] {path}\n{e}")
            continue
        except FileNotFoundError:
            rich.print(f"[bold red]File not found:[/bold red] {path}")
            continue

        input_files = ""
        # a single input file may be given as a string, instead of a list
        task_inputs = task_data["input_files"]
        if isinstance(task_inputs, str):
            task_inputs = [task_inputs]
        for file in __filter_out_subdirs(task_inputs):
            input_file = (
                config.path_to_sv_comp_benchmark_dir
                / tool.language
                / path.parent
                / file
            )
            input_files = input_files + str(input_file) + " "

        properties = [
            Property(
                property_file=prop["property_file"],
                expected_verdict=prop["expected_verdict"]
            )
            for prop in task_data.get("properties", [])
            if Path(prop["property_file"]).stem in tool.properties
        ]

        definitions.append(TaskDefinition(
            file_name=path.name,
            path_to_definition=path,
            input_file=input_files,
            properties=properties
        ))

    return definitions


def __save_tasks(tool: Tool, definitions: list[TaskDefinition]) -> None:

    path = tasks_file(tool)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(definitions, indent=4, default=json_serializer))

    rich.print(f"[green]{len(definitions)} task definitions saved to[/green] [italic]{path}[/italic].")
    rich.print("Proceed to [bold magenta]analyse[/bold magenta] command.")


def __filter_out_subdirs(paths) -> list[Path]:
    """
    Given a list of Path objects, remove any that are subdirectories of another.
    """

    paths = sorted(map(Path, paths), key=lambda p: len(p.parts))

    result = []
    for p in paths:
        if not any(p.is_relative_to(r) for r in result):
            result.append(p)
    return result
