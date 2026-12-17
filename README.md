### SV-COMP Helper CLI for LiSA

This repository contains a command-line interface (CLI) app, written in Python v3.13 and crafted to aid LiSA-based tools (such as JLiSA and PyLiSA) in competing in [SV-COMP](https://sv-comp.sosy-lab.org) — hence the name (abbreviated simply as `SVH`). To avoid cluttering the core implementation of LiSA and of its frontends with components meant solely for working with SV-COMP benchmarks, all such concerns are handled within this app.

## Table of Contents

- [Overview](#overview)
- [Tools](#tools)
- [Running a Benchmark](#running-a-benchmark)
- [Comparing Results](#comparing-results)
- [Installation and Setup](#installation-and-setup)
- [Development](#development)
- [Docker](#docker)
- [Build SV-COMP Executable](#build-sv-comp-executable)
- [Running the Executable](#running-the-executable)

#### Overview

The CLI app is built on the [Typer library](https://typer.tiangolo.com). Its first argument is the tool to run, and the second one the command:

```terminaloutput
> python main.py <tool> <command> [OPTIONS] [ARGS]...
```

The commands are:

| Command | What it does |
|---|---|
| `setup` | asks for the SV-COMP benchmark directory and the output directory, and saves them to `config.json` |
| `harvest` | collects the tasks of the language of the tool from the benchmarks, with the properties it supports, into `<output>/<tool>/tasks.json` (`--only <file>` keeps only the tasks listed in a file, one per line) |
| `analyse` | checks each property of each harvested task with the tool, one run for each, as in SV-COMP |
| `statistics` | computes the verdicts, scores and errors of the results of `analyse` |
| `compare` | compares two results tables of `statistics` |
| `check` | checks the given inputs against a property, as SV-COMP runs a verifier |
| `validate-violation`, `validate-correctness` | validates a witness, as SV-COMP runs a validator |
| `components` | lists the operations of the tool included in the build |
| `version` | prints the version of the tool |

`--home <folder>` (before the command) runs the tool from another folder, e.g. a development build (`./gradlew installDist` gives `build/install/<tool>` in the project of the tool).

#### Tools

Each tool is defined by a YAML file in [`tools/`](tools/README.md), which gives its language, the properties it supports, and the commands of the operations it supports (`check`, `validate-violation`, `validate-correctness`). Any LiSA-based tool fits, whatever the language its entry point is written in: the launcher only runs its commands, and reads the report the tool writes in LiSA's format. `tools/README.md` describes the format.

The verdict of a check is the same for every tool, since each run checks a single property: FALSE if the tool confirms one of its warnings, TRUE if it reports none or refutes all of them, UNKNOWN otherwise.

#### Running a Benchmark

```terminaloutput
> python main.py jlisa harvest
> python main.py jlisa analyse --parallelism 8 --validate-witnesses
> python main.py jlisa statistics
```

Everything goes to the folder of the tool in the output directory of `config.json` (`<output>/jlisa/` here):

- `tasks.json`, from `harvest`;
- `results/<task>/<property>/`, the results of each run of `analyse`: the report of the tool, its debug files, and its witnesses;
- `timed_out.txt`, the runs that timed out;
- `witness-validation.csv` (with `--validate-witnesses`), and `validation.txt` next to each witness: the result of the validation of each witness written by the tool with its verdict, if the tool supports it;
- `svcomp.csv`, `summary.txt`, and the tables of errors, bottom states and open calls, from `statistics`.

`analyse` runs the tool as `check` does in SV-COMP, plus its debug files. Its options set the timeout of each run (`--timeout`, also given to the tool as its time limit), its memory (`--max-memory`), the parallel runs (`--parallelism`), the z3 executable (`--z3`), and extra arguments for the tool (`--tool-arg <arg>`, repeatable). `--benchdir` and `--outdir` replace the folders of `config.json` (with `--benchdir`, the tasks are harvested instead of being read from `tasks.json`).

### Comparing Results

The CLI tool comes along with the `compare` command. It allows to diff two results tables produced by `statistics` command.
More precisely it uses `svcomp.csv` file that `statistics` command produce among others. 

For the example let's consider that there are two output folders of two separate analysis results, each containing its own `svcomp.csv`:

```terminaloutput
 ../svh/output-old/jlisa/svcomp.csv
 ../svh/output-new/jlisa/svcomp.csv
```

The user have a choice to just print out in the console the diff:
```shell
  python main.py jlisa compare -f ../svh/output-old/jlisa/svcomp.csv -s ../svh/output-new/jlisa/svcomp.csv
```

Or, additionally, by providing the `-o` argument, it is possible to save the comparison to a specified file, e.g:

```shell
  python main.py jlisa compare -f ../svh/output-old/jlisa/svcomp.csv -s ../svh/output-new/jlisa/svcomp.csv -o ../svh/comparison.csv
```

```terminaloutput
> python main.py jlisa compare --help

 Usage: main.py jlisa compare [OPTIONS]

 Compares two SV-COMP results tables (produced by command 'statistics') to find differences

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --first   -f      TEXT  Path to the first SV-COMP results table (produced by │
│                         command 'statistics')                                │
│ --second  -s      TEXT  Path to the second SV-COMP results table (produced   │
│                         by command 'statistics')                             │
│ --output  -o      TEXT  Path to the output file for the comparison results.  │
│                         If provided, the comparison is saved there;          │
│                         otherwise it is only printed to the console.         │
╰────────────────────────────────────────────────────────────────────────────╯
```

#### Installation and Setup

`SVH` aims to be self-sufficient, with the only system requirement being that `Python` is installed and available via the conventional `python` command. All dependencies are stored in its subfolder `/vendor`. On a new system (e.g., after an initial `git clone`), it is necessary to *vendor the packages* based on the `requirements.txt` and `pyproject.toml` specifications. 

For this reason, the only prerequisite is to execute the script as shown below: 

```bash
> cd ./sv-comp
> python ./vendor/vendorize.py

Installing packages to: .../sv-comp/vendor/lib/python3.13/site-packages
...
Vendoring complete.
```
Under `/vendor`, it populates `/lib/python3.13/site-packages`, where all the dependencies will be stored. Once vendoring is complete, you may proceed with `python main.py` and execute commands such as `setup` and `harvest`.

#### Development

If you plan to develop or extend the CLI's capabilities, please note how to import vendored packages into your newly created files.

```python
# Load vendored packages
from vendor.package_loader import load_packages
load_packages()

# Afterward, you may add third-party imports. E.g.:
import typer
```

#### Docker
The CLI tool comes equipped with a Docker image to run the process end-to-end.
The docker image expects:

- the tool to run (`TOOL`, by default `jlisa`), and the zip of its distribution (`DISTRIBUTION`, by default `jlisa-0.1.zip`), which contains its home folder (e.g. `jlisa-0.1/`). For JLiSA and PyLiSA, it is obtained by running `gradle distZip` on their project, in the directory `build/distributions`. Note that they must be compiled with Java 21 or higher.
- a zip file containing the root of the SV-COMP Benchmarks. This can be downloaded from [here](https://gitlab.com/sosy-lab/benchmarking/sv-benchmarks/-/archive/main/sv-benchmarks-main.zip). Unfortunately, this archive is **huge**, so it is better to remove all the benchmarks that are not in the subfolder of the language of the tool.

The Docker image can be run as follows
```bash
> docker volume create analysis_results
> docker build -t jlisa/svcomp .
> docker build --build-arg TOOL=pylisa --build-arg DISTRIBUTION=pylisa-0.1.zip -t pylisa/svcomp .
> docker run --mount type=volume,src=analysis_results,dst=/app/output jlisa/svcomp
```

The results go to `/app/output/<tool>/`.

#### Build SV-COMP Executable
##### Requirements
- Java 21 or higher – Make sure the JAVA_HOME environment variable is set.

##### Building
`build.sh` builds the SV-COMP archive of a tool (`<tool>.zip`), given the folder of the project of the tool, where the build command of its definition runs (`build` in `tools/<tool>.yml`). For example:

```bash
> git clone https://github.com/lisa-analyzer/jlisa
> ./build.sh --tool jlisa --tool-dir ../jlisa/jlisa
> git clone https://github.com/lisa-analyzer/pylisa
> ./build.sh --tool pylisa --tool-dir ../pylisa/pylisa
```

The archive contains the executable, named after the tool, with the files in `dist-template/<tool>/` (license, README, smoke test), and the z3 SMT solver that the tools use to verify their warnings (`z3/z3`). The script downloads the z3 release set at its top (`Z3_VERSION`, the same as in the GitHub actions of LiSA) into `z3/`, checking its checksum, and reuses it in later builds. The script runs the smoke test on the unzipped archive at the end of the build.

#### Running the Executable
Unzip the archive. The executable selects its tool by its name: `./jlisa check ...` is `python main.py jlisa check ...`. `./jlisa components` lists the operations included in the archive. See the README in the archive for the details.

```bash
> ./jlisa check --property "<property-file.prp>" <input-1> <...> <input-N>
> ./jlisa validate-violation --witness "<witness-file>" --property "<property-file.prp>" <input-dir-1> <...> <input-dir-N>
```

The last line of the output of `check` is the verdict: TRUE (the property holds), FALSE (the property is violated) or UNKNOWN. The results of the tool are written to the folder `outputs/` in the working directory, and the witness that goes with the verdict, if the tool writes one, to `witness.yml` in the working directory. `check` passes to the tool the z3 executable included in the archive (or `z3/z3` in the project folder, when running from the sources), and `--z3 <path>` uses another one.

The last line of the output of a validation is, as for SV-COMP validators, about the property: FALSE confirms a violation witness, TRUE a correctness witness (and rejects a violation witness), and UNKNOWN or ERROR (followed by why) are the other results.
