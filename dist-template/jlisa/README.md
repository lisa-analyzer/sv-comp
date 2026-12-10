### JLiSA for SV-COMP

This archive contains the SV-COMP executable of JLiSA, the Java frontend of [LiSA](https://github.com/lisa-analyzer/lisa). It supports three operations, all from the JLiSA package:
- verification, run by `jlisa check`
- validation of violation witnesses (by JLiSA-Wit), run by `jlisa validate-violation`
- validation of correctness witnesses (only parsed for now), run by `jlisa validate-correctness`

`./jlisa components` lists the operations included in this archive, one per line.

The archive also includes the [z3](https://github.com/Z3Prover/z3) SMT solver (`z3/z3`, with its license in `z3/LICENSE.txt`), that JLiSA uses to verify its warnings, confirming or refuting them.

#### Requirements
- Java 21 or higher, available as `java` (or through the JAVA_HOME environment variable)

#### Verifying a program

```bash
> ./jlisa check --property "<property-file.prp>" <input-1> <...> <input-N>
```

The last line of the output is the verdict: TRUE (the property holds), FALSE (the property is violated) or UNKNOWN. JLiSA only checks the given property. The results of the analysis are written to the folder `outputs/` in the working directory. When the verdict is FALSE because jlisa proves the violation, the violation witness is written to `witness.yml` in the working directory, in version 2.x of the SV-COMP witness format.

JLiSA uses the z3 executable included in the archive; `--z3 <path>` uses another one instead.

#### Validating a witness

```bash
> ./jlisa validate-violation --witness "<witness-file>" --property "<property-file.prp>" <input-dir-1> <...> <input-dir-N>
> ./jlisa validate-correctness --witness "<witness-file>" --property "<property-file.prp>" <input-dir-1> <...> <input-dir-N>
```

As for SV-COMP validators, the verdict is about the property, and the last line of the output is one of:
- FALSE: the violation of the witness is reproduced, and the violation witness is confirmed (`Witness Correct` in the log)
- TRUE: the program runs with the values of the witness without the violation, and the violation witness is rejected as spurious (`Witness Spurious`)
- UNKNOWN: the witness could not be validated (`Could not validate`), or is a correctness witness, which is only parsed
- ERROR (invalid witness format): the witness has a version of the witness format other than 2.4 (`Invalid witness format`)
- ERROR (parsing failed): the witness cannot be read, e.g. a GraphML witness or an empty file (`Parsing failed`)
- ERROR (invalid witness type): the witness is not of the kind of the command (`Invalid witness type`)

#### Supported properties
The two Java properties of SV-COMP, given as their property files:
- `valid-assert.prp`: no assertion fails
- `no-runtime-exception.prp`: no uncaught runtime exception is thrown

#### Smoketest

```bash
> ./smoketest.sh
```

It runs the operations included in the archive on the small programs and witnesses in `test/`, and fails if a verdict differs from the expected one.

#### Version

```bash
> ./jlisa version
```

Developed and maintained by the Software and System Verification (SSV) group @ Università Ca' Foscari Venezia, Italy
