# Standard library imports
import json
import dataclasses
from pathlib import Path
from typing import Optional
from dataclasses import dataclass

# Load vendored packages
from vendor.package_loader import load_packages
load_packages()

# Third-party imports
import typer
import rich
from rich.markup import escape

# Project-local imports
from cli.utils.util import json_serializer, resource_path


@dataclass
class Config:
    """
        Data model for the application's configuration settings: where the SV-COMP benchmarks are, and where the
        results go. Each tool has a folder of its own in the output directory (see tool_dir)
    """

    path_to_sv_comp_benchmark_dir: Optional[Path] = None
    path_to_output_dir: Optional[Path] = None

    @classmethod
    def get(cls) -> 'Config':
        """
            Loads configuration from a JSON file. Returns a new Config instance with the loaded settings
        """

        config_file = resource_path("config.json")

        if not config_file.exists():
            return cls()

        config_dict = json.loads(config_file.read_text())
        bench_dir = config_dict.get('path_to_sv_comp_benchmark_dir')
        out_dir = config_dict.get('path_to_output_dir')

        return cls(
            path_to_sv_comp_benchmark_dir=Path(bench_dir) if bench_dir else None,
            path_to_output_dir=Path(out_dir) if out_dir else None,
        )

    def tool_dir(self, tool_name: str) -> Path:
        """
            The folder of the results of the given tool, in the output directory
        """

        if self.path_to_output_dir is None:
            rich.print("[bold red]No output directory configured.[/bold red] Run [bold]setup[/bold] first!")
            raise typer.Exit(code=1)
        return self.path_to_output_dir / tool_name

    def is_empty(self) -> bool:
        """
            A utility method to check if the configuration is empty
        """

        return self.path_to_sv_comp_benchmark_dir is None and self.path_to_output_dir is None

    def save(self):
        config_file: Path = Path.cwd() / "config.json"
        config_file.write_text(json.dumps(dataclasses.asdict(self), indent=4, default=json_serializer))
        rich.print(f"[bold green]Saved configuration to:[/bold green] [cyan]{escape(str(config_file))}[/cyan]")

    def validate(self) -> None:
        """
            A utility method to validate the configuration.
            As most of the CLI commands require this check-up, therefore, packed into a single referenceable method
        """

        if self.is_empty():
            rich.print("Configuration is empty. Run [bold]setup[/bold] first!")
            raise typer.Exit(code=1)
