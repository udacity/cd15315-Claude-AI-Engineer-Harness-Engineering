from __future__ import annotations

import json
from pathlib import Path

import pytest

from system2_orchestration.cli import run_demo, seed_sample_defects
from system2_orchestration.fork import ForkManager
from system2_orchestration.orchestrator import ShiftOrchestrator
from system2_orchestration.recovery import decide_recovery
from system2_orchestration.state_store import HOT_STATE_MAX_BYTES, DefectRecord, TieredStateStore


def _make_store(tmp_path: Path) -> TieredStateStore:
    return TieredStateStore(
        db_path=tmp_path / "test_state.sqlite",
        hot_state_path=tmp_path / "hot_state.json",
    )


# --- 1. Tiered state & SQL slicing tests (9 tests) ---


def test_insert_and_count_defects(tmp_path: Path):
    store = _make_store(tmp_path)
    seed_sample_defects(store)
    assert store.count_all_defects() == 6


def test_query_slice_filters_by_shift_id(tmp_path: Path):
    store = _make_store(tmp_path)
    seed_sample_defects(store)
    rows = store.query_defects_slice("SHIFT-B")
    assert [r["defect_id"] for r in rows] == ["DEF-04", "DEF-05"]


def test_query_slice_filters_by_severity(tmp_path: Path):
    store = _make_store(tmp_path)
    seed_sample_defects(store)
    rows = store.query_defects_slice("SHIFT-A", severities=["CRITICAL"])
    assert [r["defect_id"] for r in rows] == ["DEF-01"]


def test_query_slice_respects_limit(tmp_path: Path):
    store = _make_store(tmp_path)
    seed_sample_defects(store)
    rows = store.query_defects_slice("SHIFT-A", limit=1)
    assert len(rows) == 1


def test_query_slice_empty_for_unknown_shift(tmp_path: Path):
    store = _make_store(tmp_path)
    seed_sample_defects(store)
    assert store.query_defects_slice("SHIFT-NONE") == []


def test_hot_state_written_under_5kb(tmp_path: Path):
    store = _make_store(tmp_path)
    size = store.write_hot_state(
        {
            "run_id": "r1",
            "shift_id": "SHIFT-A",
            "processed_ids": ["DEF-01", "DEF-02"],
            "heartbeat_epoch": 1000.0,
        }
    )
    assert 0 < size < HOT_STATE_MAX_BYTES
    assert store.hot_state_size_bytes() == size


def test_hot_state_rejects_oversized_payload(tmp_path: Path):
    store = _make_store(tmp_path)
    huge_ids = [f"DEFECT-LONG-ID-{i:04d}-{'x' * 80}" for i in range(100)]
    with pytest.raises(ValueError, match="exceeds budget"):
        store.write_hot_state(
            {
                "run_id": "r_huge",
                "shift_id": "SHIFT-A",
                "processed_ids": huge_ids,
                "heartbeat_epoch": 1000.0,
            },
            max_bytes=512,
        )


def test_hot_state_caps_processed_ids_to_last_25(tmp_path: Path):
    store = _make_store(tmp_path)
    ids = [f"D-{i}" for i in range(40)]
    store.write_hot_state({"run_id": "r2", "shift_id": "SHIFT-A", "processed_ids": ids, "heartbeat_epoch": 100.0})
    loaded = store.read_hot_state()
    assert loaded is not None
    assert len(loaded["processed_ids"]) == 25
    assert loaded["processed_ids"][0] == "D-15"


def test_read_hot_state_none_when_missing(tmp_path: Path):
    store = _make_store(tmp_path)
    assert store.read_hot_state() is None


# --- 2. Crash recovery & staleness threshold tests (9 tests) ---


def test_recovery_fresh_when_no_hot_state():
    dec = decide_recovery(None, now_epoch=1000.0, staleness_threshold_seconds=300.0)
    assert dec.mode == "fresh"
    assert dec.age_seconds is None


def test_recovery_resume_when_within_staleness_threshold():
    hot = {"phase": "running", "last_defect_id": "DEF-01", "heartbeat_epoch": 900.0}
    dec = decide_recovery(hot, now_epoch=1100.0, staleness_threshold_seconds=300.0)
    assert dec.mode == "resume"
    assert dec.age_seconds == pytest.approx(200.0)
    assert dec.resume_from_defect_id == "DEF-01"


def test_recovery_resume_at_exact_staleness_boundary():
    hot = {"phase": "running", "last_defect_id": "DEF-01", "heartbeat_epoch": 700.0}
    dec = decide_recovery(hot, now_epoch=1000.0, staleness_threshold_seconds=300.0)
    assert dec.mode == "resume"


def test_recovery_fresh_when_stale_beyond_threshold():
    hot = {"phase": "running", "last_defect_id": "DEF-01", "heartbeat_epoch": 500.0}
    dec = decide_recovery(hot, now_epoch=1000.0, staleness_threshold_seconds=300.0)
    assert dec.mode == "fresh"
    assert dec.age_seconds == pytest.approx(500.0)


def test_recovery_fresh_when_prior_run_completed():
    hot = {"phase": "completed", "last_defect_id": "DEF-03", "heartbeat_epoch": 990.0}
    dec = decide_recovery(hot, now_epoch=1000.0, staleness_threshold_seconds=300.0)
    assert dec.mode == "fresh"


def test_recovery_fresh_when_heartbeat_missing():
    hot = {"phase": "running", "last_defect_id": "DEF-01"}
    dec = decide_recovery(hot, now_epoch=1000.0)
    assert dec.mode == "fresh"


def test_orchestrator_crash_then_warm_resume(tmp_path: Path):
    store = _make_store(tmp_path)
    seed_sample_defects(store)
    orch = ShiftOrchestrator(store=store, staleness_threshold_seconds=300.0)

    r1 = orch.run_shift(
        run_id="run_crash",
        shift_id="SHIFT-A",
        now_epoch=1000.0,
        simulate_crash_after=1,
    )
    assert r1["status"] == "crashed"
    assert r1["processed_defect_ids"] == ["DEF-01"]

    r2 = orch.run_shift(
        run_id="run_resume",
        shift_id="SHIFT-A",
        now_epoch=1120.0,  # 120s <= 300s
    )
    assert r2["recovery_mode"] == "resume"
    assert r2["status"] == "completed"
    assert r2["processed_defect_ids"] == ["DEF-01", "DEF-02", "DEF-03"]


def test_orchestrator_stale_checkpoint_starts_fresh(tmp_path: Path):
    store = _make_store(tmp_path)
    seed_sample_defects(store)
    orch = ShiftOrchestrator(store=store, staleness_threshold_seconds=60.0)

    orch.run_shift(run_id="r_old", shift_id="SHIFT-A", now_epoch=1000.0, simulate_crash_after=1)
    r_stale = orch.run_shift(run_id="r_new", shift_id="SHIFT-A", now_epoch=1500.0)
    assert r_stale["recovery_mode"] == "fresh"


def test_orchestrator_reports_slice_vs_total_db_count(tmp_path: Path):
    store = _make_store(tmp_path)
    seed_sample_defects(store)
    orch = ShiftOrchestrator(store=store)
    res = orch.run_shift(
        run_id="r_slice",
        shift_id="SHIFT-A",
        now_epoch=2000.0,
        severities=["CRITICAL"],
    )
    assert res["sliced_defects_count"] == 1
    assert res["total_historical_defects_in_db"] == 6


# --- 3. Fork isolation tests (8 tests) ---


def test_create_and_retrieve_fork():
    fm = ForkManager()
    session = fm.create_fork("f1", {"run_id": "r1", "counts": {"total": 2}}, "Hyp A")
    assert session.fork_id == "f1"
    assert fm.get_fork("f1").hypothesis == "Hyp A"


def test_duplicate_fork_id_raises():
    fm = ForkManager()
    fm.create_fork("dup", {"run_id": "r1"}, "H1")
    with pytest.raises(ValueError, match="already exists"):
        fm.create_fork("dup", {"run_id": "r1"}, "H2")


def test_unknown_fork_id_raises():
    fm = ForkManager()
    with pytest.raises(KeyError):
        fm.get_fork("missing")


def test_fork_scratchpad_isolated_between_forks():
    fm = ForkManager()
    base = {"run_id": "r1", "counts": {"total": 1, "critical": 1}}
    fm.create_fork("fork_1", base, "Hypothesis 1")
    fm.create_fork("fork_2", base, "Hypothesis 2")

    fm.record_finding("fork_1", "suspect", "auth-service", note="Token TTL mismatch")
    assert "suspect" not in fm.get_fork("fork_2").scratchpad


def test_mutating_parent_state_after_fork_does_not_alter_snapshot():
    fm = ForkManager()
    parent = {"run_id": "r1", "counts": {"total": 1}}
    fork = fm.create_fork("f_snap", parent, "Snapshot check")
    parent["counts"]["total"] = 999
    assert fork.snapshot_state["counts"]["total"] == 1


def test_mutating_fork_snapshot_does_not_alter_parent():
    fm = ForkManager()
    parent = {"run_id": "r1", "items": ["a"]}
    fork = fm.create_fork("f_mut", parent, "Mutation check")
    fork.snapshot_state["items"].append("b")
    assert parent["items"] == ["a"]


def test_fork_notes_recorded():
    fm = ForkManager()
    fm.create_fork("f_notes", {"run_id": "r1"}, "Notes check")
    fm.record_finding("f_notes", "step", 1, note="Checked logs")
    assert fm.get_fork("f_notes").notes == ["Checked logs"]


def test_list_forks_returns_created_ids():
    fm = ForkManager()
    fm.create_fork("a", {"run_id": "r1"}, "H1")
    fm.create_fork("b", {"run_id": "r1"}, "H2")
    assert fm.list_forks() == ["a", "b"]


# --- 4. End-to-end & CLI artifact tests (7 tests) ---


def test_run_demo_writes_shift_run_json(tmp_path: Path):
    out = run_demo(artifacts_dir=tmp_path)
    path = tmp_path / "shift_run.json"
    assert path.exists()
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert loaded["shift_run"]["run_id"] == out["shift_run"]["run_id"]


def test_run_demo_hot_state_under_5kb(tmp_path: Path):
    out = run_demo(artifacts_dir=tmp_path)
    assert 0 < out["shift_run"]["hot_state_bytes"] < 5120


def test_run_demo_uses_sql_slice_not_all_records(tmp_path: Path):
    out = run_demo(artifacts_dir=tmp_path)
    s = out["shift_run"]
    assert s["sliced_defects_count"] < s["total_historical_defects_in_db"]


def test_run_demo_forks_stay_isolated(tmp_path: Path):
    out = run_demo(artifacts_dir=tmp_path)
    f_a = out["forks_isolated"]["fork_a_scratchpad"]
    f_b = out["forks_isolated"]["fork_b_scratchpad"]
    assert f_a["root_cause"] != f_b["root_cause"]


def test_custom_defect_record_insertion(tmp_path: Path):
    store = _make_store(tmp_path)
    store.insert_defects(
        [DefectRecord("X-1", "S-Z", "HIGH", "net", "Packet loss", "2026-12-21T00:00:00Z")]
    )
    assert len(store.query_defects_slice("S-Z")) == 1


def test_orchestrator_default_fork_manager_initialized(tmp_path: Path):
    store = _make_store(tmp_path)
    orch = ShiftOrchestrator(store=store)
    assert orch.fork_manager is not None


def test_hot_state_file_exists_after_run(tmp_path: Path):
    run_demo(artifacts_dir=tmp_path)
    assert (tmp_path / "hot_state.json").exists()