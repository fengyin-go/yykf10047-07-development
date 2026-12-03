"""方案换版切换的固定场景台账。

对应验收场景：

- 项目 **P4** 的实验方案已有三个获批版本 **V2 / V3 / V4**；
- V2 启用时已完整登记一笔（含历史 V2 启用回执与登记回执，可按原版核对批准依据）；
- P4 的项目登记员已领取一张 V2 登记表并填到一半（无附件、未提交）；
- V3、V4 是两个不同的获批换版，各自比 V2 多要求一种附件：
  V3 多「数据安全评估表」，V4 多「生物安全备案凭证」。

这些记录以类型化行（``kind`` 区分）存放在 store 的 ``scheme_case`` 模块中，
由 ``app.services.scheme_switch.SchemeSwitchService`` 读取与追加。
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any

P4_PROJECT_CODE = "P4"

#: 项目方案登记表的必填文本项（各版本通用，附件要求随版本变化）。
REGISTRATION_FIELDS: list[str] = ["登记编号", "登记日期", "登记事项", "登记人"]

#: 附件目录：code -> 名称与首次要求的版本。
ATTACHMENT_CATALOG: dict[str, dict[str, str]] = {
    "PLAN_BODY": {"name": "方案正文", "since": "V2"},
    "ETHICS_APPROVAL": {"name": "伦理审查批件", "since": "V2"},
    "DATA_SECURITY_FORM": {"name": "数据安全评估表", "since": "V3"},
    "BIO_SAFETY_RECORD": {"name": "生物安全备案凭证", "since": "V4"},
}

#: V2 当时要求的附件（两种）。
V2_ATTACHMENTS: list[dict[str, Any]] = [
    {"code": "PLAN_BODY", "name": "方案正文", "required": True},
    {"code": "ETHICS_APPROVAL", "name": "伦理审查批件", "required": True},
]

#: V3 在 V2 基础上另需一种新附件。
V3_ATTACHMENTS: list[dict[str, Any]] = V2_ATTACHMENTS + [
    {"code": "DATA_SECURITY_FORM", "name": "数据安全评估表", "required": True, "added_in": "V3"},
]

#: V4 在 V2 基础上另需另一种新附件（与 V3 的新增件不同）。
V4_ATTACHMENTS: list[dict[str, Any]] = V2_ATTACHMENTS + [
    {"code": "BIO_SAFETY_RECORD", "name": "生物安全备案凭证", "required": True, "added_in": "V4"},
]


def _approval(version: str, no: str, date: str, basis: str) -> dict[str, str]:
    return {
        "approval_no": no,
        "approval_date": date,
        "approver": "方案审批委员会（主任委员 顾晏）",
        "approval_basis": basis,
    }


def build_scenario_rows() -> list[dict[str, Any]]:
    """构造 P4 换版场景的初始台账行（固定 id，保证种子可重复识别）。"""
    v2_approval = _approval(
        "V2",
        "P4-FA-V2-20260820-03",
        "2026-08-20",
        "《P4 抗肿瘤免疫实验方案（V2）》经伦理委员会与方案审批委员会联合审定通过，"
        "审批纪要编号 SP-2026-0817，批准文号 P4-FA-V2-20260820-03。",
    )
    v3_approval = _approval(
        "V3",
        "P4-FA-V3-20261110-07",
        "2026-11-10",
        "《P4 抗肿瘤免疫实验方案（V3）》修订版获批，新增数据安全与个人信息保护章节，"
        "审批纪要编号 SP-2026-1102，批准文号 P4-FA-V3-20261110-07。",
    )
    v4_approval = _approval(
        "V4",
        "P4-FA-V4-20261125-11",
        "2026-11-25",
        "《P4 抗肿瘤免疫实验方案（V4）》修订版获批，新增生物安全与病原微生物备案章节，"
        "审批纪要编号 SP-2026-1120，批准文号 P4-FA-V4-20261125-11。",
    )

    rows: list[dict[str, Any]] = [
        # 1. 实验项目 P4
        {
            "id": 1,
            "kind": "project",
            "project_code": P4_PROJECT_CODE,
            "项目编号": P4_PROJECT_CODE,
            "project_name": "P4 抗肿瘤免疫实验项目",
            "项目名称": "P4 抗肿瘤免疫实验项目",
            "leader": "周明远",
            "负责人": "周明远",
            "department": "免疫实验室",
            "所属科室": "免疫实验室",
            "start_date": "2026-08-01",
            "立项日期": "2026-08-01",
            "objective": "验证 P4 候选单抗在荷瘤模型中的免疫应答与安全性",
            "研究目标": "验证 P4 候选单抗在荷瘤模型中的免疫应答与安全性",
            "registrar": "林小登",
            "登记员": "林小登",
            "status": "已确认",
            "pending": False,
            "abnormal": False,
        },
        # 2-4. 三个获批方案版本
        {
            "id": 2,
            "kind": "version",
            "project_code": P4_PROJECT_CODE,
            "protocol_code": "FA-P4-2026",
            "方案编号": "FA-P4-2026",
            "version": "V2",
            "方案版本": "V2",
            "title": "P4 抗肿瘤免疫实验方案（V2）",
            "status": "已批准",
            "approved_at": "2026-08-20 10:00:00",
            **v2_approval,
            "required_attachments": deepcopy(V2_ATTACHMENTS),
            "new_attachment": None,
            "remark": "V2 为换版前现行版本，登记仅需方案正文与伦理审查批件。",
        },
        {
            "id": 3,
            "kind": "version",
            "project_code": P4_PROJECT_CODE,
            "protocol_code": "FA-P4-2026",
            "方案编号": "FA-P4-2026",
            "version": "V3",
            "方案版本": "V3",
            "title": "P4 抗肿瘤免疫实验方案（V3）",
            "status": "已批准",
            "approved_at": "2026-11-10 10:00:00",
            **v3_approval,
            "required_attachments": deepcopy(V3_ATTACHMENTS),
            "new_attachment": {
                "code": "DATA_SECURITY_FORM",
                "name": "数据安全评估表",
                "since": "V3",
                "note": "V3 相对 V2 另需的一种附件",
            },
            "remark": "V3 换版新增数据安全评估表。",
        },
        {
            "id": 4,
            "kind": "version",
            "project_code": P4_PROJECT_CODE,
            "protocol_code": "FA-P4-2026",
            "方案编号": "FA-P4-2026",
            "version": "V4",
            "方案版本": "V4",
            "title": "P4 抗肿瘤免疫实验方案（V4）",
            "status": "已批准",
            "approved_at": "2026-11-25 10:00:00",
            **v4_approval,
            "required_attachments": deepcopy(V4_ATTACHMENTS),
            "new_attachment": {
                "code": "BIO_SAFETY_RECORD",
                "name": "生物安全备案凭证",
                "since": "V4",
                "note": "V4 相对 V2 另需的一种附件（与 V3 新增件不同）",
            },
            "remark": "V4 换版新增生物安全备案凭证。",
        },
        # 5. V2 首次启用的切换请求（基线，幂等键固定）
        {
            "id": 5,
            "kind": "switch",
            "request_key": "seed:p4:v2:enable",
            "request_no": "SW-P4-20260901-001",
            "project_code": P4_PROJECT_CODE,
            "from_version": None,
            "to_version": "V2",
            "operator": "周明远",
            "remark": "V2 获批后首次启用，建立项目启用回执基线",
            "status": "已生效",
            "receipt_no": "QZ-P4-V2-20260901-001",
            "receipt_id": 6,
            "created_at": "2026-09-01 09:30:00",
        },
        # 6. 历史 V2 项目启用回执（可核对批准依据）
        {
            "id": 6,
            "kind": "receipt",
            "receipt_no": "QZ-P4-V2-20260901-001",
            "receipt_type": "enablement",
            "project_code": P4_PROJECT_CODE,
            "protocol_code": "FA-P4-2026",
            "version": "V2",
            "sequence": 1,
            "switch_id": 5,
            "registration_id": None,
            "request_key": "seed:p4:v2:enable",
            "handling_no": 1,
            "effective_from_handling": 1,
            "status": "有效",
            "issued_at": "2026-09-01 09:30:00",
            "operator": "周明远",
            "approval": deepcopy(v2_approval),
            "required_attachments": deepcopy(V2_ATTACHMENTS),
            "provided_attachments": [],
            "message": (
                "P4 项目自第 1 笔登记办理起启用实验方案 V2；本回执快照固化 V2 批准依据"
                "（批准文号 P4-FA-V2-20260820-03）与 V2 当时要求的附件清单。"
            ),
        },
        # 7. V2 启用后完整登记的一笔（已受理，按 V2 原版核对）
        {
            "id": 7,
            "kind": "registration",
            "registration_no": "DJ-P4-V2-20260905-001",
            "receipt_no": "RCPT-DJ-P4-V2-001",
            "receipt_id": 8,
            "request_key": "seed:p4:v2:registration",
            "project_code": P4_PROJECT_CODE,
            "handling_no": 1,
            "form_version": "V2",
            "version_id": 2,
            "form_no": None,
            "registrar": "林小登（项目登记员）",
            "values": {
                "登记编号": "DJ-P4-V2-20260905-001",
                "登记日期": "2026-09-05",
                "登记事项": "P4 项目 V2 方案首笔完整登记",
                "登记人": "林小登",
            },
            "attachments": [
                {"code": "PLAN_BODY", "name": "方案正文", "file": "P4-V2-方案正文-终稿.pdf"},
                {"code": "ETHICS_APPROVAL", "name": "伦理审查批件", "file": "P4-V2-伦理审查批件.pdf"},
            ],
            "status": "已受理",
            "accepted_at": "2026-09-05 14:20:00",
        },
        # 8. 该笔登记的登记回执（快照 V2 批准依据与本次采用附件）
        {
            "id": 8,
            "kind": "receipt",
            "receipt_no": "RCPT-DJ-P4-V2-001",
            "receipt_type": "registration",
            "project_code": P4_PROJECT_CODE,
            "protocol_code": "FA-P4-2026",
            "version": "V2",
            "sequence": 2,
            "switch_id": 5,
            "registration_id": 7,
            "request_key": "seed:p4:v2:registration",
            "handling_no": 1,
            "effective_from_handling": 1,
            "status": "有效",
            "issued_at": "2026-09-05 14:20:00",
            "operator": "林小登（项目登记员）",
            "approval": deepcopy(v2_approval),
            "required_attachments": deepcopy(V2_ATTACHMENTS),
            "provided_attachments": [
                {"code": "PLAN_BODY", "name": "方案正文", "file": "P4-V2-方案正文-终稿.pdf"},
                {"code": "ETHICS_APPROVAL", "name": "伦理审查批件", "file": "P4-V2-伦理审查批件.pdf"},
            ],
            "message": "第 1 笔登记按 V2 原版完整受理；批准依据与本次采用附件已随回执快照固化，切换后仍可按 V2 核对。",
        },
        # 9. 登记员已领取、填到一半的 V2 原表（未提交、无附件）
        {
            "id": 9,
            "kind": "form",
            "form_no": "BD-P4-V2-CLAIM-01",
            "project_code": P4_PROJECT_CODE,
            "form_version": "V2",
            "version_id": 2,
            "form_kind": "original_v2_claimed",
            "status": "填写中",
            "claimed_by": "林小登（项目登记员）",
            "claimed_at": "2026-11-28 16:05:00",
            "values": {
                "登记编号": "DJ-P4-V2-20261128-07",
                "登记日期": "2026-11-28",
                "登记事项": "",
                "登记人": "林小登",
            },
            "attachments": [],
            "submissions": [],
            "last_check": None,
            "note": "登记员从 V2 登记表册领取的原表，已填一半尚未提交；与 V3、V4 两个换版启用请求交叠。",
        },
    ]
    return rows
