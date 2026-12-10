# Standard library imports
import json
import os
from collections import Counter
from pathlib import Path

# Load vendored packages
from vendor.package_loader import load_packages

load_packages()

# Third-party imports
import pandas
import rich
import typer
from pandas import DataFrame
from rich.text import Text

# Project-local imports
from cli.commands.analyse import RESULTS_DIR, TIMED_OUT_FILE, read_validation, run_name
from cli.commands.harvest import get_tasks
from cli.models.config import Config
from cli.models.lisa_report.lisa_report import LisaReport
from cli.models.task_definition.task_definition import TaskDefinition
from cli.tools.runs import CORRECTNESS, VIOLATION, WITNESS_OF_VERDICT, is_confirmed, read_report, witness_path
from cli.tools.tool import CHECK, Tool, current

# CLI setup
cli = typer.Typer()
config = Config.get()

REFUTED_WARNING = "the tool refuted all its warnings"
POSSIBLE_WARNING = "the tool produced POSSIBLE warnings, and no DEFINITE one"
DEFINITE_WARNING = "the tool produced DEFINITE warnings"
NO_WARNINGS = "the tool produced no warnings"

# The column of the results with the reasons why warnings stayed possible, when the verdict is UNKNOWN
POSSIBLE_COLUMN = "Possible because"
COLUMNS = ["Test case", "Virdict", "Score", "Due to", "Num Bottom", "Num Open Calls", "Witness", "Witness validation",
           POSSIBLE_COLUMN]

# The files with the errors of the frontend and of the analysis that LiSA frontends write with their debug files, and
# the verdict of the runs with them
ERROR_FILES = {
    "frontend.csv": "UNKNOWN (parsing)",
    "frontend-noparsing.csv": "UNKNOWN (frontend)",
    "analysis.csv": "UNKNOWN (analysis)",
}
# The tables of the errors, from each error file
ERROR_TABLES = {"frontend.csv": "parsing.csv", "frontend-noparsing.csv": "frontend.csv", "analysis.csv": "analysis.csv"}

# The kinds of witnesses, with how the summary names them and the verdict they go with
WITNESS_KINDS = ((VIOLATION, "Violation witnesses", "FALSE"), (CORRECTNESS, "Correctness witnesses", "TRUE"))


@cli.command()
def statistics():
    """
    Computes statistics on the results of analyse
    """
    tool = current()
    tool_dir = config.tool_dir(tool.name)
    results = tool_dir / RESULTS_DIR
    tasks = get_tasks(tool)

    timed_out = set()
    if (tool_dir / TIMED_OUT_FILE).is_file():
        timed_out = {line.strip() for line in (tool_dir / TIMED_OUT_FILE).read_text().splitlines() if line.strip()}

    rows = []
    error_tables = {}
    error_counters = Counter()
    bottoms = []
    opens = []
    for task in tasks:
        for name in task.property_names():
            run = run_name(task, name)
            output_dir = results / task.file_name / name
            label = f"{task.file_name}|{name}|{task.expected(name)}"
            if run in timed_out:
                rows.append(__row(label, "TIMEOUT", 0))
                continue
            if not output_dir.is_dir():
                continue

            errors = [file for file in ERROR_FILES if (output_dir / file).is_file()]
            if errors:
                # the first error, in the order of the phases (frontend, then analysis)
                rows.append(__row(label, ERROR_FILES[errors[0]], 0))
                error_tables[errors[0]] = __add_errors(output_dir / errors[0], error_tables.get(errors[0]), run)
                error_counters[errors[0]] += 1
                continue

            try:
                report = read_report(output_dir)
            except (OSError, ValueError, TypeError) as e:
                # the tool did not produce a complete report (e.g., it was killed while writing it), without
                # recording an error
                rich.print(f"[red]No valid report for {run}: {e}[/red]")
                rows.append(__row(label, "UNKNOWN (no report)", 0))
                error_counters["analysis.csv"] += 1
                continue
            rows.append(__score(tool, task, name, label, report, output_dir))
            bottoms += [(run, n.describe()) for n in report.get_bottom_notices()]
            opens += [(run, n.describe()) for n in report.get_open_call_notices()]

    scores = DataFrame(rows, columns=COLUMNS)
    __save_output_csvs(tool_dir, error_tables, scores, bottoms, opens)
    __save_summary(tool, tool_dir, tasks, scores, error_counters, len(timed_out))


def __row(label: str, verdict: str, score: int, **values) -> list:
    row = {"Test case": label, "Virdict": verdict, "Score": score, **values}
    return [row.get(column, "") for column in COLUMNS]


def __score(tool: Tool, task: TaskDefinition, name: str, label: str, report: LisaReport, output_dir: Path) -> list:
    expected = task.expected(name)
    verdict = report.verdict()
    if expected:
        score = {"TRUE": 2, "FALSE": -16}.get(verdict, 0)
    elif expected is False:
        score = {"TRUE": -32, "FALSE": 1}.get(verdict, 0)
    else:
        score = 0
    if not report.warnings:
        due_to = NO_WARNINGS
    elif report.has_definite_warning():
        due_to = DEFINITE_WARNING
    elif verdict == "TRUE":
        due_to = REFUTED_WARNING
    else:
        due_to = POSSIBLE_WARNING

    # the witness that goes with the verdict, and the result of its validation (by analyse --validate-witnesses)
    kind = WITNESS_OF_VERDICT.get(verdict)
    witness = witness_path(tool, kind, output_dir, name) if kind else None
    written = witness is not None and witness.is_file()
    return __row(
        label, verdict, score,
        **{
            "Due to": f"{name} expected {str(expected).upper()}, and {due_to}",
            "Num Bottom": report.count_bottom_notices(),
            "Num Open Calls": report.count_open_call_notices(),
            "Witness": "yes" if written else "",
            "Witness validation": read_validation(witness) if written else "",
            # why the verification left warnings possible, for UNKNOWN verdicts only
            POSSIBLE_COLUMN: __format_reasons(report.count_possible_reasons()) if verdict == "UNKNOWN" else "",
        })


def __add_errors(file: Path, table, run: str):
    errors = pandas.read_csv(file, sep=";")[["Message", "Type"]].groupby(["Message"]).count()
    errors["Test_cases"] = run + "\n"
    if table is None:
        return errors
    merge = pandas.merge(table, errors, left_index=True, right_index=True, how="outer")
    merge["Test_cases_x"] = merge["Test_cases_x"].fillna("")
    merge["Test_cases_y"] = merge["Test_cases_y"].fillna("")
    merge = merge.fillna(0)
    merge["Type"] = merge["Type_x"] + merge["Type_y"]
    merge["Test_cases"] = merge["Test_cases_x"].astype(str) + merge["Test_cases_y"].astype(str)
    return merge[["Type", "Test_cases"]]


def __format_reasons(reasons) -> str:
    """
    The reasons why warnings stayed possible, with how many warnings each, as "reason: N; reason: M" (the
    format that __possible_reasons_lines reads back).
    """
    return "; ".join(f"{reason}: {count}" for reason, count in sorted(reasons.items(), key=lambda r: (-r[1], r[0])))


def __possible_reasons_lines(scores: DataFrame) -> list[str]:
    """
    The lines of the summary with the reasons why the verification left warnings possible, over the UNKNOWN
    results: for each reason, how many results and warnings it affects.
    """
    results = Counter()
    warnings = Counter()
    for cell in scores[POSSIBLE_COLUMN].fillna(""):
        for entry in filter(None, cell.split("; ")):
            reason, _, count = entry.rpartition(": ")
            results[reason] += 1
            warnings[reason] += int(count)
    if not results:
        return []
    lines = [
        f"{reason}: [bold blue]{results[reason]}[/bold blue] results, [bold blue]{warnings[reason]}[/bold blue] warnings"
        for reason in sorted(results, key=lambda r: (-results[r], r))
    ]
    lines[-1] += "\n"
    return ["[italic]Why warnings stayed possible (UNKNOWN results)[/italic]", *lines]


def __save_output_csvs(tool_dir: Path, error_tables: dict, scores: DataFrame, bottoms: list, opens: list):
    for file, table in error_tables.items():
        table.sort_values("Type", ascending=False).to_csv(tool_dir / ERROR_TABLES[file], index=True)

    scores = scores.reset_index(drop=True)
    scores["No."] = scores["Test case"].factorize()[0] + 1
    scores.set_index("No.", inplace=True)
    scores.to_csv(tool_dir / "svcomp.csv")

    DataFrame(bottoms, columns=["Test case", "Notice"]).to_csv(tool_dir / "bottoms.csv")
    DataFrame(opens, columns=["Test case", "Notice"]).to_csv(tool_dir / "opens.csv")


def __save_summary(tool: Tool, tool_dir: Path, tasks: list[TaskDefinition], scores: DataFrame,
                   error_counters: Counter, timeouts: int):
    # the number of tasks with each property
    counts = {name: sum(1 for t in tasks if t.expected(name) is not None) for name in tool.properties}
    counts = {name: n for name, n in counts.items() if n > 0}
    properties = scores["Test case"].str.split("|").str[1]
    score_of = {name: scores.loc[properties == name, "Score"].sum() for name in counts}

    def results(rows) -> str:
        values = scores.loc[rows, "Score"]
        return (f"[bold green]{(values > 0).sum()} passed[/bold green] / "
                f"[bold yellow]{(values == 0).sum()} inconclusive[/bold yellow] / "
                f"[bold red]{(values < 0).sum()} failed[/bold red]")

    # as in SV-COMP, each property weighs as much as the others, relative to its number of tasks
    total = sum(counts.values())
    normalized = round(sum(score_of[name] / n for name, n in counts.items()) * total / len(counts)) if counts else 0

    lines = [
        f"Test files: [bold blue]{len(tasks)}[/bold blue]",
        *[f"Test files with {name} task: [bold blue]{n}[/bold blue]" for name, n in counts.items()],
        f"Total tasks: [bold blue]{total}[/bold blue]\n",
        "[italic]Results[/italic]",
        f"Overall: {results(properties.notna())}",
        *[f"{name}: {results(properties == name)}" for name in counts],
        "",
        "[italic]Scores[/italic]",
        f"Absolute: [bold green]{scores['Score'].sum()}[/bold green]",
        f"Normalized: [bold green]{normalized}[/bold green]",
        *[f"{name}: [bold blue]{score_of[name]}[/bold blue]" for name in counts],
        "",
    ]

    # the witnesses of each property, and the correct results of that property with the verdict they go with
    check = tool.operation(CHECK)
    for kind, title, verdict in WITNESS_KINDS:
        if not (check.violation_witness if kind == VIOLATION else check.correctness_witness):
            continue
        lines.append(f"[italic]{title}[/italic]")
        for name in counts:
            rows = scores.loc[properties == name]
            written = (rows["Virdict"] == verdict) & (rows["Witness"] == "yes")
            correct = (rows["Virdict"] == verdict) & rows["Test case"].str.endswith(f"|{verdict.capitalize()}")
            validations = rows["Witness validation"].fillna("")
            checked = written & (validations != "")
            confirmed = written & validations.map(lambda result: is_confirmed(kind, result))
            note = (f"[bold blue]{int(confirmed.sum())}[/bold blue] confirmed by validation" if checked.any()
                    else "not validated")
            lines.append(f"{name}: [bold blue]{int(written.sum())}[/bold blue] written ({note}), "
                         f"[bold blue]{int((written & correct).sum())}[/bold blue] of {int(correct.sum())} correct "
                         f"{verdict} results with a witness")
        lines[-1] += "\n"

    lines += [
        *__possible_reasons_lines(scores),
        "[red bold]Errors[/red bold] (check corresponding .csv files)",
        f"Parsing: [bold red]{error_counters['frontend.csv']}[/bold red]",
        f"Frontend: [bold red]{error_counters['frontend-noparsing.csv']}[/bold red]",
        f"Analysis: [bold red]{error_counters['analysis.csv']}[/bold red]",
        f"Timeouts: [bold red]{timeouts}[/bold red]",
        f"Number of suspicious bottom states computed: [bold red]{int(scores['Num Bottom'].replace('', 0).sum())}[/bold red]",
        f"Number of open calls produced: [bold red]{int(scores['Num Open Calls'].replace('', 0).sum())}[/bold red]",
    ]

    for line in lines:
        rich.print(line)
    with open(tool_dir / "summary.txt", "w") as f:
        for line in lines:
            f.write(Text.from_markup(line).plain + "\n")
