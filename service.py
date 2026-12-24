"""Handwritten synthetic service, independent of the JSON model evaluator.

This is a pure authorization function, not a production API or a real company system.
The optional fault removes exactly one local guard for mutation experiments.
"""

MUTANTS = {
    "M01_authentication": "SEC-01",
    "M02_tenant": "SEC-02",
    "M03_update_role": "SEC-03",
    "M04_update_owner": "SEC-04",
    "M05_reserve_role": "SEC-05",
    "M06_reserve_state": "SEC-06",
    "M07_self_reservation": "SEC-07",
    "M08_cancel_owner_role": "SEC-08",
    "M09_cancel_state": "SEC-09",
}


def authorize(request, fault=None):
    if fault not in (None, *MUTANTS):
        raise ValueError("Unknown fault")
    if not request["authenticated"] and fault != "M01_authentication":
        return False
    if not request["same_tenant"] and fault != "M02_tenant":
        return False
    role = request["role"]
    operation = request["operation"]
    if operation == "update":
        if role not in ("seller", "admin") and fault != "M03_update_role":
            return False
        if role != "admin" and not request["owner_match"] and fault != "M04_update_owner":
            return False
        return True
    if operation == "reserve":
        if role != "buyer" and fault != "M05_reserve_role":
            return False
        if request["state"] != "active" and fault != "M06_reserve_state":
            return False
        if request["owner_match"] and fault != "M07_self_reservation":
            return False
        return True
    if operation == "cancel":
        if (role != "admin" and not (role == "buyer" and request["owner_match"])) and fault != "M08_cancel_owner_role":
            return False
        if request["state"] != "pending" and fault != "M09_cancel_state":
            return False
        return True
    return False
