#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="$ROOT_DIR/verification/logs"
mkdir -p "$LOG_DIR"

cd "$ROOT_DIR"

echo "=== System 4 Harness Validator ===" | tee "$LOG_DIR/validator.log"
python system4_claude_harness/validator.py | tee -a "$LOG_DIR/validator.log"

echo "=== System 1 Agentic Loop Tests (30 expected) ===" > "$LOG_DIR/pytest_system1.log"
pytest system1_agentic_loop/tests/test_agentic_loop.py -v | tee -a "$LOG_DIR/pytest_system1.log"

echo "=== System 2 Orchestration Tests (33 expected) ===" > "$LOG_DIR/pytest_system2.log"
pytest system2_orchestration/tests/test_orchestration.py -v | tee -a "$LOG_DIR/pytest_system2.log"

echo "=== System 3 Context Strategy Tests (30 expected) ===" > "$LOG_DIR/pytest_system3.log"
pytest system3_context_strategy/tests/test_context_strategy.py -v | tee -a "$LOG_DIR/pytest_system3.log"

echo "=== System 4 Claude Harness Tests (35 expected) ===" > "$LOG_DIR/pytest_system4.log"
pytest system4_claude_harness/tests/test_harness.py -v | tee -a "$LOG_DIR/pytest_system4.log"

echo "All checks and test suites completed."