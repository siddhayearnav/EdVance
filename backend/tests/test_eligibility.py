from app.eligibility.engine import Metric, emi, evaluate_rules, summarise
from tests.conftest import login, new_client


def _rule(code, metric, op, value=None, when=None):
    cfg = {"metric": metric, "operator": op}
    if value is not None:
        cfg["value"] = value
    if when:
        cfg["when"] = when
    return {"id": code, "code": code, "name": code, "category": "test", "severity": "high", "config": cfg}


def test_rule_outcomes_pass_fail_unresolved_not_applicable():
    metrics = {"academic_percentage": Metric(72.5, "marksheet"), "foir": Metric(0.62, "computed"), "credit_score": Metric(None, "no consent"),
               "collateral_required": Metric(False, "x"), "collateral_coverage": Metric(0.0, "x"), "applicant_age": Metric(22, "form")}
    rules = [
        _rule("acad", "academic_percentage", "gte", 60),
        _rule("foir", "foir", "lte", 0.5),
        _rule("credit", "credit_score", "gte", 650),
        _rule("coll", "collateral_coverage", "gte", 1, when={"field": "collateral_required", "op": "truthy"}),
        _rule("age", "applicant_age", "between", [16, 35]),
        _rule("bad", "does_not_exist", "gte", 1),
    ]
    out = {r["code"]: r["outcome"] for r in evaluate_rules(rules, metrics)}
    assert out == {"acad": "passed", "foir": "failed", "credit": "unresolved", "coll": "not_applicable", "age": "passed", "bad": "unresolved"}
    outcome, p, f, u = summarise(evaluate_rules(rules, metrics))
    assert outcome == "DOES_NOT_MEET" and (p, f, u) == (2, 1, 2)
    outcome, *_ = summarise(evaluate_rules(rules[:1] + rules[4:5], metrics))
    assert outcome == "MEETS_CRITERIA"


def test_emi_formula():
    assert round(emi(1000000, 9.5, 120)) == 12940
    assert emi(120000, 0, 12) == 10000


def test_admin_rule_management(client):
    admin = login(new_client(), "admin@edvance-demo.in")
    bad = admin.post("/api/admin/rules", json={"code": "x_rule", "name": "Bad rule", "category": "academic", "config": {"metric": "nope", "operator": "gte", "value": 1}})
    assert bad.status_code == 400, bad.text
    r = admin.post("/api/admin/rules", json={"code": "min_pct_70", "name": "70% minimum", "category": "academic", "severity": "high",
                                              "config": {"metric": "academic_percentage", "operator": "gte", "value": 70}})
    assert r.status_code == 201
    rid = r.json()["id"]
    r = admin.put(f"/api/admin/rules/{rid}", json={**r.json(), "loan_product_id": None, "is_active": False, "config": {"metric": "academic_percentage", "operator": "gte", "value": 75}})
    assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["is_active"] is False
    logs = admin.get("/api/admin/audit-logs", params={"action": "admin.rule"}).json()
    assert logs["total"] == 2
    mgr = login(new_client(), "manager@edvance-demo.in")
    assert mgr.post("/api/admin/rules", json={}).status_code == 403
