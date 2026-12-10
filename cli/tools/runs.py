# Standard library imports
import json
import os
import signal
import subprocess
from pathlib import Path

# Project-local imports
from cli.models.lisa_report.lisa_report import LisaReport
from cli.tools.tool import (CHECK, REASON_PREFIX, RESULT_PREFIX, VALIDATE_CORRECTNESS, VALIDATE_VIOLATION, Tool,
                            expand_string)

# The kinds of witnesses, with the operation validating them and the result of a validation that confirms them (as
# for SV-COMP validators, the result is about the property: a violation witness is confirmed by FALSE)
VIOLATION = "violation"
CORRECTNESS = "correctness"
VALIDATIONS = {VIOLATION: (VALIDATE_VIOLATION, "FALSE"), CORRECTNESS: (VALIDATE_CORRECTNESS, "TRUE")}
# The kind of witness that goes with each verdict of check
WITNESS_OF_VERDICT = {"FALSE": VIOLATION, "TRUE": CORRECTNESS}

# The result of a validation that could not run, or whose validator printed no result
UNKNOWN = "UNKNOWN"


def run(argv: list[str], env: dict[str, str] | None = None, timeout: float | None = None,
        capture: bool = False) -> tuple[int | None, str]:
    """
    Runs a command in a process group of its own, killing the whole group after the timeout (in seconds). Returns
    its exit code (None after a timeout) and, with capture, its standard output.
    """
    proc = subprocess.Popen(argv, env=env, preexec_fn=os.setsid, stdout=subprocess.PIPE if capture else None,
                            text=True)
    try:
        out, _ = proc.communicate(timeout=timeout)
        return proc.returncode, out or ""
    except subprocess.TimeoutExpired:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        out, _ = proc.communicate()
        return None, out or ""


def check_command(tool: Tool, inputs: list[str], property_name: str, property_file: str, output_dir: Path,
                  log_level: str, z3: str | None, time_limit: int | None, max_memory: int | None, debug: bool,
                  extra_args: list[str] = ()) -> tuple[list[str], dict[str, str]]:
    """
    The command checking the given property of a task with the given tool, writing its results to output_dir,
    followed by the extra arguments
    """
    argv, env = tool.command(
        CHECK, inputs=inputs, property=property_name, property_file=property_file, output_dir=str(output_dir),
        log_level=log_level, z3=z3, time_limit=time_limit, max_memory=max_memory, debug="" if debug else None)
    return argv + list(extra_args), env


def read_report(output_dir: Path) -> LisaReport:
    """
    The report that a check wrote to the given folder. Raises OSError or ValueError if there is none, or it is
    not complete.
    """
    with open(output_dir / "report.json", encoding="utf-8") as f:
        return LisaReport(**json.load(f))


def witness_path(tool: Tool, kind: str, output_dir: Path, property_name: str) -> Path | None:
    """
    Where the check of the given tool writes its witness of the given kind (VIOLATION or CORRECTNESS), when its
    results go to output_dir, or None if it writes none
    """
    check = tool.operation(CHECK)
    template = check.violation_witness if kind == VIOLATION else check.correctness_witness
    if not template:
        return None
    return Path(expand_string(template, {"output_dir": str(output_dir), "property": property_name}))


def validate(tool: Tool, kind: str, witness: str, property_file: str, inputs: list[str],
             timeout: float | None = None, max_memory: int | None = None) -> tuple[str, str, str]:
    """
    Validates a witness of the given kind with the given tool, returning the result of the validation (TRUE, FALSE,
    UNKNOWN, or ERROR followed by why, as for SV-COMP validators), its reason (or ""), and the output of the
    validator
    """
    operation, _ = VALIDATIONS[kind]
    argv, env = tool.command(operation, witness=witness, property=Path(property_file).stem,
                             property_file=property_file, inputs=inputs, time_limit=timeout, max_memory=max_memory)
    try:
        code, output = run(argv, env, timeout, capture=True)
    except OSError as e:
        return UNKNOWN, f"the validator cannot run: {e}", ""
    if code is None:
        return UNKNOWN, f"timeout after {timeout} s", output
    return last_value(output, RESULT_PREFIX) or UNKNOWN, last_value(output, REASON_PREFIX) or "", output


def last_value(output: str, prefix: str) -> str | None:
    """
    The rest of the last line of the output that starts with the given prefix, or None if there is none
    """
    values = [line.strip()[len(prefix):].strip() for line in output.splitlines() if line.strip().startswith(prefix)]
    return values[-1] if values else None


def is_confirmed(kind: str, result: str) -> bool:
    """
    Whether the result of the validation of a witness of the given kind confirms it
    """
    return result == VALIDATIONS[kind][1]
