# Standard library imports
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Load vendored packages
from vendor.package_loader import load_packages

load_packages()

# Third-party imports
import yaml

# Project-local imports
from cli.utils.util import resource_path

# The folder with the definitions of the tools, one YAML file for each (<name>.yml), in the project folder or in
# the bundle of an executable
TOOLS_DIR = "tools"

# The operations a tool can support, each with a section of its own in its definition
CHECK = "check"
VALIDATE_VIOLATION = "validate-violation"
VALIDATE_CORRECTNESS = "validate-correctness"
OPERATIONS = (CHECK, VALIDATE_VIOLATION, VALIDATE_CORRECTNESS)

# The placeholders of the command templates, and what they are replaced with:
# - java: the java executable (in JAVA_HOME, if set, otherwise the one in the PATH)
# - home: the folder of the tool (see Tool.home)
# - inputs: the input files and directories of the task, one argument each (must be an argument of its own)
# - property: the name of the property (the name of its property file, without extension)
# - property_file: the property file
# - output_dir: the folder where the tool writes its results (check)
# - log_level: the level of the logs of the tool (check: INFO in check, ERROR in analyse)
# - z3: the z3 executable (check)
# - time_limit: the time limit of the run, in seconds
# - max_memory: the maximum memory of the run, in GB
# - debug: set (to an empty argument, that is removed) when the tool should write its debug files (analyse)
# - witness: the witness to validate (validate-violation, validate-correctness)
PLACEHOLDERS = ("java", "home", "inputs", "property", "property_file", "output_dir", "log_level", "z3",
                "time_limit", "max_memory", "debug", "witness")
PLACEHOLDER = re.compile(r"\{(\w+)\}")

# The prefix of the line with the result of a validation, among the output of the validator
RESULT_PREFIX = "[RESULT]"
# The prefix of the line with the reason of the result of a validation
REASON_PREFIX = "[REASON]"


class ToolError(Exception):
    """
    A wrong definition of a tool, or a command that cannot be built from it
    """


@dataclass
class Operation:
    """
    An operation of a tool (see OPERATIONS): the command that runs it, as a template (see expand), the
    environment variables to set (also templates), and, for check, where the tool writes its witnesses and the
    time limit to use when none is given
    """

    command: list
    env: dict[str, str] = field(default_factory=dict)
    violation_witness: str | None = None
    correctness_witness: str | None = None
    time_limit: int | None = None


@dataclass
class Tool:
    """
    A tool that the launcher runs, as defined by its YAML file (see tools/README.md)
    """

    name: str
    language: str
    home: str
    properties: list[str]
    operations: dict[str, Operation]
    version: list | None = None
    build: dict = field(default_factory=dict)
    # the folder of the tool, when it is not the one of the definition (see home_dir)
    home_override: Path | None = None

    def supports(self, operation: str) -> bool:
        return operation in self.operations

    def operation(self, operation: str) -> Operation:
        if operation not in self.operations:
            raise ToolError(f"{self.name} does not support {operation}")
        return self.operations[operation]

    def home_dir(self) -> Path:
        """
        The folder of the tool: the one given with home_override, otherwise its home relative to the working
        directory if it exists there, otherwise relative to the project folder or to the bundle of the executable
        """
        if self.home_override is not None:
            return self.home_override.absolute()
        if Path(self.home).is_dir():
            return Path(self.home).absolute()
        return resource_path(self.home)

    def is_installed(self) -> bool:
        return self.home_dir().is_dir()

    def command(self, operation: str, **values) -> tuple[list[str], dict[str, str]]:
        """
        The command (its arguments, and the environment to run it with) of the given operation, with the given
        values of the placeholders (those that are None are unset)
        """
        op = self.operation(operation)
        values = {**self.__fixed_values(), **values}
        argv = expand(op.command, values)
        env = {**os.environ, **{k: expand_string(v, values) for k, v in op.env.items()}}
        return argv, env

    def version_command(self) -> list[str] | None:
        return expand(self.version, self.__fixed_values()) if self.version else None

    def __fixed_values(self) -> dict:
        java = os.path.join(os.environ["JAVA_HOME"], "bin", "java") if "JAVA_HOME" in os.environ else "java"
        return {"java": java, "home": str(self.home_dir())}


def expand(template: list, values: dict) -> list[str]:
    """
    The arguments of a command template, where each item is either an argument or a group of arguments (a list).
    Placeholders ({name}, see PLACEHOLDERS) are replaced by their values; {inputs} must be an argument of its own,
    and is replaced by one argument for each input. A group with a placeholder that is unset (None) is dropped,
    while an unset placeholder outside of groups is an error. Arguments that are empty after the replacement
    are removed.
    """
    args = []
    for item in template:
        if isinstance(item, list):
            if any(values.get(name) is None for arg in item for name in PLACEHOLDER.findall(str(arg))):
                continue
            args += [a for arg in item for a in __expand_argument(str(arg), values)]
        else:
            args += __expand_argument(str(item), values)
    return [arg for arg in args if arg != ""]


def expand_string(template: str, values: dict) -> str:
    """
    A string template (e.g. the path of a witness), with its placeholders replaced by their values
    """
    def replace(match):
        name = match.group(1)
        value = values.get(name)
        if value is None:
            raise ToolError(f"{{{name}}} is not set")
        if isinstance(value, (list, tuple)):
            raise ToolError(f"{{{name}}} must be an argument of its own")
        return str(value)

    return PLACEHOLDER.sub(replace, template)


def __expand_argument(arg: str, values: dict) -> list[str]:
    if arg == "{inputs}":
        inputs = values.get("inputs")
        if inputs is None:
            raise ToolError("{inputs} is not set")
        return [str(i) for i in inputs]
    return [expand_string(arg, values)]


def __check_placeholders(name: str, where: str, template) -> None:
    items = template if isinstance(template, list) else [template]
    for item in items:
        if isinstance(item, list):
            __check_placeholders(name, where, item)
            continue
        for placeholder in PLACEHOLDER.findall(str(item)):
            if placeholder not in PLACEHOLDERS:
                raise ToolError(f"{name}: unknown placeholder {{{placeholder}}} in {where}")


def __operation(name: str, key: str, data) -> Operation:
    if not isinstance(data, dict) or not isinstance(data.get("command"), list):
        raise ToolError(f"{name}: {key} must have a command (a list of arguments)")
    op = Operation(
        command=data["command"],
        env={str(k): str(v) for k, v in (data.get("env") or {}).items()},
        violation_witness=data.get("violation_witness"),
        correctness_witness=data.get("correctness_witness"),
        time_limit=data.get("time_limit"),
    )
    __check_placeholders(name, f"{key}.command", op.command)
    for env_key, value in op.env.items():
        __check_placeholders(name, f"{key}.env.{env_key}", value)
    for witness in (op.violation_witness, op.correctness_witness):
        if witness:
            __check_placeholders(name, f"{key} witness", witness)
    return op


def load(path: Path) -> Tool:
    """
    Loads the tool defined in the given YAML file
    """
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    name = data.get("name", path.stem)
    for key in ("language", "home", "properties"):
        if not data.get(key):
            raise ToolError(f"{name}: {key} is required")
    unknown = set(data) - {"name", "language", "home", "properties", "version", "build", *OPERATIONS}
    if unknown:
        raise ToolError(f"{name}: unknown sections {', '.join(sorted(unknown))}")
    operations = {key: __operation(name, key, data[key]) for key in OPERATIONS if data.get(key)}
    if data.get("version"):
        __check_placeholders(name, "version", data["version"])
    return Tool(
        name=name,
        language=str(data["language"]),
        home=str(data["home"]),
        properties=[str(p) for p in data["properties"]],
        operations=operations,
        version=data.get("version"),
        build=data.get("build") or {},
    )


def available() -> dict[str, Path]:
    """
    The tools that are defined, by name: the YAML files in the folder of the tools
    """
    folder = resource_path(TOOLS_DIR)
    if not folder.is_dir():
        return {}
    return {p.stem: p for p in sorted(folder.glob("*.yml"))}


# the tool selected on the command line (see select)
__current: Tool | None = None


def select(argv: list[str]) -> list[str]:
    """
    Selects the tool from the command line: the name of the executable, if it is the name of a tool (e.g. jlisa),
    otherwise the first argument, if it is the name of a tool (e.g. `svlisa jlisa check ...`). Returns the
    arguments that follow.
    """
    global __current
    tools = available()
    executable = Path(argv[0]).stem
    if executable in tools:
        __current = load(tools[executable])
        return argv[1:]
    if len(argv) > 1 and argv[1] in tools:
        __current = load(tools[argv[1]])
        return argv[2:]
    return argv[1:]


def current() -> Tool:
    """
    The tool selected on the command line
    """
    if __current is None:
        names = ", ".join(available()) or "none"
        raise ToolError(f"no tool given: the first argument must be the name of a tool (available: {names})")
    return __current


def selected() -> Tool | None:
    return __current
