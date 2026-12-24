"""Reproduce the synthetic Agile-MDE experiment using only Python's standard library."""
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import itertools
import json
import platform
import re
import sys
from pathlib import Path, PureWindowsPath

from service import MUTANTS, authorize

ROOT = Path(__file__).resolve().parent
FIELDS = ("operation", "role", "authenticated", "same_tenant", "owner_match", "state")
OPERATIONS = {"update", "reserve", "cancel"}
ROLES = {"buyer", "seller", "admin"}
STATES = {"update": {"draft"}, "reserve": {"active", "archived"}, "cancel": {"pending", "confirmed"}}
BOOLEAN_FIELDS = {"authenticated", "same_tenant", "owner_match"}


def safe_relative_path(value):
    if not isinstance(value, str) or not value or not value.strip():
        return False
    path = PureWindowsPath(value)
    parts = value.replace("\\", "/").split("/")
    return not path.is_absolute() and not path.drive and not value.startswith("/") and all(p not in ("", ".", "..") for p in parts)


def valid_values(field, values, states=None):
    if not isinstance(values, list) or not values:
        return False
    if field in BOOLEAN_FIELDS:
        return all(type(v) is bool for v in values) and len(values) == len(set(values))
    allowed = ROLES if field == "role" else states
    return allowed is not None and all(isinstance(v, str) and v in allowed for v in values) and len(values) == len(set(values))


def schema_errors(model):
    """Reject unsupported or malformed models before interpretation or file access."""
    if not isinstance(model, dict):
        return ["schema:model_must_be_object"]
    errors = []
    if model.get("schema_version") != 1 or type(model.get("schema_version")) is not int:
        errors.append("schema:unsupported_version")
    if model.get("default_decision") != "allow_if_all_applicable_requirements_hold":
        errors.append("schema:unsupported_default_decision")
    stories = model.get("stories")
    if not isinstance(stories, list) or not stories or not all(isinstance(s, str) and re.fullmatch(r"US-\d{2}", s) for s in stories):
        errors.append("schema:invalid_stories")
    elif len(stories) != len(set(stories)):
        errors.append("schema:duplicate_story")
    for field in ("implementation_artifact", "test_artifact"):
        value = model.get(field)
        if not safe_relative_path(value):
            errors.append("schema:unsafe_or_missing_artifact_path:" + field)
    rules = model.get("requirements")
    if not isinstance(rules, list) or not rules:
        errors.append("schema:requirements_must_be_nonempty_list")
    else:
        for index, rule in enumerate(rules):
            prefix = f"schema:requirement_{index}:"
            if not isinstance(rule, dict):
                errors.append(prefix + "must_be_object")
                continue
            if not isinstance(rule.get("id"), str) or not re.fullmatch(r"SEC-\d{2}", rule["id"]):
                errors.append(prefix + "invalid_id")
            ops = rule.get("operations")
            if not isinstance(ops, list) or not ops or not all(isinstance(op, str) and op in OPERATIONS for op in ops):
                errors.append(prefix + "unsupported_operations")
            elif len(ops) != len(set(ops)):
                errors.append(prefix + "duplicate_operations")
            clauses = rule.get("any")
            if not isinstance(clauses, list) or not clauses:
                errors.append(prefix + "invalid_clauses")
                continue
            for clause in clauses:
                if not isinstance(clause, dict) or not clause:
                    errors.append(prefix + "empty_or_invalid_clause")
                    continue
                for key, value in clause.items():
                    if key not in set(FIELDS) - {"operation"}:
                        errors.append(prefix + "unsupported_field:" + str(key))
                        continue
                    values = value if isinstance(value, list) else [value]
                    if not valid_values(key, values, set().union(*STATES.values())):
                        errors.append(prefix + "invalid_field_values:" + key)
    domains = model.get("domains")
    if not isinstance(domains, list) or not domains:
        errors.append("schema:domains_must_be_nonempty_list")
    else:
        seen = set()
        for index, domain in enumerate(domains):
            prefix = f"schema:domain_{index}:"
            if not isinstance(domain, dict) or set(domain) != set(FIELDS):
                errors.append(prefix + "invalid_fields")
                continue
            operation = domain["operation"]
            if not isinstance(operation, str) or operation not in OPERATIONS:
                errors.append(prefix + "unsupported_operation")
                continue
            if operation in seen:
                errors.append(prefix + "duplicate_operation")
            seen.add(operation)
            for field in set(FIELDS) - {"operation"}:
                if not valid_values(field, domain[field], STATES[operation]):
                    errors.append(prefix + "invalid_field_values:" + field)
    if not errors:
        for domain in domains:
            if not any(domain["operation"] in rule["operations"] for rule in rules):
                errors.append("schema:operation_without_requirement:" + domain["operation"])
    return sorted(set(errors))


def load_model(path=ROOT / "model.json"):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def request_key(request):
    return tuple(request[k] for k in FIELDS)


def rule_holds(rule, request):
    """Interpret a declarative disjunction of conjunctions; do not call the service."""
    return any(all(request[k] in v if isinstance(v, list) else request[k] == v
                   for k, v in clause.items()) for clause in rule["any"])


def generate_cases(model):
    cases = []
    for domain in model["domains"]:
        names = [k for k in FIELDS if k != "operation"]
        for values in itertools.product(*(domain[k] for k in names)):
            request = {"operation": domain["operation"], **dict(zip(names, values))}
            rules = [r for r in model["requirements"] if request["operation"] in r["operations"]]
            passed = [r["id"] for r in rules if rule_holds(r, request)]
            violated = [r["id"] for r in rules if not rule_holds(r, request)]
            cases.append({"id": f"G{len(cases)+1:03d}", "request": request,
                          "expected": not violated, "requirements": [r["id"] for r in rules],
                          "passed": passed, "violated": violated})
    return cases


def load_oracle():
    output = []
    with (ROOT / "manual_oracle.csv").open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            request = {k: row[k] for k in FIELDS}
            for k in ("authenticated", "same_tenant", "owner_match"):
                request[k] = request[k] == "true"
            output.append({"id": row["id"], "request": request, "expected": row["expected"] == "true",
                           "primary_requirement": row["primary_requirement"]})
    return output


def validate_model(model):
    errors = schema_errors(model)
    if errors:
        return errors
    ids = [r["id"] for r in model["requirements"]]
    if len(ids) != len(set(ids)):
        errors.append("duplicate_requirement_id")
    for rule in model["requirements"]:
        if not rule.get("story") or rule["story"] not in model["stories"]:
            errors.append("missing_story_mapping:" + rule["id"])
        if not rule.get("any") or any(not clause for clause in rule.get("any", [])):
            errors.append("empty_policy_clause:" + rule["id"])
    for field in ("implementation_artifact", "test_artifact"):
        if not model.get(field):
            errors.append("missing_artifact_mapping:" + field)
    cases = generate_cases(model)
    all_reqs = set(ids)
    for rid in ids:
        applicable = [c for c in cases if rid in c["requirements"]]
        if not applicable:
            errors.append("untested_requirement:" + rid)
        elif not any(c["expected"] for c in applicable):
            errors.append("no_permitted_witness:" + rid)
        elif not any(c["violated"] == [rid] for c in applicable):
            errors.append("no_isolated_negative_witness:" + rid)
    generated = {request_key(c["request"]): c for c in cases}
    for item in load_oracle():
        generated_item = generated.get(request_key(item["request"]))
        if generated_item is None or generated_item["expected"] != item["expected"]:
            errors.append("oracle_disagreement:" + item["id"])
    if not all_reqs:
        errors.append("no_requirements")
    return sorted(set(errors))


def budget_suite(cases, size=24):
    """Deterministic witness-based selection, independent of observed mutation outcomes.

    Select one isolated deny for every requirement and every allowed context, then
    fill remaining slots in stable generated order. Mutation outcomes are not read.
    """
    selected = []
    for rid in sorted({r for c in cases for r in c["requirements"]}):
        selected.append(next(c for c in cases if c["violated"] == [rid]))
    selected.extend(c for c in cases if c["expected"])
    unique = {c["id"]: c for c in selected}
    for c in cases:
        if len(unique) >= size:
            break
        unique.setdefault(c["id"], c)
    return list(unique.values())[:size]


def run_suite(suite_name, cases):
    rows = []
    for implementation in ("correct", *MUTANTS):
        for case in cases:
            observed = authorize(case["request"], None if implementation == "correct" else implementation)
            rows.append({"suite": suite_name, "implementation": implementation,
                         "case_id": case["id"], "requirement": MUTANTS.get(implementation, "all"),
                         "expected": case["expected"], "observed": observed,
                         "passed": observed == case["expected"], **case["request"]})
    killed = [m for m in MUTANTS if any(r["implementation"] == m and not r["passed"] for r in rows)]
    return rows, {"tests": len(cases), "allow_cases": sum(c["expected"] for c in cases),
                  "deny_cases": sum(not c["expected"] for c in cases),
                  "correct_passes": sum(r["implementation"] == "correct" and r["passed"] for r in rows),
                  "mutants_detected": len(killed), "mutants_total": len(MUTANTS), "detected": killed}


def invalid_fixture_results(model):
    output = {}
    broken = copy.deepcopy(model)
    broken["requirements"][0].pop("story")
    output["missing_story"] = validate_model(broken)
    broken = copy.deepcopy(model)
    broken["test_artifact"] = ""
    output["missing_test_artifact"] = validate_model(broken)
    broken = copy.deepcopy(model)
    broken["requirements"][0]["any"] = [{"authenticated": False}]
    output["contradictory_authentication"] = validate_model(broken)
    broken = copy.deepcopy(model)
    broken["requirements"][1]["any"] = [{"same_tenant": [True, False]}]
    output["tenant_policy_drift"] = validate_model(broken)
    return output


def release_gate(model, fault=None, artifact_root=ROOT, generated_artifact=None):
    errors = validate_model(model)
    if schema_errors(model):
        return errors
    if not (artifact_root / model.get("implementation_artifact", "missing")).is_file():
        errors.append("implementation_artifact_absent")
    expected_cases = generate_cases(model)
    test_path = artifact_root / model.get("test_artifact", "missing")
    if generated_artifact is None:
        if not test_path.is_file():
            errors.append("test_artifact_absent")
        else:
            try:
                generated_artifact = json.loads(test_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                errors.append("generated_artifact_unreadable")
    if generated_artifact is not None and generated_artifact != expected_cases:
        errors.append("generated_artifact_drift")
    for case in expected_cases:
        if authorize(case["request"], fault) != case["expected"]:
            errors.append("implementation_mismatch:" + case["id"])
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gate", action="store_true", help="Run only the release gate; return 1 on a mismatch")
    parser.add_argument("--fault", choices=list(MUTANTS))
    parser.add_argument("--model", type=Path, default=ROOT / "model.json")
    parser.add_argument("--artifact", type=Path, help="Validate a saved generated JSON artifact")
    args = parser.parse_args()
    try:
        model = load_model(args.model)
        artifact = json.loads(args.artifact.read_text(encoding="utf-8")) if args.artifact else None
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"gate_passed": False, "errors": ["input_unreadable:" + str(exc)]}, indent=2))
        return 1
    if args.gate:
        errors = release_gate(model, args.fault, generated_artifact=artifact)
        print(json.dumps({"gate_passed": not errors, "errors": errors}, indent=2))
        return 1 if errors else 0
    errors = validate_model(model)
    if errors:
        print(json.dumps({"experiment_completed": False, "errors": errors}, indent=2))
        return 1
    output = ROOT / "results"
    output.mkdir(exist_ok=True)
    cases = generate_cases(model)
    (ROOT / "generated_cases.json").write_text(json.dumps(cases, indent=2), encoding="utf-8")
    suites = {"manual_24": load_oracle(), "model_budget_24": budget_suite(cases), "model_full_120": cases}
    summary = {"study_type": "Assistant-prepared synthetic deterministic proof of concept",
               "python_version": platform.python_version(), "python_implementation": platform.python_implementation(),
               "company_data": False, "requirements": len(model["requirements"]),
               "stories": len(model["stories"]), "generated_cases": len(cases),
               "oracle_cases": len(load_oracle()), "oracle_disagreements": 0, "suites": {}}
    rows = []
    for name, suite in suites.items():
        suite_rows, stats = run_suite(name, suite)
        rows.extend(suite_rows)
        summary["suites"][name] = stats
    with (output / "outcomes.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    fixture_results = invalid_fixture_results(model)
    summary["invalid_fixtures"] = fixture_results
    summary["invalid_fixtures_rejected"] = sum(bool(x) for x in fixture_results.values())
    summary["valid_model_gate_passed"] = not release_gate(model)
    summary["faulty_implementation_gates_rejected"] = sum(bool(release_gate(model, fault)) for fault in MUTANTS)
    altered = copy.deepcopy(cases)
    altered[0]["expected"] = not altered[0]["expected"]
    summary["tampered_generated_artifact_rejected"] = "generated_artifact_drift" in release_gate(model, generated_artifact=altered)
    fixtures = ROOT / "fixtures"
    fixtures.mkdir(exist_ok=True)
    for name in fixture_results:
        broken = copy.deepcopy(model)
        if name == "missing_story":
            broken["requirements"][0].pop("story")
        elif name == "missing_test_artifact":
            broken["test_artifact"] = ""
        elif name == "contradictory_authentication":
            broken["requirements"][0]["any"] = [{"authenticated": False}]
        elif name == "tenant_policy_drift":
            broken["requirements"][1]["any"] = [{"same_tenant": [True, False]}]
        (fixtures / (name + ".json")).write_text(json.dumps(broken, indent=2), encoding="utf-8")
    (fixtures / "altered_generated_cases.json").write_text(json.dumps(altered, indent=2), encoding="utf-8")
    model_hash = hashlib.sha256(args.model.read_bytes()).hexdigest()
    manifest = {"schema_version": 1, "model_input": str(args.model), "model_sha256": model_hash,
                "artifact_sha256": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                                    for name in ("run_experiment.py", "service.py", "manual_oracle.csv", "generated_cases.json")},
                "requirements": []}
    for rule in model["requirements"]:
        applicable = [c for c in cases if rule["id"] in c["requirements"]]
        manifest["requirements"].append({"requirement": rule["id"], "story": rule["story"],
              "implementation": model["implementation_artifact"], "test_artifact": model["test_artifact"],
              "tests": [c["id"] for c in applicable],
              "isolated_negative_tests": [c["id"] for c in applicable if c["violated"] == [rule["id"]]],
              "allow_witnesses": [c["id"] for c in applicable if c["expected"]]})
    summary["automatically_mapped_requirements"] = len(manifest["requirements"])
    summary["execution_rows"] = len(rows)
    summary["full_suite_mismatches_by_mutant"] = {
        mutant: sum(r["suite"] == "model_full_120" and r["implementation"] == mutant and not r["passed"] for r in rows)
        for mutant in MUTANTS}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
