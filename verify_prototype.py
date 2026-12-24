"""Focused structural and CLI checks, separate from the reported four model fixtures."""
import copy
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import run_experiment as experiment

ROOT = Path(__file__).resolve().parent


def main():
    model = experiment.load_model()
    variants = {}
    broken = copy.deepcopy(model)
    broken["domains"][0]["operation"] = "export"
    variants["unsupported_operation"] = broken
    broken = copy.deepcopy(model)
    broken["domains"][0]["role"] = ["superuser"]
    variants["unsupported_role"] = broken
    broken = copy.deepcopy(model)
    broken["domains"][0]["state"] = ["pending"]
    variants["wrong_operation_state"] = broken
    broken = copy.deepcopy(model)
    broken["domains"][0]["authenticated"] = [1]
    variants["non_boolean_authentication"] = broken
    broken = copy.deepcopy(model)
    broken["domains"][0].pop("state")
    variants["missing_domain_field"] = broken
    broken = copy.deepcopy(model)
    broken["requirements"][0]["operations"] = []
    variants["empty_requirement_operations"] = broken
    broken = copy.deepcopy(model)
    broken["requirements"][0]["any"] = [{"unknown_field": True}]
    variants["unknown_clause_field"] = broken
    broken = copy.deepcopy(model)
    broken["requirements"][0]["any"] = [{"role": {"operator": "anything"}}]
    variants["unsupported_operator"] = broken
    broken = copy.deepcopy(model)
    broken.pop("requirements")
    variants["missing_requirements"] = broken
    broken = copy.deepcopy(model)
    broken["default_decision"] = "allow"
    variants["unsupported_default"] = broken
    for name, path in (("parent_path", "../service.py"), ("absolute_path", "/service.py"),
                       ("windows_absolute_path", "C:\\service.py"), ("windows_drive_relative_path", "C:service.py")):
        broken = copy.deepcopy(model)
        broken["implementation_artifact"] = path
        variants[name] = broken
    for name, value in (("artifact_empty_list", []), ("artifact_zero", 0),
                        ("artifact_false", False), ("artifact_null", None),
                        ("artifact_empty_string", "")):
        broken = copy.deepcopy(model)
        broken["implementation_artifact"] = value
        variants[name] = broken
    variants["non_object_model"] = []
    checks = {}
    for name, broken in variants.items():
        errors = experiment.validate_model(broken)
        checks[name] = bool(errors)
        assert errors, name
        assert experiment.release_gate(broken), name
    with tempfile.TemporaryDirectory() as temporary:
        errors = experiment.release_gate(model, artifact_root=Path(temporary))
        checks["missing_artifact_files"] = "implementation_artifact_absent" in errors and "test_artifact_absent" in errors
        assert checks["missing_artifact_files"]
        cases = [([], 0), (["--fault", "M04_update_owner"], 1),
                 (["--model", str(ROOT / "fixtures" / "missing_story.json")], 1),
                 (["--model", str(ROOT / "fixtures" / "contradictory_authentication.json")], 1),
                 (["--artifact", str(ROOT / "fixtures" / "altered_generated_cases.json")], 1),
                 (["--model", str(Path(temporary) / "missing.json")], 1)]
        malformed = Path(temporary) / "invalid.json"
        malformed.write_text("{", encoding="utf-8")
        cases.append((["--model", str(malformed)], 1))
        cli = []
        for arguments, expected in cases:
            completed = subprocess.run([sys.executable, str(ROOT / "run_experiment.py"), "--gate", *arguments], capture_output=True, text=True)
            assert completed.returncode == expected, (arguments, completed.returncode, completed.stdout, completed.stderr)
            response = json.loads(completed.stdout)
            assert response["gate_passed"] == (expected == 0)
            cli.append({"arguments": arguments, "expected_exit_code": expected, "actual_exit_code": completed.returncode})
    manifest = json.loads((ROOT / "results" / "manifest.json").read_text(encoding="utf-8"))
    checks["model_hash_matches_input"] = manifest["model_sha256"] == hashlib.sha256((ROOT / "model.json").read_bytes()).hexdigest()
    assert checks["model_hash_matches_input"]
    for name, digest in manifest["artifact_sha256"].items():
        assert digest == hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), name
    checks["artifact_hashes_match_files"] = True
    report = {"structural_checks": checks, "structural_checks_passed": sum(checks.values()),
              "cli_checks": cli, "cli_checks_passed": len(cli)}
    (ROOT / "results" / "verification.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
