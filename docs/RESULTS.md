# Experiment protocol and recorded results

## Scope and provenance

This repository contains an assistant-supported educational synthetic proof of concept for **Integrating Model-Driven Engineering with Agile for Secure Software Delivery**. Its executable subject is a Python authorization decision function for fictional vehicle listings and reservations. No employer code, data, infrastructure or industrial observation is used.

The JSON model, generator, manual reference cases and handwritten implementation are distinct artifacts. They share one assisted project design. Separate encoding reduces direct evaluator circularity but does not provide blinded independent authorship or external validation.

## Reproduction

From the repository root, using Python 3.10 or later with its standard library:

```powershell
python run_experiment.py
python run_experiment.py --gate --artifact generated_cases.json
python verify_prototype.py
```

The first command recreates generated cases and the main evidence files. The second returns exit code `0` for the correct implementation and matching artifact. The third runs additional robustness and CLI checks. Rerunning replaces local output files; retain a copy first when comparing a historical run.

An intentional guard omission is an expected negative check:

```powershell
python run_experiment.py --gate --fault M04_update_owner
```

It must return exit code `1`. Other negative examples include `--model fixtures/missing_story.json`, `--model fixtures/contradictory_authentication.json` and `--artifact fixtures/altered_generated_cases.json`.

## Model and transformation

`model.json` contains **nine SEC requirements linked to four US story identifiers**. Each requirement declares applicable operations and a disjunction of conjunctions through its `any` clauses. All requirements applicable to a request must hold for an allowed decision. The generator enumerates the declared Cartesian domains and records expected outcomes, applicable requirements and violated requirements without calling `service.py`.

| Operation | Roles | Authenticated | Same tenant | Owner match | States | Generated cases |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Update listing | 3 | 2 | 2 | 2 | 1 | 24 |
| Reserve listing | 3 | 2 | 2 | 2 | 2 | 48 |
| Cancel reservation | 3 | 2 | 2 | 2 | 2 | 48 |
| **Total** | | | | | | **120** |

The contexts are unique by operation and input combination. They contain **7 allowed and 113 denied** decisions. Boolean inputs abstract authentication, tenant resolution and ownership resolution; those mechanisms themselves are outside the implementation.

## Reference decisions and suite selection

`manual_oracle.csv` specifies **24** expected decisions directly. It is not produced by the model interpreter. Generated decisions agree with all **24/24** reference decisions for the same inputs. The remaining 96 generated contexts do not each have a separately handwritten reference expectation.

The comparison uses the same intended implementation and the same nine one-guard mutants for all three suites:

1. `manual_24` includes all 24 reference cases: 5 allow and 19 deny.
2. `model_budget_24` selects one isolated negative witness per requirement, then every allowed context, then fills the remaining budget in stable generated order: 7 allow and 17 deny. Selection does not read observed mutant outcomes.
3. `model_full_120` includes the entire finite generated domain: 7 allow and 113 deny.

Equal test count controls only the size of the two 24-case suites. Their compositions differ, and no measured authoring or maintenance cost is available. The full suite is not an equal-cost comparison.

## Recorded suite outcomes

| Suite | Tests | Allow / deny | Intended implementation passes | Mutants detected |
| --- | ---: | ---: | ---: | ---: |
| `manual_24` | 24 | 5 / 19 | 24 / 24 | 9 / 9 |
| `model_budget_24` | 24 | 7 / 17 | 24 / 24 | 9 / 9 |
| `model_full_120` | 120 | 7 / 113 | 120 / 120 | 9 / 9 |

There is **no observed detection advantage over the manual boundary suite**. Every mutant removes the guard corresponding to one requirement, and the budgeted generated suite includes an isolated negative witness for that requirement. Complete detection is therefore expected by construction for this selected defect set. It is a check of the transformation and guard correspondence, not an independent estimate of effectiveness against unknown faults.

| Mutant | Requirement | Omitted guard | Mismatches in the full 120-case suite |
| --- | --- | --- | ---: |
| `M01_authentication` | SEC-01 | Authentication | 7 |
| `M02_tenant` | SEC-02 | Tenant equality | 7 |
| `M03_update_role` | SEC-03 | Seller/administrator update role | 1 |
| `M04_update_owner` | SEC-04 | Seller listing ownership | 1 |
| `M05_reserve_role` | SEC-05 | Buyer reservation role | 2 |
| `M06_reserve_state` | SEC-06 | Active listing state | 1 |
| `M07_self_reservation` | SEC-07 | Restriction on reserving own listing | 1 |
| `M08_cancel_owner_role` | SEC-08 | Cancellation role and ownership | 3 |
| `M09_cancel_state` | SEC-09 | Pending reservation state | 3 |

These mismatch counts are overlapping behavioral observations across deliberately defective variants. They are not counts of distinct discovered production vulnerabilities.

## Model checks, gate and traceability

The model validator rejects **4/4** recorded invalid fixtures:

| Fixture | Changed condition | Recorded outcome |
| --- | --- | --- |
| `missing_story` | Missing story mapping | Rejected |
| `missing_test_artifact` | Missing test-artifact mapping | Rejected |
| `contradictory_authentication` | Authentication expectation reversed against reference cases | Rejected |
| `tenant_policy_drift` | Tenant restriction relaxed against reference cases | Rejected |

The correct implementation passes the gate. All **9/9** intentionally faulty implementations fail it. An altered generated-test artifact is rejected when compared with regeneration.

The trace manifest maps **9/9** declared requirements to story IDs, implementation and generated-test files, applicable cases, allowed witnesses and isolated negative witnesses. This is **file-level structural completeness for the declared model**, partly guaranteed by construction. It does not establish semantic completeness, line-level implementation coverage or completeness of a real application's security requirements.

Hashes identify the model snapshot and source artifacts used in the recorded run. They are not signatures. The gate checks model consistency, behavior and generated-test-artifact drift; it does not authenticate historical saved manifests, summaries or raw CSV rows.

## Additional robustness verification

`verify_prototype.py` records **23 structural/hash checks and 7 real CLI exit-code checks**, all passing. They cover selected malformed model structures, unsupported values and operators, invalid Boolean types, unsafe or missing artifact paths, artifact identity and expected CLI behavior. These 30 checks are reported separately from the four main invalid-model fixtures and from authorization mutation detection.

## Evidence inventory

| Artifact | Contents |
| --- | --- |
| [`../results/summary.json`](../results/summary.json) | Aggregate counts, Python runtime and fixture outcomes |
| [`../results/outcomes.csv`](../results/outcomes.csv) | 1,680 raw decision executions |
| [`../results/manifest.json`](../results/manifest.json) | Artifact identifiers and nine requirement-to-file trace links |
| [`../results/verification.json`](../results/verification.json) | Additional structural and CLI check results |
| [`../manual_oracle.csv`](../manual_oracle.csv) | 24 separately encoded expected decisions |
| [`../generated_cases.json`](../generated_cases.json) | 120 generated contexts and policy obligations |

The raw execution count is `(24 + 24 + 120) × (1 correct implementation + 9 mutants) = 1,680`. These dependent executions over one synthetic problem are not 1,680 independent subjects. Repeating a deterministic run checks reproducibility; it does not increase the number of evaluated systems. Results are descriptive, with no sampling-based significance claim.

## Screenshots

The images are views of local executed results. The JSON and CSV files remain the source for recalculation.

![Experiment results](screenshots/01-experiment-results.jpg)

![Additional verification results](screenshots/02-verification.jpg)

![Correct and intentionally failing release-gate checks](screenshots/03-release-gate.jpg)

## Interpretation and remaining work

The artifact demonstrates deterministic generation, inspectable policy-to-test links and rejection of specified inconsistencies within a small finite authorization domain. It does not measure development effort, sprint overhead, industrial adoption, incident reduction, vulnerability density or deployment readiness.

A subsequent study should introduce an actual HTTP/persistence integration, independently specified requirements, reviewers who do not inspect the generator when deriving selected expected decisions, additional defect operators and multiple comparable maintenance tasks. Human effort and model evolution must be measured before drawing conclusions about Agile delivery costs or industrial security outcomes.
