#!/bin/bash
# Entrypoint for a disposable, single-use GitHub Actions JIT runner.
set -euo pipefail

runner_home=${RUNNER_HOME:-/home/runner/actions-runner}
jitconfig=${RUNNER_JITCONFIG:-}

if [ -z "$jitconfig" ]; then
  echo "entrypoint: RUNNER_JITCONFIG is required; set it to the encoded_jit_config returned by the GitHub runner registration API" >&2
  exit 2
fi

if [ ! -x "$runner_home/run.sh" ]; then
  echo "entrypoint: $runner_home/run.sh is missing or not executable" >&2
  exit 1
fi

cd "$runner_home"
exec ./run.sh --jitconfig "$jitconfig"
