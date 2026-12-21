from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any


def _parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    if not text.startswith("---\n"):
        return {}, text
    parts = text.split("---\n", 2)
    if len(parts) < 3:
        return {}, text
    raw_fm, body = parts[1], parts[2]
    data: dict[str, Any] = {}
    current_key: str | None = None
    for line in raw_fm.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if line.startswith("  - ") and current_key:
            data.setdefault(current_key, []).append(stripped[2:].strip().strip('"').strip("'"))
        elif ":" in line:
            k, v = line.split(":", 1)
            key = k.strip()
            val = v.strip().strip('"').strip("'")
            if val == "":
                data[key] = []
                current_key = key
            else:
                data[key] = val
                current_key = key
    return data, body


def validate_harness(harness_dir: Path | None = None) -> tuple[bool, list[str]]:
    base = harness_dir or Path(__file__).resolve().parent
    errors: list[str] = []

    claude_md = base / "CLAUDE.md"
    if not claude_md.exists():
        errors.append("Missing CLAUDE.md")
        return False, errors

    claude_text = claude_md.read_text(encoding="utf-8")
    imports = re.findall(r"^@([^\s]+)$", claude_text, flags=re.MULTILINE)
    if not imports:
        errors.append("CLAUDE.md must include at least one @path import")
    for imp in imports:
        target = (base / imp).resolve()
        if not target.exists():
            errors.append(f"Broken @path import in CLAUDE.md: @{imp}")

    rules_dir = base / ".claude" / "rules"
    rule_files = sorted(rules_dir.glob("*.md")) if rules_dir.exists() else []
    if not rule_files:
        errors.append("No path-scoped rule files found in .claude/rules/")
    for rf in rule_files:
        fm, _ = _parse_frontmatter(rf.read_text(encoding="utf-8"))
        paths = fm.get("paths")
        if not isinstance(paths, list) or len(paths) == 0:
            errors.append(f"Rule file {rf.name} missing YAML frontmatter 'paths' glob list")

    commands_dir = base / ".claude" / "commands"
    cmd_files = sorted(commands_dir.glob("*.md")) if commands_dir.exists() else []
    if not cmd_files:
        errors.append("No slash command files found in .claude/commands/")

    skills_dir = base / ".claude" / "skills"
    skill_files = sorted(skills_dir.glob("*/SKILL.md")) if skills_dir.exists() else []
    if not skill_files:
        errors.append("No SKILL.md files found under .claude/skills/")
    read_only_set = {"Read", "Grep", "Glob"}
    for sf in skill_files:
        fm, _ = _parse_frontmatter(sf.read_text(encoding="utf-8"))
        if fm.get("context") != "fork":
            errors.append(f"Skill {sf} must set context: fork")
        allowed = fm.get("allowed-tools")
        if not isinstance(allowed, list) or not allowed:
            errors.append(f"Skill {sf} must declare allowed-tools")
        elif not set(allowed).issubset(read_only_set):
            errors.append(f"Skill {sf} allowed-tools must be read-only subset of {sorted(read_only_set)}")

    return (len(errors) == 0), errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Claude Code harness configuration.")
    parser.add_argument("--harness-dir", default=None, help="Path to harness directory.")
    args = parser.parse_args()
    target_dir = Path(args.harness_dir) if args.harness_dir else None
    ok, errors = validate_harness(target_dir)
    if ok:
        print("OK")
        return 0
    for err in errors:
        print(f"ERROR: {err}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())