#!/usr/bin/env bash
# Repeat the macOS network and embedder tests and keep each failure's evidence.
#
# Environment: BUILD_DIR, ITERATIONS, PARALLEL (CTest --parallel), RUNNER.
# Writes diag/: ctest-<n>.txt for every iteration; fail-<n>/ with GGPO's
# per-process logs (log-<pid>.log, from ggpo.log=1) and CTest's LastTest.log
# for each failing one; udp-sockets.txt, a once-a-second `lsof -iUDP` list;
# failures.txt, one line per failed test. The job itself always succeeds: the
# result is the evidence and the summary it writes.
set -uo pipefail

: "${BUILD_DIR:?}" "${ITERATIONS:?}" "${PARALLEL:?}"
RUNNER=${RUNNER:-$(uname -m)}
mkdir -p diag
: > diag/failures.txt

# Which process holds which UDP port, once a second.
(while :; do echo "== $(date -u +%H:%M:%S)"; lsof -nP -iUDP 2>/dev/null; sleep 1; done) \
  > diag/udp-sockets.txt &
sampler=$!
trap 'kill "$sampler" 2>/dev/null' EXIT

failed=0
for n in $(seq 1 "$ITERATIONS"); do
  find "$BUILD_DIR" -name 'log-*.log' -delete
  started=$(date -u +%H:%M:%S)
  if env 'ggpo.log=1' 'ggpo.log.timestamps=1' \
      ctest --test-dir "$BUILD_DIR" -L 'network|embedder' --output-on-failure \
            --timeout 300 --parallel "$PARALLEL" > "diag/ctest-$n.txt" 2>&1; then
    echo "iteration $n ($started): passed"
  else
    failed=$((failed + 1))
    mkdir -p "diag/fail-$n"
    find "$BUILD_DIR" -name 'log-*.log' -exec cp {} "diag/fail-$n/" \;
    cp "$BUILD_DIR/Testing/Temporary/LastTest.log" "diag/fail-$n/" 2>/dev/null || true
    grep -E '\*\*\*(Failed|Timeout|Exception)|Subprocess aborted' "diag/ctest-$n.txt" \
      | sed "s/^/iteration $n ($started): /" | tee -a diag/failures.txt
  fi
done

{
  echo "### $RUNNER, $PARALLEL at a time"
  echo
  echo "$failed of $ITERATIONS iterations had a failing test."
  if [ -s diag/failures.txt ]; then
    echo
    echo '| Test | Failures |'
    echo '| --- | --- |'
    sed -E 's/.*Test +#[0-9]+: ([^ .]+).*/\1/' diag/failures.txt | sort | uniq -c \
      | awk '{print "| `" $2 "` | " $1 " |"}'
  fi
} | tee -a "${GITHUB_STEP_SUMMARY:-/dev/null}"
exit 0
