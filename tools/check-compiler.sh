#!/usr/bin/env bash

set -euo pipefail
cd "$(dirname "$0")/.."
report_dir="${1:-${TMPDIR:-/tmp}/aevix-checks}"
mkdir -p "$report_dir"
report_dir="$(cd "$report_dir" && pwd)"

set -x
uname -s -m
python3 --version
go version
cmake --version
llvm-config --version
clang --version

python3 bootstrap.py
test -x backend/build/aevix-frontend
test -x backend/build/aevix-sema
test -x backend/build/aevix-backend
test -f backend/build/runtime.o
test -x aevix-pm

# Keep assertions enabled in the C++ formatter and C runtime test targets.
frontend_checks="$report_dir/native-frontend"
runtime_checks="$report_dir/native-runtime"
cmake -S frontend/cpp -B "$frontend_checks" -DCMAKE_BUILD_TYPE=Debug -DAEVIX_FRONTEND_TESTS=ON
cmake --build "$frontend_checks" --config Debug --target aevix-frontend-source-spans-test aevix-frontend-formatter-test
(cd "$frontend_checks" && ctest -C Debug --output-on-failure --no-tests=error)
cmake -S backend -B "$runtime_checks" -DCMAKE_BUILD_TYPE=Debug -DAEVIX_RUNTIME_TESTS=ON
cmake --build "$runtime_checks" --config Debug --target aevix-process-runtime-test
(cd "$runtime_checks" && ctest -C Debug --output-on-failure --no-tests=error)

./aevix run examples/quick_start.aev | tee "$report_dir/quick-start.log"
test "$(tail -n 1 "$report_dir/quick-start.log")" = 42

printf 'print missing_binding;\n' > "$report_dir/invalid.aev"
if ./aevix build "$report_dir/invalid.aev" > "$report_dir/invalid.log" 2>&1; then
    printf 'Expected semantic analysis to reject invalid.aev\n' >&2
    exit 1
fi
cat "$report_dir/invalid.log"
grep -F 'undefined variable' "$report_dir/invalid.log"
grep -F 'sema stage failed' "$report_dir/invalid.log"

python3 examples/acceptance/test_projects.py --aevix ./aevix --aevix-pm ./aevix-pm \
    | tee "$report_dir/projects.log"

python3 examples/acceptance/test_join.py --aevix ./aevix --aevix-pm ./aevix-pm \
    | tee "$report_dir/join-project.log"

python3 examples/acceptance/test_calibration.py --aevix ./aevix | tee "$report_dir/calibration-project.log"

python3 examples/acceptance/test_report.py --aevix ./aevix --aevix-pm ./aevix-pm     | tee "$report_dir/report-project.log"

python3 examples/acceptance/test_catalog.py --aevix ./aevix --aevix-pm ./aevix-pm --stress | tee "$report_dir/catalog-project.log"

python3 examples/aevix-backup/test_backup.py --aevix ./aevix | tee "$report_dir/backup-project.log"

./aevix selftest -q frontend/tests --junitxml="$report_dir/selftest.xml"
python3 - "$report_dir/selftest.xml" <<'PY'
import sys
from xml.etree import ElementTree

report = ElementTree.parse(sys.argv[1])
cases = report.findall(".//testcase")
skipped = [case.get("name") for case in cases if case.find("skipped") is not None]
if skipped or not cases:
    sys.exit(f"Expected a nonempty suite without skips. Skipped: {skipped}")
PY

(
    cd tools
    go test ./...
    go vet ./...
)
