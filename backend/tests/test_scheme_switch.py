# -*- coding: utf-8 -*-
"""方案换版切换验收测试：P4 项目 V2/V3/V4 换版、启用回执幂等、原表资格与缺件、
历史回执按原版核对、项目方案清单同步。

这些用例直接驱动领域服务（与 HTTP 路由共用同一套逻辑）；
每个用例使用唯一幂等键，因此在持久化的 runtime 库上重复运行也不会互相干扰。
"""
from __future__ import annotations

import uuid

import pytest

from app.store import store
from app.services.scheme_switch import switch_service


@pytest.fixture(scope="module", autouse=True)
def _bootstrap():
    switch_service.bootstrap()
    yield


@pytest.fixture
def key() -> str:
    return "pytest-" + uuid.uuid4().hex[:12]


def _scheme_map():
    listing = switch_service.project_scheme_list("P4")
    assert listing is not None
    return listing, {s["version"]: s for s in listing["schemes"]}


class TestScenarioSeed:
    def test_p4_has_three_approved_versions(self):
        _, schemes = _scheme_map()
        assert set(schemes) == {"V2", "V3", "V4"}
        assert all(s["approved"] for s in schemes.values())

    def test_each_new_version_adds_one_distinct_attachment(self):
        _, schemes = _scheme_map()
        v2 = [a["name"] for a in schemes["V2"]["required_attachments"]]
        v3 = [a["name"] for a in schemes["V3"]["required_attachments"]]
        v4 = [a["name"] for a in schemes["V4"]["required_attachments"]]
        assert v2 == ["方案正文", "伦理审查批件"]
        assert set(v3) - set(v2) == {"数据安全评估表"}
        assert set(v4) - set(v2) == {"生物安全备案凭证"}
        assert schemes["V3"]["new_attachment"]["name"] != schemes["V4"]["new_attachment"]["name"]

    def test_historical_v2_enablement_receipt_verifies_approval_basis(self):
        verified = switch_service.verify_receipt("QZ-P4-V2-20260901-001")
        assert verified is not None
        v = verified["verification"]
        assert v["consistent"] is True
        assert v["approval_basis"]["approval_no"] == "P4-FA-V2-20260820-03"
        assert "SP-2026-0817" in v["approval_basis"]["approval_basis"]

    def test_complete_v2_registration_receipt_keeps_v2_attachments(self):
        receipt = switch_service.get_receipt("RCPT-DJ-P4-V2-001")
        assert receipt is not None and receipt["receipt_type"] == "registration"
        names = {a["name"] for a in receipt["provided_attachments"]}
        assert names == {"方案正文", "伦理审查批件"}
        verified = switch_service.verify_receipt("RCPT-DJ-P4-V2-001")
        assert verified["verification"]["consistent"] is True

    def test_claimed_half_filled_v2_form_exists(self):
        form = switch_service.get_form("BD-P4-V2-CLAIM-01")
        assert form is not None
        assert form["form_version"] == "V2"
        assert form["status"] == "填写中"
        assert form["claimed_by"]
        assert form["attachments"] == []
        assert form["values"].get("登记事项") == ""


class TestSwitchIdempotency:
    def test_switch_creates_single_receipt_and_retry_finds_it(self, key):
        first = switch_service.submit_switch(
            {"project_code": "P4", "version": "V3", "request_key": key, "operator": "周明远"}
        )
        assert first["ok"] is True and first["duplicate"] is False
        receipt_no = first["receipt_no"]
        assert first["effective_from_handling"] >= 2
        assert any(a["name"] == "数据安全评估表" for a in first["receipt"]["required_attachments"])

        # 模拟抢到回执后响应丢失，用同一请求重提
        retry = switch_service.submit_switch(
            {"project_code": "P4", "version": "V3", "request_key": key, "operator": "周明远"}
        )
        assert retry["ok"] is True and retry["duplicate"] is True
        assert retry["receipt_no"] == receipt_no

        found = switch_service.get_switch_request(key)
        assert found is not None and found["receipt"]["receipt_no"] == receipt_no

        switches = [s for s in store.rows("scheme_case") if s.get("kind") == "switch" and s.get("request_key") == key]
        receipts = [r for r in store.rows("scheme_case") if r.get("kind") == "receipt" and r.get("receipt_no") == receipt_no]
        assert len(switches) == 1
        assert len(receipts) == 1

    def test_v3_and_v4_requests_meet_but_one_current_version(self, key):
        k3 = key + "-v3"
        k4 = key + "-v4"
        r3 = switch_service.submit_switch({"project_code": "P4", "target_version": "V3", "request_key": k3})
        r4 = switch_service.submit_switch({"project_code": "P4", "target_version": "V4", "request_key": k4})
        assert r3["ok"] and r4["ok"]
        assert r3["receipt_no"] != r4["receipt_no"]

        listing, schemes = _scheme_map()
        current = [s for s in listing["schemes"] if s["status"] == "当前有效"]
        assert len(current) == 1
        assert current[0]["version"] == "V4"
        assert schemes["V3"]["status"].startswith("历史启用")
        # 两笔切换回执都仍可查到（审计不丢）
        assert switch_service.get_receipt(r3["receipt_no"]) is not None
        assert switch_service.get_receipt(r4["receipt_no"]) is not None

    def test_same_content_fingerprint_dedupes_without_key(self, key):
        payload = {"project_code": "P4", "version": "V3", "operator": "登记员", "remark": key}
        first = switch_service.submit_switch(payload)
        second = switch_service.submit_switch(payload)
        assert first["ok"] and second["duplicate"] is True
        assert first["receipt_no"] == second["receipt_no"]


class TestRegistrationEligibility:
    def test_claimed_v2_form_submission_reports_eligibility_and_actual_missing(self):
        result = switch_service.submit_registration({"form_no": "BD-P4-V2-CLAIM-01"})
        assert result["ok"] is False
        assert result["accepted"] is False
        assert result["eligible"] is True
        assert result["legacy_claim"] is True
        assert "登记事项" in result["missing_fields"]
        assert set(result["missing_attachment_names"]) == {"方案正文", "伦理审查批件"}
        assert "方案正文" in result["message"] and "伦理审查批件" in result["message"]
        assert "改挂" in result["notice"] or "新版" in result["notice"]

    def test_unclaimed_old_v2_form_has_no_acceptance_qualification(self, key):
        result = switch_service.submit_registration({
            "project_code": "P4",
            "form_version": "V2",
            "request_key": key,
            "values": {"登记编号": key, "登记日期": "2026-12-03", "登记事项": "旧表新办", "登记人": "登记员"},
            "attachments": [{"name": "方案正文"}, {"name": "伦理审查批件"}],
        })
        assert result["ok"] is False
        assert result["eligible"] is False
        assert "当前有效版本" in result["message"]

    def test_claimed_form_cannot_be_rebound_to_new_version(self):
        result = switch_service.submit_registration(
            {"form_no": "BD-P4-V2-CLAIM-01", "form_version": "V3"}
        )
        assert result["ok"] is False
        assert result.get("rebind_blocked") is True

    def test_new_form_adopts_current_effective_version_and_checks_new_attachment(self, key):
        # 先把当前有效版本切到 V4
        switch_service.submit_switch({"project_code": "P4", "version": "V4", "request_key": key + "-sw"})
        missing = switch_service.submit_registration({
            "request_key": key + "-reg",
            "values": {"登记编号": key, "登记日期": "2026-12-03", "登记事项": "换版后新办", "登记人": "林小登"},
            "attachments": [{"code": "PLAN_BODY", "name": "方案正文"},
                           {"code": "ETHICS_APPROVAL", "name": "伦理审查批件"}],
        })
        assert missing["version"] == "V4"
        assert missing["missing_attachment_names"] == ["生物安全备案凭证"]

        accepted = switch_service.submit_registration({
            "request_key": key + "-reg2",
            "values": {"登记编号": key + "-ok", "登记日期": "2026-12-03", "登记事项": "换版后新办补齐", "登记人": "林小登"},
            "attachments": [
                {"code": "PLAN_BODY", "name": "方案正文", "file": "p.pdf"},
                {"code": "ETHICS_APPROVAL", "name": "伦理审查批件", "file": "e.pdf"},
                {"code": "BIO_SAFETY_RECORD", "name": "生物安全备案凭证", "file": "b.pdf"},
            ],
        })
        assert accepted["ok"] is True
        assert accepted["version"] == "V4"
        assert accepted["receipt_no"]
        verified = switch_service.verify_receipt(accepted["receipt_no"])
        assert verified["verification"]["consistent"] is True
        assert "生物安全备案凭证" in verified["verification"]["adopted_attachment_names"]

    def test_completed_claimed_v2_form_accepted_under_original_version(self, key):
        claim = switch_service.claim_form(
            {"project_code": "P4", "form_version": "V2", "claimed_by": "林小登", "form_no": key + "-form"}
        )
        assert claim["ok"] is True
        result = switch_service.submit_registration({
            "form_no": key + "-form",
            "values": {"登记编号": key + "-v2-done", "登记日期": "2026-12-03",
                       "登记事项": "原表补齐后提交", "登记人": "林小登"},
            "attachments": [
                {"code": "PLAN_BODY", "name": "方案正文", "file": "v2p.pdf"},
                {"code": "ETHICS_APPROVAL", "name": "伦理审查批件", "file": "v2e.pdf"},
            ],
        })
        assert result["ok"] is True
        assert result["version"] == "V2"
        assert result["legacy_claim"] is True
        verified = switch_service.verify_receipt(result["receipt_no"])
        assert verified["verification"]["approval_basis"]["approval_no"] == "P4-FA-V2-20260820-03"
        assert set(verified["verification"]["adopted_attachment_names"]) == {"方案正文", "伦理审查批件"}
        form = switch_service.get_form(key + "-form")
        assert form["status"] == "已受理"


class TestProjectSync:
    def test_enablement_status_synced_to_project_scheme_list(self, key):
        switch_service.submit_switch({"project_code": "P4", "version": "V3", "request_key": key})
        synced = store.rows("project")
        p4 = next(r for r in synced if r.get("项目编号") == "P4")
        assert p4["当前有效方案"] == "V3"
        versions_in_list = {item["方案版本"] for item in p4["方案清单"]}
        assert versions_in_list == {"V2", "V3", "V4"}
        v3_item = next(item for item in p4["方案清单"] if item["方案版本"] == "V3")
        assert "数据安全评估表" in v3_item["必备附件"]

    def test_receipts_listed_from_project(self):
        listing = switch_service.project_scheme_list("P4")
        nos = {r["receipt_no"] for r in listing["receipts"]}
        assert "QZ-P4-V2-20260901-001" in nos
        assert "RCPT-DJ-P4-V2-001" in nos
