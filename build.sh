#!/bin/bash
# Builds the SV-COMP archive of a tool (<tool>.zip): the launcher as a single executable named after the tool, with
# the tool (its home folder, see tools/<tool>.yml), z3, and the files in dist-template/<tool>/ (e.g. the smoke test)
set -e
set -o pipefail

VENV_DIR=".sv-comp_venv"
# the z3 release shipped with the archive, that the tools use to verify their warnings: the same as in the GitHub
# actions of lisa (.github/actions/setup-z3/action.yml), to be kept in sync with them
Z3_VERSION="4.16.0"
Z3_GLIBC="2.39"
Z3_SHA256="7288c49a5bd6dbafd7b0b0d1f65956b91672da24b08f09242919af159be3418e"
# where z3 is extracted (its executable, z3/z3, and its license), as `<tool> check` looks for it
Z3_DIR="z3"

usage() {
    echo "Usage: $0 --tool NAME --tool-dir PATH"
    echo "NAME is a tool defined in tools/ (e.g. jlisa or pylisa), and PATH the folder where its build commands run"
    echo "(e.g. the inner project folder of the jlisa repository): the build of tools/NAME.yml runs there, and the"
    echo "distribution it produces is unzipped to get the home folder of the tool."
    exit 1
}

TOOL=""
TOOL_DIR=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --tool)
            TOOL="$2"
            shift 2
            ;;
        --tool-dir)
            TOOL_DIR="$2"
            shift 2
            ;;
        --help|-h)
            usage
            ;;
        *)
            echo "Unknown argument: $1"
            usage
            ;;
    esac
done

if [[ -z "$TOOL" || -z "$TOOL_DIR" ]]; then
    echo "Error: --tool and --tool-dir are required."
    usage
fi
if [[ ! -f "tools/$TOOL.yml" ]]; then
    echo "Error: no tool $TOOL (tools/$TOOL.yml not found)."
    exit 1
fi
if [[ ! -d "dist-template/$TOOL" ]]; then
    echo "Error: no archive template for $TOOL (dist-template/$TOOL not found)."
    exit 1
fi

SV_COMP_DIR="$(pwd)"
SVCOMP_BENCHMARK_DIR="$(pwd)/SVCOMP/sv-benchmarks"

PYTHON=${PYTHON:-python3}
echo "Creating venv in $VENV_DIR using $($PYTHON --version)"
$PYTHON -m venv "$VENV_DIR"
VENV_PY="$VENV_DIR/bin/python"
VENV_PIP="$VENV_DIR/bin/pip"
$VENV_PIP install --upgrade pip
echo "Installing pyinstaller..."
$VENV_PIP install pyinstaller
echo "Running vendoryze..."
$VENV_PY ./vendor/vendorize.py

# the definition of the tool: its home folder, its build command and the distribution it produces
tool_field() {
    $VENV_PY -c "
import sys
from vendor.package_loader import load_packages
load_packages()
from pathlib import Path
from cli.tools.tool import load
tool = load(Path('tools/$TOOL.yml'))
value = {'home': tool.home, 'run': tool.build.get('run'), 'distribution': tool.build.get('distribution')}['$1']
if isinstance(value, list):
    print('\0'.join(map(str, value)), end='')
elif value:
    print(value, end='')
"
}
HOME_DIR="$(tool_field home)"
DISTRIBUTION="$(tool_field distribution)"
mapfile -d '' BUILD_COMMAND < <(tool_field run)
if [[ ${#BUILD_COMMAND[@]} -eq 0 || -z "$DISTRIBUTION" ]]; then
    echo "Error: tools/$TOOL.yml has no build (build.run and build.distribution)."
    exit 1
fi

echo ">>> TOOL=$TOOL HOME=$HOME_DIR TOOL_DIR=$TOOL_DIR"

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
OUTDIR="$(pwd)/outputs/$TIMESTAMP"
mkdir -p "$OUTDIR"

echo "Building $TOOL: ${BUILD_COMMAND[*]}"
(cd "$TOOL_DIR" && "${BUILD_COMMAND[@]}")

echo "Unzipping the distribution of $TOOL into $SV_COMP_DIR..."
DISTRIBUTION_ZIP=$(cd "$TOOL_DIR" && ls $DISTRIBUTION | head -n1)
if [ -z "$DISTRIBUTION_ZIP" ]; then
    echo "Error: no distribution $DISTRIBUTION in $TOOL_DIR"
    exit 1
fi
rm -rf "$SV_COMP_DIR/$HOME_DIR"
unzip -o "$TOOL_DIR/$DISTRIBUTION_ZIP" -d "$SV_COMP_DIR/"
if [ ! -d "$SV_COMP_DIR/$HOME_DIR" ]; then
    echo "Error: the distribution of $TOOL has no folder $HOME_DIR"
    exit 1
fi

Z3_NAME="z3-$Z3_VERSION-x64-glibc-$Z3_GLIBC"
if [ -x "$SV_COMP_DIR/$Z3_DIR/z3" ] && [ "$(cat "$SV_COMP_DIR/$Z3_DIR/VERSION" 2>/dev/null)" = "$Z3_NAME" ]; then
    echo "z3 $Z3_VERSION already downloaded in $SV_COMP_DIR/$Z3_DIR"
else
    echo "Downloading z3 $Z3_VERSION..."
    Z3_TMP="$(mktemp -d)"
    curl --silent --show-error --fail -L -o "$Z3_TMP/z3.zip" \
        "https://github.com/Z3Prover/z3/releases/download/z3-$Z3_VERSION/$Z3_NAME.zip"
    echo "$Z3_SHA256  $Z3_TMP/z3.zip" | sha256sum --check
    unzip -q "$Z3_TMP/z3.zip" "$Z3_NAME/bin/z3" "$Z3_NAME/LICENSE.txt" -d "$Z3_TMP"
    rm -rf "$SV_COMP_DIR/$Z3_DIR"
    mkdir -p "$SV_COMP_DIR/$Z3_DIR"
    mv "$Z3_TMP/$Z3_NAME/bin/z3" "$Z3_TMP/$Z3_NAME/LICENSE.txt" "$SV_COMP_DIR/$Z3_DIR/"
    echo "$Z3_NAME" > "$SV_COMP_DIR/$Z3_DIR/VERSION"
    rm -rf "$Z3_TMP"
fi
chmod +x "$SV_COMP_DIR/$Z3_DIR/z3"
"$SV_COMP_DIR/$Z3_DIR/z3" --version

CONFIG_JSON="$SV_COMP_DIR/config.json"
echo "Creating config.json..."
cat > "$CONFIG_JSON" << EOF
{
    "path_to_sv_comp_benchmark_dir": "$SVCOMP_BENCHMARK_DIR",
    "path_to_output_dir": "$OUTDIR"
}
EOF
cat "$CONFIG_JSON"

# only the definition of the tool goes into the executable, which selects it by its name
TOOLS_STAGING="$(mktemp -d "$SV_COMP_DIR/tmp_tools_XXXX")"
mkdir -p "$TOOLS_STAGING/tools"
cp "tools/$TOOL.yml" "$TOOLS_STAGING/tools/"

PYVER=$($VENV_PY -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
VENDOR_PATH="vendor/lib/python$PYVER/site-packages"
INCLUDE_ITEMS=(
    "./config.json:."
    "./pyproject.toml:."
    "$TOOLS_STAGING/tools:tools"
    "$HOME_DIR:$HOME_DIR"
)
ADD_DATA_FLAGS=()
for item in "${INCLUDE_ITEMS[@]}"; do
    ADD_DATA_FLAGS+=(--add-data "$item")
done

echo "===================================="
echo " Building the $TOOL executable"
echo "===================================="

$VENV_PY -m PyInstaller main.py \
    --onefile \
    --clean --strip \
    --name "$TOOL" \
    --paths "$VENDOR_PATH" \
    "${ADD_DATA_FLAGS[@]}"
rm -rf "$TOOLS_STAGING"

echo "Executable created at: dist/$TOOL"

TEMP_DIR="$(mktemp -d "$SV_COMP_DIR/tmp_dist_XXXX")"
ARCHIVE_FOLDER="$TEMP_DIR/$HOME_DIR"
ZIP_FILE="$SV_COMP_DIR/$TOOL.zip"
rm -f "$ZIP_FILE"

mkdir -p "$ARCHIVE_FOLDER"
cp -r "dist-template/$TOOL/." "$ARCHIVE_FOLDER/"
cp "dist/$TOOL" "$ARCHIVE_FOLDER/"
chmod +x "$ARCHIVE_FOLDER/$TOOL"
# z3, next to the executable, where `<tool> check` looks for it
cp -r "$SV_COMP_DIR/$Z3_DIR" "$ARCHIVE_FOLDER/$Z3_DIR"
chmod +x "$ARCHIVE_FOLDER/$Z3_DIR/z3"
[ -f "$ARCHIVE_FOLDER/smoketest.sh" ] && chmod +x "$ARCHIVE_FOLDER/smoketest.sh"

echo "Creating zip file $ZIP_FILE..."
(cd "$TEMP_DIR" && zip -r "$ZIP_FILE" "$HOME_DIR")
rm -rf "$TEMP_DIR"
echo "Zip package created successfully: $ZIP_FILE"

TEST_DIR="$(mktemp -d "$SV_COMP_DIR/tmp_test_XXXX")"
echo "Unzipping $ZIP_FILE into $TEST_DIR..."
unzip -q "$ZIP_FILE" -d "$TEST_DIR"
SMOKETEST="$TEST_DIR/$HOME_DIR/smoketest.sh"
if [ -f "$SMOKETEST" ]; then
    echo "Running smoketest.sh..."
    (cd "$TEST_DIR/$HOME_DIR" && bash smoketest.sh)
else
    echo "Warning: smoketest.sh not found in the zip"
fi
rm -rf "$TEST_DIR"

echo "$TOOL.zip successfully created in $SV_COMP_DIR"
