#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="/voc/work/py313-exercises-and-project"
EVIDENCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

SYS1_DIR="$BASE_DIR/Build a Claims Intake Agent with a stop_reason-Driven Loop/exercises/03-dynamic-decomposition/solution"
SYS2_DIR="$BASE_DIR/Engineer a Long-Conversation Context Strategy for a Retail Support Copilot/04-assemble-and-locate/solution"
SYS3_DIR="$BASE_DIR/Configure Claude Code for a Multi-Surface Monorepo Team/04-plan-mode-and-explore-decision-doc/solution"
SYS4_DIR="$BASE_DIR/Build a Multi-Shift Quality Monitoring System with Claude Orchestration/04-fork-scratchpad/solution"

mkdir -p \
  "$EVIDENCE_DIR/system1-claims-intake" \
  "$EVIDENCE_DIR/system2-context-strategy" \
  "$EVIDENCE_DIR/system3-claude-code-config" \
  "$EVIDENCE_DIR/system4-layer3-orchestrator"

echo "=== System 1: Agentic Loop (expect 30 tests) ==="
cd "$SYS1_DIR"
pytest tests/ -v | tee "$EVIDENCE_DIR/system1-claims-intake/pytest.log"

echo "=== System 2: Context Strategy (initial pytest + run + re-run for 30 tests) ==="
cd "$SYS2_DIR"
pytest tests/ -v | tee "$EVIDENCE_DIR/system2-context-strategy/pytest-initial.log" || true
# Check SYS2_DIR/README.md for the exact fixture/compression CLI command and run it here,
# saving its output into "$EVIDENCE_DIR/system2-context-strategy/", then re-run:
pytest tests/ -v | tee "$EVIDENCE_DIR/system2-context-strategy/pytest-final.log"

echo "=== System 3: Claude Code Config (expect 35 tests) ==="
cd "$SYS3_DIR"
pytest tests/ -v | tee "$EVIDENCE_DIR/system3-claude-code-config/pytest.log"

echo "=== System 4: Layer 3 Orchestrator (expect 33 tests) ==="
cd "$SYS4_DIR"
pytest tests/ -v | tee "$EVIDENCE_DIR/system4-layer3-orchestrator/pytest.log"

echo "Done. Check each system's README.md for exact fixture/run commands and save their outputs."