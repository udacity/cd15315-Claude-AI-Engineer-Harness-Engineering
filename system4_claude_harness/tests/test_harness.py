from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from system4_claude_harness.validator import _parse_frontmatter, validate_harness

HARNESS_DIR = Path(__file__).resolve().parent.parent


# --- 1. Validator & CLI exit status tests (8 tests) ---


def test_validator_passes_on_project_harness():
    ok, errors = validate_harness(HARNESS_DIR)
    assert ok is True
    assert errors == []


def test_validator_cli_exits_zero_and_prints_ok():
    proc = subprocess.run(
        [sys.executable, str(HARNESS_DIR / "validator.py"), "--harness-dir", str(HARNESS_DIR)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert proc.stdout.strip() == "OK"


def test_validator_fails_when_claude_md_missing(tmp_path: Path):
    ok, errors = validate_harness(tmp_path)
    assert ok is False
    assert any("CLAUDE.md" in e for e in errors)


def test_validator_fails_when_import_missing(tmp_path: Path):
    (tmp_path / "CLAUDE.md").write_text("@.claude/standards/missing.md\n", encoding="utf-8")
    ok, errors = validate_harness(tmp_path)
    assert ok is False
    assert any("Broken @path import" in e for e in errors)


def test_validator_fails_when_rule_lacks_paths(tmp_path: Path):
    (tmp_path / "CLAUDE.md").write_text("", encoding="utf-8")
    std = tmp_path / ".claude" / "standards"
    std.mkdir(parents=True)
    (std / "api.md").write_text("# API\n", encoding="utf-8")
    (tmp_path / "CLAUDE.md").write_text("@.claude/standards/api.md\n", encoding="utf-8")

    rules = tmp_path / ".claude" / "rules"
    rules.mkdir(parents=True)
    (rules / "bad_rule.md").write_text("---\ndescription: no paths\n---\nBody\n", encoding="utf-8")

    ok, errors = validate_harness(tmp_path)
    assert ok is False
    assert any("paths" in e for e in errors)


def test_validator_fails_when_skill_not_fork(tmp_path: Path):
    (tmp_path / "CLAUDE.md").write_text("@.claude/standards/api.md\n", encoding="utf-8")
    (tmp_path / ".claude" / "standards").mkdir(parents=True)
    (tmp_path / ".claude" / "standards" / "api.md").write_text("# API\n", encoding="utf-8")
    (tmp_path / ".claude" / "rules").mkdir(parents=True)
    (tmp_path / ".claude" / "rules" / "r.md").write_text("---\npaths:\n  - '**/*.py'\n---\n", encoding="utf-8")
    (tmp_path / ".claude" / "commands").mkdir(parents=True)
    (tmp_path / ".claude" / "commands" / "c.md").write_text("Run command\n", encoding="utf-8")
    skill_dir = tmp_path / ".claude" / "skills" / "s1"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: s1\ncontext: inline\nallowed-tools:\n  - Read\n---\n", encoding="utf-8"
    )
    ok, errors = validate_harness(tmp_path)
    assert ok is False
    assert any("context: fork" in e for e in errors)


def test_validator_fails_when_skill_has_write_tool(tmp_path: Path):
    (tmp_path / "CLAUDE.md").write_text("@.claude/standards/api.md\n", encoding="utf-8")
    (tmp_path / ".claude" / "standards").mkdir(parents=True)
    (tmp_path / ".claude" / "standards" / "api.md").write_text("# API\n", encoding="utf-8")
    (tmp_path / ".claude" / "rules").mkdir(parents=True)
    (tmp_path / ".claude" / "rules" / "r.md").write_text("---\npaths:\n  - '**/*.py'\n---\n", encoding="utf-8")
    (tmp_path / ".claude" / "commands").mkdir(parents=True)
    (tmp_path / ".claude" / "commands" / "c.md").write_text("Run command\n", encoding="utf-8")
    skill_dir = tmp_path / ".claude" / "skills" / "s1"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: s1\ncontext: fork\nallowed-tools:\n  - Read\n  - Write\n---\n",
        encoding="utf-8",
    )
    ok, errors = validate_harness(tmp_path)
    assert ok is False
    assert any("read-only" in e for e in errors)


def test_parse_frontmatter_without_yaml_header():
    fm, body = _parse_frontmatter("Plain markdown body")
    assert fm == {}
    assert body == "Plain markdown body"


# --- 2. CLAUDE.md & modular @path standards tests (7 tests) ---


def test_claude_md_exists():
    assert (HARNESS_DIR / "CLAUDE.md").exists()


def test_claude_md_imports_api_standard():
    text = (HARNESS_DIR / "CLAUDE.md").read_text(encoding="utf-8")
    assert "@.claude/standards/api.md" in text


def test_claude_md_imports_testing_standard():
    text = (HARNESS_DIR / "CLAUDE.md").read_text(encoding="utf-8")
    assert "@.claude/standards/testing.md" in text


def test_api_standard_file_exists():
    assert (HARNESS_DIR / ".claude" / "standards" / "api.md").exists()


def test_testing_standard_file_exists():
    assert (HARNESS_DIR / ".claude" / "standards" / "testing.md").exists()


def test_api_standard_mentions_stop_reason():
    text = (HARNESS_DIR / ".claude" / "standards" / "api.md").read_text(encoding="utf-8")
    assert "stop_reason" in text


def test_testing_standard_mentions_pytest():
    text = (HARNESS_DIR / ".claude" / "standards" / "testing.md").read_text(encoding="utf-8")
    assert "pytest" in text


# --- 3. Path-scoped rules tests (7 tests) ---


def test_rules_directory_exists():
    assert (HARNESS_DIR / ".claude" / "rules").is_dir()


def test_python_conventions_rule_exists():
    assert (HARNESS_DIR / ".claude" / "rules" / "python_conventions.md").exists()


def test_python_conventions_declares_glob_paths():
    text = (HARNESS_DIR / ".claude" / "rules" / "python_conventions.md").read_text(encoding="utf-8")
    fm, _ = _parse_frontmatter(text)
    assert isinstance(fm.get("paths"), list)
    assert any("**/*.py" in p for p in fm["paths"])


def test_python_conventions_includes_system1_glob():
    text = (HARNESS_DIR / ".claude" / "rules" / "python_conventions.md").read_text(encoding="utf-8")
    fm, _ = _parse_frontmatter(text)
    assert "system1_agentic_loop/**/*.py" in fm["paths"]


def test_python_conventions_includes_system2_glob():
    text = (HARNESS_DIR / ".claude" / "rules" / "python_conventions.md").read_text(encoding="utf-8")
    fm, _ = _parse_frontmatter(text)
    assert "system2_orchestration/**/*.py" in fm["paths"]


def test_rule_has_non_empty_guidance_body():
    text = (HARNESS_DIR / ".claude" / "rules" / "python_conventions.md").read_text(encoding="utf-8")
    _, body = _parse_frontmatter(text)
    assert len(body.strip()) > 20


def test_rule_frontmatter_has_paths_key():
    fm, _ = _parse_frontmatter(
        (HARNESS_DIR / ".claude" / "rules" / "python_conventions.md").read_text(encoding="utf-8")
    )
    assert "paths" in fm


# --- 4. Slash commands & forked read-only skills tests (13 tests) ---


def test_commands_directory_exists():
    assert (HARNESS_DIR / ".claude" / "commands").is_dir()


def test_triage_claim_command_exists():
    assert (HARNESS_DIR / ".claude" / "commands" / "triage_claim.md").exists()


def test_triage_claim_command_has_description():
    fm, _ = _parse_frontmatter(
        (HARNESS_DIR / ".claude" / "commands" / "triage_claim.md").read_text(encoding="utf-8")
    )
    assert "description" in fm and len(fm["description"]) > 5


def test_triage_claim_command_uses_arguments_placeholder():
    text = (HARNESS_DIR / ".claude" / "commands" / "triage_claim.md").read_text(encoding="utf-8")
    assert "$ARGUMENTS" in text


def test_triage_claim_command_has_instructions_body():
    _, body = _parse_frontmatter(
        (HARNESS_DIR / ".claude" / "commands" / "triage_claim.md").read_text(encoding="utf-8")
    )
    assert "routing" in body.lower() and "escalation" in body.lower()


def test_skills_directory_exists():
    assert (HARNESS_DIR / ".claude" / "skills").is_dir()


def test_fork_audit_skill_exists():
    assert (HARNESS_DIR / ".claude" / "skills" / "fork_audit" / "SKILL.md").exists()


def test_fork_audit_context_is_fork():
    fm, _ = _parse_frontmatter(
        (HARNESS_DIR / ".claude" / "skills" / "fork_audit" / "SKILL.md").read_text(encoding="utf-8")
    )
    assert fm.get("context") == "fork"


def test_fork_audit_allowed_tools_is_list():
    fm, _ = _parse_frontmatter(
        (HARNESS_DIR / ".claude" / "skills" / "fork_audit" / "SKILL.md").read_text(encoding="utf-8")
    )
    assert isinstance(fm.get("allowed-tools"), list)


def test_fork_audit_includes_read_tool():
    fm, _ = _parse_frontmatter(
        (HARNESS_DIR / ".claude" / "skills" / "fork_audit" / "SKILL.md").read_text(encoding="utf-8")
    )
    assert "Read" in fm["allowed-tools"]


def test_fork_audit_includes_grep_and_glob():
    fm, _ = _parse_frontmatter(
        (HARNESS_DIR / ".claude" / "skills" / "fork_audit" / "SKILL.md").read_text(encoding="utf-8")
    )
    assert "Grep" in fm["allowed-tools"]
    assert "Glob" in fm["allowed-tools"]


def test_fork_audit_excludes_mutating_tools():
    fm, _ = _parse_frontmatter(
        (HARNESS_DIR / ".claude" / "skills" / "fork_audit" / "SKILL.md").read_text(encoding="utf-8")
    )
    for forbidden in ["Write", "Edit", "Bash", "Delete"]:
        assert forbidden not in fm["allowed-tools"]


def test_fork_audit_skill_body_explains_fork_isolation():
    _, body = _parse_frontmatter(
        (HARNESS_DIR / ".claude" / "skills" / "fork_audit" / "SKILL.md").read_text(encoding="utf-8")
    )
    assert "fork" in body.lower()