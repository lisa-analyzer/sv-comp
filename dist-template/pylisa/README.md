### PyLiSA for SV-COMP

This archive contains the SV-COMP executable of PyLiSA, the Python frontend of [LiSA](https://github.com/lisa-analyzer/lisa). It supports verification, run by `pylisa check`.

`./pylisa components` lists the operations included in this archive, one per line.

The archive also includes the [z3](https://github.com/Z3Prover/z3) SMT solver (`z3/z3`, with its license in `z3/LICENSE.txt`), that PyLiSA uses to verify its warnings, confirming or refuting them.

#### Requirements
- Java 21 or higher, available as `java` (or through the JAVA_HOME environment variable)

#### Verifying a program

```bash
> ./pylisa check --property "<property-file.prp>" <input-1> <...> <input-N>
```

The last line of the output is the verdict: TRUE (the property holds), FALSE (the property is violated) or UNKNOWN. PyLiSA only checks the given property. The results of the analysis are written to the folder `outputs/` in the working directory.

PyLiSA uses the z3 executable included in the archive; `--z3 <path>` uses another one instead. PyLiSA ends within 600 seconds by default; `--time-limit <seconds>` changes it.

#### Supported properties
The four Python properties of SV-COMP, given as their property files:
- `assertion-safety.prp`: no assertion fails
- `arithmetic.prp`: no uncaught `ZeroDivisionError` or `FloatingPointError`
- `data-lookup.prp`: no uncaught `KeyError` or `IndexError`
- `dynamic-typing.prp`: no uncaught `TypeError` or `AttributeError`

#### Smoketest

```bash
> ./smoketest.sh
```

#### Version

```bash
> ./pylisa version
```

Developed and maintained by the Software and System Verification (SSV) group @ Università Ca' Foscari Venezia, Italy
