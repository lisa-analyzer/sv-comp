# Tools

Each tool that the launcher runs is defined by one YAML file in this folder, `<name>.yml`. The name selects the tool:

- `python main.py <name> <command> ...` when running from the sources;
- `./<name> <command> ...` for the executable built by `./build.sh --tool <name> --tool-dir <path>`, which is named after the tool.

Any LiSA-based tool fits, whatever its language: the launcher only runs the commands of its file, and reads the report the tool writes in LiSA's format.

## Operations

A tool supports up to three operations, each with a section of its own. All of them are optional, and the commands needing an operation that the tool does not have report it as unsupported.

| Section | Runs | Contract |
|---|---|---|
| `check` | one task against one property | writes `report.json` (LiSA's format) to `{output_dir}`, with only the warnings of that property; exits with 0. An unsupported property must be an error (non-zero exit) |
| `validate-violation` | one violation witness of a task against one property | prints `[RESULT] <result>` as its last such line: `FALSE` (witness confirmed), `TRUE` (rejected), `UNKNOWN`, or `ERROR` followed by why; optionally `[REASON] <why>` |
| `validate-correctness` | one correctness witness of a task against one property | as above, with `TRUE` confirming the witness |

The verdict of `check` comes from the warnings of the report alone: FALSE if one is confirmed, TRUE if there are none or all of them are refuted, UNKNOWN otherwise (and when the tool fails).

The launcher commands use them as follows:

| Command | Needs |
|---|---|
| `check` (one run, as in SV-COMP) | `check` |
| `validate-violation`, `validate-correctness` (one run, as SV-COMP validators) | the section with the same name |
| `analyse` (one `check` for each property of each harvested task) | `check`; with `--validate-witnesses`, the validations of the witnesses written |
| `harvest`, `statistics`, `components`, `version`, `compare` | nothing |

## Fields

```yaml
name: jlisa                    # the name of the tool (by default, the name of the file)
language: java                 # the folder of its tasks in sv-benchmarks
home: jlisa-0.1                # the folder of the tool, relative to the archive ({home})
properties: [valid-assert, no-runtime-exception]   # the names of the property files it supports, without .prp

version: ["{java}", -cp, "{home}/lib/*", it.unive.jlisa.Main, -v]   # optional: prints "<anything>: <version>"

check:
  command: [...]               # the command, as a template (see below)
  env: {VAR: "value"}          # optional: environment variables to set (templates as well)
  violation_witness: "{output_dir}/witness/{property}/witness.yml"   # optional: where the tool writes it
  correctness_witness: ...     # optional, as above
  time_limit: 600              # optional: the time limit when none is given to `check`

validate-violation:
  command: [...]
validate-correctness:
  command: [...]

build:                         # used by build.sh only
  run: [./gradlew, ...]        # the build command, run in the folder given with --tool-dir
  distribution: build/distributions/*.zip   # the zip it produces, which contains the folder {home}
```

`check` moves the witness that goes with its verdict (a violation witness with FALSE, a correctness witness with TRUE) to `witness.yml` in the working directory, where SV-COMP validators read it.

## Command templates

A command is a list whose items are either arguments or groups of arguments (nested lists). Placeholders are replaced by their values:

| Placeholder | Value |
|---|---|
| `{java}` | the java executable (in `JAVA_HOME`, if set, otherwise from the `PATH`) |
| `{home}` | the folder of the tool (see `home`, or the `--home` option of the launcher) |
| `{inputs}` | the inputs of the task, one argument each: it must be an argument of its own |
| `{property}` | the name of the property (e.g. `valid-assert`) |
| `{property_file}` | the property file |
| `{output_dir}` | where `check` writes its results |
| `{log_level}` | the level of the logs: `INFO` in `check`, `ERROR` in `analyse` |
| `{z3}` | the z3 executable (`check`: the one in the archive, or `--z3`; `analyse`: only with `--z3`) |
| `{time_limit}` | the time limit, in seconds |
| `{max_memory}` | the maximum memory, in GB |
| `{debug}` | set (to nothing) when the tool should write its debug files, in `analyse` |
| `{witness}` | the witness to validate |

A group is dropped when one of its placeholders is unset, e.g. `[--z3, "{z3}"]` without a z3 executable, or `[-d, -e, "{debug}"]` outside of `analyse`. An unset placeholder outside of groups is an error. Arguments that are empty after the replacement are removed.

## Results

`harvest` writes the tasks of the tool (those of its language, with only the properties it supports) to `<output>/<name>/tasks.json`, where `<output>` is the output directory of `config.json`. `analyse` writes the results of each run to `<output>/<name>/results/<task>/<property>/`, and `statistics` its tables and summary to `<output>/<name>/`. Besides `report.json`, `statistics` reads the debug files that LiSA frontends write with `-d -e` (`frontend.csv`, `frontend-noparsing.csv`, `analysis.csv`), when present.
