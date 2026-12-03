"""方案换版切换领域服务。

业务规则（来自验收场景）：

1. 方案获批后以「项目启用回执」作为启用凭证；换版切换时，回执必须写明
   项目自**哪一次办理（handling_no）**起采用新版本。
2. 同一项目在同一笔办理中只能绑定一个可执行版本：登记提交只解析出一个版本，
   项目方案清单中同一时刻只有一个「当前有效」版本（最新一笔生效切换）。
3. V3、V4 是两个不同的获批版本，各自比 V2 多要求一种附件；登记缺件按所绑定
   版本的附件清单给出**实际缺件说明**。
4. 同一份切换请求（幂等键相同，或请求内容指纹相同）重复提交，只保留一笔有效的
   项目启用回执；响应丢失后重提，凭请求键只能查到同一次生效。
5. 已按 V2 受理的记录与历史 V2 回执保存批准依据/附件快照，切换后仍按 V2 核对。
6. 换版前已领取的 V2 原表继续提交时仍按 V2 原版判断受理资格与缺件，
   绝不未经说明改挂 V3/V4；未领取过的旧版新表不再受理。
7. 启用状态同步写入实验项目（``project`` 模块 P4 行的「方案清单」）。
"""
from __future__ import annotations

import hashlib
from copy import deepcopy
from datetime import datetime
from typing import Any

from app.scheme_scenario import (
    P4_PROJECT_CODE,
    REGISTRATION_FIELDS,
    build_scenario_rows,
)
from app.store import store

CASE_MODULE = "scheme_case"
PROJECT_MODULE = "project"


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _today() -> str:
    return datetime.now().strftime("%Y%m%d")


def _pick(payload: dict[str, Any], *keys: str, default: Any = None) -> Any:
    """按候选键名取第一个非空值，兼容中英文与驼峰/下划线命名。"""
    for key in keys:
        if key in payload:
            value = payload[key]
            if value is not None and str(value).strip() != "":
                return value
    return default


def _norm_name(value: Any) -> str:
    return "".join(str(value or "").split()).casefold()


def normalize_attachments(raw: Any) -> list[dict[str, Any]]:
    """把字符串/字典形式的附件入参统一为 ``{code, name, file}`` 列表。"""
    result: list[dict[str, Any]] = []
    for item in raw or []:
        if isinstance(item, str):
            name = item.strip()
            if name:
                result.append({"code": None, "name": name, "file": name})
        elif isinstance(item, dict):
            name = str(
                item.get("name")
                or item.get("附件名称")
                or item.get("attachment_name")
                or ""
            ).strip()
            code = str(item.get("code") or item.get("附件代码") or item.get("attachment_code") or "").strip() or None
            filename = str(
                item.get("file")
                or item.get("filename")
                or item.get("文件")
                or item.get("file_name")
                or name
            ).strip()
            if name or code:
                result.append({"code": code, "name": name or code or "", "file": filename or name})
    return result


def attachment_is_present(required: dict[str, Any], provided: list[dict[str, Any]]) -> bool:
    """附件是否已提供：优先按代码匹配，其次按名称（忽略空白/大小写）匹配。"""
    req_code = required.get("code")
    req_name = _norm_name(required.get("name"))
    for item in provided:
        if req_code and item.get("code") == req_code:
            return True
        if req_name and _norm_name(item.get("name")) == req_name:
            return True
    return False


class SchemeSwitchService:
    """方案换版切换 + 项目启用回执 + 版本化登记表的领域服务。"""

    MODULE = CASE_MODULE

    # ------------------------------------------------------------------
    # 场景引导与项目清单同步
    # ------------------------------------------------------------------

    def bootstrap(self) -> dict[str, Any]:
        """幂等建账：首次使用时写入 P4/V2/V3/V4 场景台账，并同步项目方案清单。"""
        store.ensure_module(self.MODULE)
        with store.edit(self.MODULE):
            rows = store.rows(self.MODULE)
            if not any(
                r.get("kind") == "project" and r.get("project_code") == P4_PROJECT_CODE
                for r in rows
            ):
                rows.extend(build_scenario_rows())
        self.sync_project_module()
        return {"ok": True, "module": self.MODULE, "records": len(store.rows(self.MODULE))}

    def sync_project_module(self) -> dict[str, Any] | None:
        """把当前启用状态同步到通用「实验项目」模块中 P4 行的方案清单。"""
        listing = self.project_scheme_list(P4_PROJECT_CODE)
        if listing is None:
            return None
        project = listing["project"]
        schemes_summary = [
            {
                "方案版本": item["version"],
                "方案状态": item["status"],
                "批准文号": item["approval_no"],
                "启用回执": item["enablement_receipt_no"],
                "起始办理序号": item["effective_from_handling"],
                "必备附件": [a["name"] for a in item["required_attachments"]],
                "新增附件": item["new_attachment"]["name"] if item.get("new_attachment") else None,
            }
            for item in listing["schemes"]
        ]
        with store.edit(PROJECT_MODULE):
            rows = store.rows(PROJECT_MODULE)
            p4 = next(
                (
                    r
                    for r in rows
                    if str(r.get("项目编号", "")) == P4_PROJECT_CODE
                    or str(r.get("项目名称", "")).startswith(P4_PROJECT_CODE)
                ),
                None,
            )
            summary = {
                "项目编号": P4_PROJECT_CODE,
                "项目名称": project["project_name"],
                "立项日期": project.get("start_date", "2026-08-01"),
                "研究目标": project.get("objective", ""),
                "所属科室": project.get("department", ""),
                "负责人": project.get("leader", ""),
                "当前有效方案": listing["active_version"],
                "当前有效回执": listing["active_receipt_no"],
                "方案清单": schemes_summary,
                "附注": (
                    f"方案换版启用已同步：当前有效版本 {listing['active_version']}，"
                    f"启用回执 {listing['active_receipt_no']}，"
                    f"自第 {listing['next_handling_no']} 笔办理起适用；"
                    f"明细接口 /api/scheme-switch/projects/{P4_PROJECT_CODE}/schemes"
                ),
            }
            if p4 is None:
                new_id = max((int(r.get("id", 0)) for r in rows), default=0) + 1
                row: dict[str, Any] = {
                    "id": new_id,
                    "status": "已确认",
                    "pending": False,
                    "abnormal": False,
                }
                row.update(summary)
                rows.append(row)
            else:
                p4.update(summary)
                p4.setdefault("status", "已确认")
                p4.setdefault("pending", False)
                p4.setdefault("abnormal", False)
        return {"project_id": p4["id"] if p4 is not None else None, "active_version": listing["active_version"]}

    # ------------------------------------------------------------------
    # 只读查询
    # ------------------------------------------------------------------

    @staticmethod
    def _next_id(rows: list[dict[str, Any]]) -> int:
        return max((int(r.get("id", 0)) for r in rows), default=0) + 1

    def _rows(self) -> list[dict[str, Any]]:
        return store.rows(self.MODULE)

    def _find_project(self, rows: list[dict[str, Any]], project_code: str) -> dict[str, Any] | None:
        code = str(project_code)
        return next(
            (
                r
                for r in rows
                if r.get("kind") == "project"
                and (
                    r.get("project_code") == code
                    or r.get("项目编号") == code
                    or str(r.get("id")) == code
                    or str(r.get("project_name", "")).startswith(code)
                )
            ),
            None,
        )

    def _find_version(
        self,
        rows: list[dict[str, Any]],
        project_code: str,
        version: str | None = None,
        version_id: Any = None,
    ) -> dict[str, Any] | None:
        for row in rows:
            if row.get("kind") != "version" or row.get("project_code") != project_code:
                continue
            if version_id is not None and int(row.get("id", -1)) == int(version_id):
                return row
            if version is not None and str(row.get("version")) == str(version):
                return row
        return None

    def list_projects(self) -> list[dict[str, Any]]:
        self.bootstrap()
        projects = [dict(r) for r in self._rows() if r.get("kind") == "project"]
        for project in projects:
            listing = self.project_scheme_list(project["project_code"])
            if listing:
                project["active_version"] = listing["active_version"]
                project["active_receipt_no"] = listing["active_receipt_no"]
                project["scheme_count"] = len(listing["schemes"])
        return projects

    def list_versions(self, project_code: str = P4_PROJECT_CODE) -> list[dict[str, Any]]:
        self.bootstrap()
        return [
            deepcopy(r)
            for r in self._rows()
            if r.get("kind") == "version" and r.get("project_code") == project_code
        ]

    def latest_enablement_receipt(
        self, rows: list[dict[str, Any]], project_code: str
    ) -> dict[str, Any] | None:
        receipts = [
            r
            for r in rows
            if r.get("kind") == "receipt"
            and r.get("receipt_type") == "enablement"
            and r.get("project_code") == project_code
            and r.get("status") == "有效"
        ]
        return max(receipts, key=lambda r: int(r.get("id", 0)), default=None)

    def project_scheme_list(self, project_code: str) -> dict[str, Any] | None:
        """组装项目的方案清单：每个版本的启用状态、回执、附件与关联登记。"""
        rows = self._rows()
        project = self._find_project(rows, project_code)
        if project is None:
            return None
        versions = [r for r in rows if r.get("kind") == "version" and r.get("project_code") == project_code]
        enable_receipts = [
            r for r in rows if r.get("kind") == "receipt" and r.get("receipt_type") == "enablement"
            and r.get("project_code") == project_code
        ]
        registrations = [
            r for r in rows if r.get("kind") == "registration" and r.get("project_code") == project_code
        ]
        forms = [r for r in rows if r.get("kind") == "form" and r.get("project_code") == project_code]
        switches = [r for r in rows if r.get("kind") == "switch" and r.get("project_code") == project_code]
        latest = self.latest_enablement_receipt(rows, project_code)
        active_version = latest["version"] if latest else None
        next_handling = max((int(r.get("handling_no", 0)) for r in registrations), default=0) + 1

        schemes: list[dict[str, Any]] = []
        for version in sorted(versions, key=lambda r: str(r.get("version"))):
            receipts_for = [r for r in enable_receipts if r.get("version") == version["version"]]
            latest_receipt = max(receipts_for, key=lambda r: int(r.get("id", 0)), default=None)
            regs_for = [r for r in registrations if r.get("form_version") == version["version"]]
            forms_for = [r for r in forms if r.get("form_version") == version["version"]]
            if active_version == version["version"] and latest is not None and latest.get("version") == version["version"]:
                status = "当前有效"
            elif latest_receipt is not None:
                status = "历史启用（已换版）"
            else:
                status = "已获批未启用"
            schemes.append(
                {
                    "version": version["version"],
                    "protocol_code": version.get("protocol_code"),
                    "title": version.get("title"),
                    "status": status,
                    "approved": version.get("status") == "已批准",
                    "approval_no": version.get("approval_no"),
                    "approval_date": version.get("approval_date"),
                    "approver": version.get("approver"),
                    "approval_basis": version.get("approval_basis"),
                    "required_attachments": deepcopy(version.get("required_attachments", [])),
                    "new_attachment": deepcopy(version.get("new_attachment")),
                    "enablement_receipt_no": latest_receipt["receipt_no"] if latest_receipt else None,
                    "enabled_at": latest_receipt.get("issued_at") if latest_receipt else None,
                    "effective_from_handling": latest_receipt.get("effective_from_handling") if latest_receipt else None,
                    "registration_nos": [r.get("registration_no") for r in regs_for],
                    "claimed_form_nos": [r.get("form_no") for r in forms_for],
                }
            )

        receipt_summaries = [
            {
                "receipt_no": r.get("receipt_no"),
                "receipt_type": r.get("receipt_type"),
                "version": r.get("version"),
                "handling_no": r.get("handling_no"),
                "effective_from_handling": r.get("effective_from_handling"),
                "status": r.get("status"),
                "issued_at": r.get("issued_at"),
                "operator": r.get("operator"),
            }
            for r in sorted(
                (r for r in rows if r.get("kind") == "receipt" and r.get("project_code") == project_code),
                key=lambda r: int(r.get("id", 0)),
            )
        ]
        return {
            "project": {
                "project_code": project.get("project_code"),
                "project_name": project.get("project_name"),
                "leader": project.get("leader"),
                "department": project.get("department"),
                "start_date": project.get("start_date"),
                "objective": project.get("objective"),
                "registrar": project.get("registrar"),
            },
            "active_version": active_version,
            "active_receipt_no": latest["receipt_no"] if latest else None,
            "next_handling_no": next_handling,
            "schemes": schemes,
            "receipts": receipt_summaries,
            "switch_requests": [
                {
                    "request_key": s.get("request_key"),
                    "request_no": s.get("request_no"),
                    "from_version": s.get("from_version"),
                    "to_version": s.get("to_version"),
                    "status": s.get("status"),
                    "receipt_no": s.get("receipt_no"),
                    "created_at": s.get("created_at"),
                    "operator": s.get("operator"),
                }
                for s in sorted(switches, key=lambda r: int(r.get("id", 0)))
            ],
            "forms": [
                {
                    "form_no": f.get("form_no"),
                    "form_version": f.get("form_version"),
                    "status": f.get("status"),
                    "claimed_by": f.get("claimed_by"),
                    "claimed_at": f.get("claimed_at"),
                    "last_check": f.get("last_check"),
                }
                for f in sorted(forms, key=lambda r: int(r.get("id", 0)))
            ],
            "registrations": [
                {
                    "registration_no": r.get("registration_no"),
                    "receipt_no": r.get("receipt_no"),
                    "version": r.get("form_version"),
                    "handling_no": r.get("handling_no"),
                    "registrar": r.get("registrar"),
                    "status": r.get("status"),
                    "accepted_at": r.get("accepted_at"),
                }
                for r in sorted(registrations, key=lambda r: int(r.get("id", 0)))
            ],
        }

    def list_receipts(
        self, project_code: str | None = None, receipt_type: str | None = None
    ) -> list[dict[str, Any]]:
        self.bootstrap()
        rows = self._rows()
        result = []
        for r in rows:
            if r.get("kind") != "receipt":
                continue
            if project_code and r.get("project_code") != project_code:
                continue
            if receipt_type and r.get("receipt_type") != receipt_type:
                continue
            result.append(deepcopy(r))
        return sorted(result, key=lambda r: int(r.get("id", 0)))

    def get_receipt(self, receipt_no: str) -> dict[str, Any] | None:
        self.bootstrap()
        return next(
            (
                deepcopy(r)
                for r in self._rows()
                if r.get("kind") == "receipt" and r.get("receipt_no") == receipt_no
            ),
            None,
        )

    def verify_receipt(self, receipt_no: str) -> dict[str, Any] | None:
        """凭回执快照核对当时的批准依据与采用附件（切换后仍可按原版核对）。"""
        receipt = self.get_receipt(receipt_no)
        if receipt is None:
            return None
        rows = self._rows()
        version = self._find_version(rows, receipt.get("project_code", P4_PROJECT_CODE), receipt.get("version"))
        approval = receipt.get("approval") or {}
        basis_match = bool(
            version
            and version.get("approval_no") == approval.get("approval_no")
            and version.get("approval_basis") == approval.get("approval_basis")
        )
        snapshot_codes = [a.get("code") for a in receipt.get("required_attachments", [])]
        current_codes = [a.get("code") for a in (version or {}).get("required_attachments", [])]
        attachments_match = snapshot_codes == current_codes or all(
            a.get("name") == b.get("name") for a, b in zip(
                receipt.get("required_attachments", []), (version or {}).get("required_attachments", [])
            )
        )
        provided = receipt.get("provided_attachments", [])
        missing_now = [
            a["name"]
            for a in receipt.get("required_attachments", [])
            if not attachment_is_present(a, provided)
        ] if receipt.get("receipt_type") == "registration" else []
        return {
            "receipt": receipt,
            "verification": {
                "receipt_no": receipt.get("receipt_no"),
                "receipt_type": receipt.get("receipt_type"),
                "project_code": receipt.get("project_code"),
                "version": receipt.get("version"),
                "consistent": basis_match and attachments_match,
                "approval_basis_match": basis_match,
                "attachment_snapshot_match": attachments_match,
                "approval_basis": approval,
                "required_attachments_snapshot": receipt.get("required_attachments", []),
                "provided_attachments": provided,
                "adopted_attachment_names": [a.get("name") for a in receipt.get("required_attachments", [])],
                "missing_attachments_in_receipt": missing_now,
                "note": "回执保存的是办理当时的批准依据与附件快照，不随后续换版改写。",
            },
        }

    def list_switch_requests(self, project_code: str | None = None) -> list[dict[str, Any]]:
        self.bootstrap()
        return [
            deepcopy(r)
            for r in sorted(self._rows(), key=lambda r: int(r.get("id", 0)))
            if r.get("kind") == "switch" and (not project_code or r.get("project_code") == project_code)
        ]

    def get_switch_request(self, ref: str) -> dict[str, Any] | None:
        """按幂等键 / 请求编号 / 回执号查找切换请求及其唯一有效回执。"""
        self.bootstrap()
        rows = self._rows()
        switch = next(
            (
                r
                for r in rows
                if r.get("kind") == "switch"
                and ref in (r.get("request_key"), r.get("request_no"), r.get("receipt_no"))
            ),
            None,
        )
        if switch is None:
            # 也允许直接用回执号反查
            receipt = next(
                (r for r in rows if r.get("kind") == "receipt" and r.get("receipt_no") == ref),
                None,
            )
            if receipt is None or receipt.get("receipt_type") != "enablement":
                return None
            switch = next((r for r in rows if r.get("kind") == "switch" and r.get("receipt_id") == receipt.get("id")), None)
        if switch is None:
            return None
        receipt = next(
            (r for r in rows if r.get("kind") == "receipt" and r.get("receipt_no") == switch.get("receipt_no")),
            None,
        )
        return {"switch": deepcopy(switch), "receipt": deepcopy(receipt) if receipt else None}

    def list_forms(self, project_code: str | None = None, form_version: str | None = None) -> list[dict[str, Any]]:
        self.bootstrap()
        return [
            deepcopy(r)
            for r in sorted(self._rows(), key=lambda r: int(r.get("id", 0)))
            if r.get("kind") == "form"
            and (not project_code or r.get("project_code") == project_code)
            and (not form_version or r.get("form_version") == form_version)
        ]

    def get_form(self, form_ref: str | int) -> dict[str, Any] | None:
        self.bootstrap()
        rows = self._rows()
        if isinstance(form_ref, int) or str(form_ref).isdigit():
            form = next((r for r in rows if r.get("kind") == "form" and int(r.get("id", -1)) == int(form_ref)), None)
        else:
            form = next(
                (r for r in rows if r.get("kind") == "form" and r.get("form_no") == str(form_ref)),
                None,
            )
        return deepcopy(form) if form else None

    # ------------------------------------------------------------------
    # 换版切换（启用请求）——幂等
    # ------------------------------------------------------------------

    @staticmethod
    def _fingerprint(project_code: str, version: str, operator: str, request_no: str, remark: str) -> str:
        canonical = "|".join([project_code, version, operator.strip(), request_no.strip(), remark.strip()])
        return "fp:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]

    def submit_switch(self, payload: dict[str, Any]) -> dict[str, Any]:
        """提交一份方案换版启用请求；同一请求重复提交只返回同一笔有效回执。"""
        self.bootstrap()
        result = self._submit_switch_tx(payload)
        if result.get("ok") and not result.get("duplicate"):
            self.sync_project_module()
        return result

    def _submit_switch_tx(self, payload: dict[str, Any]) -> dict[str, Any]:
        project_code = str(
            _pick(
                payload,
                "project_code", "project_id", "projectId", "project", "projectCode", "项目编号",
                default=P4_PROJECT_CODE,
            )
        )
        target_version = _pick(
            payload,
            "target_version", "version", "version_code", "protocol_version", "version_no",
            "to_version", "targetVersion", "方案版本", "目标版本", "版本号",
        )
        version_id = _pick(payload, "target_version_id", "version_id", "versionId")
        operator = str(
            _pick(
                payload,
                "operator", "applicant", "operator_name", "申请人", "操作人", "负责人",
                "项目负责人", default="项目负责人",
            )
        )
        remark = str(_pick(payload, "remark", "备注", default=""))
        request_no = str(
            _pick(payload, "request_no", "requestNo", "switch_no", "切换请求编号", "请求编号", default="")
        )
        explicit_key = _pick(
            payload,
            "request_key", "idempotency_key", "idempotencyKey", "request_id", "requestId",
            "requestKey", "biz_key", "dedup_key", "幂等键", "幂等号", "请求幂等键", "切换请求ID",
        )

        with store.edit(self.MODULE):
            rows = store.rows(self.MODULE)
            project = self._find_project(rows, project_code)
            if project is None:
                return {
                    "ok": False,
                    "message": f"实验项目 {project_code} 不存在，无法提交换版切换请求",
                    "project_code": project_code,
                }
            version = self._find_version(rows, project_code, str(target_version) if target_version else None, version_id)
            if version is None:
                return {
                    "ok": False,
                    "message": f"项目 {project_code} 下不存在获批方案版本「{target_version}」，不能启用",
                    "project_code": project_code,
                    "target_version": target_version,
                }
            if version.get("status") != "已批准":
                return {
                    "ok": False,
                    "message": f"方案版本 {version.get('version')} 尚未批准（当前状态：{version.get('status')}），不能启用",
                    "project_code": project_code,
                    "target_version": version.get("version"),
                }

            request_key = str(explicit_key) if explicit_key else self._fingerprint(
                project_code, version["version"], operator, request_no, remark
            )

            existing = next(
                (r for r in rows if r.get("kind") == "switch" and r.get("request_key") == request_key),
                None,
            )
            if existing is not None:
                receipt = next(
                    (r for r in rows if r.get("kind") == "receipt" and r.get("receipt_no") == existing.get("receipt_no")),
                    None,
                )
                message = (
                    f"同一份切换请求（键 {request_key}）已生效，项目启用回执 {existing.get('receipt_no')} 唯一有效；"
                    "本次为重复提交，未新增回执。"
                )
                return {
                    "ok": True,
                    "duplicate": True,
                    "message": message,
                    "request_key": request_key,
                    "requestKey": request_key,
                    "request_no": existing.get("request_no"),
                    "receipt_no": existing.get("receipt_no"),
                    "receiptNo": existing.get("receipt_no"),
                    "project_code": project_code,
                    "version": version["version"],
                    "effective_from_handling": (receipt or {}).get("effective_from_handling"),
                    "effectiveFromHandling": (receipt or {}).get("effective_from_handling"),
                    "回执编号": existing.get("receipt_no"),
                    "是否重复提交": True,
                    "switch": deepcopy(existing),
                    "receipt": deepcopy(receipt) if receipt else None,
                    "data": {"switch": deepcopy(existing), "receipt": deepcopy(receipt) if receipt else None},
                }

            latest = self.latest_enablement_receipt(rows, project_code)
            from_version = latest.get("version") if latest else None
            accepted_registrations = [r for r in rows if r.get("kind") == "registration" and r.get("project_code") == project_code]
            next_handling = max((int(r.get("handling_no", 0)) for r in accepted_registrations), default=0) + 1

            switch_id = self._next_id(rows)
            receipt_id = switch_id + 1
            stamp = _now()
            new_request_no = request_no or f"SW-{project_code}-{_today()}-{switch_id:04d}"
            receipt_no = f"QZ-{project_code}-{version['version']}-{_today()}-{switch_id:04d}"
            approval_snapshot = {
                key: version.get(key)
                for key in ("protocol_code", "title", "approval_no", "approval_date", "approver", "approval_basis")
            }
            attachments_snapshot = deepcopy(version.get("required_attachments", []))

            receipt = {
                "id": receipt_id,
                "kind": "receipt",
                "receipt_no": receipt_no,
                "receipt_type": "enablement",
                "project_code": project_code,
                "protocol_code": version.get("protocol_code"),
                "version": version["version"],
                "sequence": len([r for r in rows if r.get("kind") == "receipt"]) + 1,
                "switch_id": switch_id,
                "registration_id": None,
                "request_key": request_key,
                "handling_no": next_handling,
                "effective_from_handling": next_handling,
                "status": "有效",
                "issued_at": stamp,
                "operator": operator,
                "approval": approval_snapshot,
                "required_attachments": attachments_snapshot,
                "provided_attachments": [],
                "message": (
                    f"项目 {project_code} 方案换版切换生效：自第 {next_handling} 笔登记办理起采用获批方案 "
                    f"{version['version']}（批准文号 {version.get('approval_no')}）；回执快照固化批准依据与 "
                    f"{len(attachments_snapshot)} 项必备附件"
                    + (f"，其中本次新增「{version['new_attachment']['name']}」" if version.get("new_attachment") else "")
                    + "。"
                ),
            }
            switch = {
                "id": switch_id,
                "kind": "switch",
                "request_key": request_key,
                "request_no": new_request_no,
                "project_code": project_code,
                "from_version": from_version,
                "to_version": version["version"],
                "operator": operator,
                "remark": remark,
                "status": "已生效",
                "receipt_no": receipt_no,
                "receipt_id": receipt_id,
                "created_at": stamp,
            }
            rows.append(switch)
            rows.append(receipt)

            return {
                "ok": True,
                "duplicate": False,
                "message": receipt["message"],
                "request_key": request_key,
                "requestKey": request_key,
                "request_no": new_request_no,
                "receipt_no": receipt_no,
                "receiptNo": receipt_no,
                "project_code": project_code,
                "from_version": from_version,
                "version": version["version"],
                "active_version": version["version"],
                "effective_from_handling": next_handling,
                "effectiveFromHandling": next_handling,
                "回执编号": receipt_no,
                "是否重复提交": False,
                "switch": deepcopy(switch),
                "receipt": deepcopy(receipt),
                "data": {"switch": deepcopy(switch), "receipt": deepcopy(receipt)},
            }

    # ------------------------------------------------------------------
    # 登记表领取与提交（办理）
    # ------------------------------------------------------------------

    def claim_form(self, payload: dict[str, Any]) -> dict[str, Any]:
        """领取某版本的空白登记表（登记员领取后进入「填写中」）。"""
        self.bootstrap()
        project_code = str(_pick(payload, "project_code", "project", "项目编号", default=P4_PROJECT_CODE))
        version = _pick(payload, "form_version", "version", "target_version", "方案版本")
        version_id = _pick(payload, "version_id", "form_version_id")
        claimed_by = str(_pick(payload, "claimed_by", "registrar", "登记员", "operator", default="项目登记员"))
        with store.edit(self.MODULE):
            rows = store.rows(self.MODULE)
            if self._find_project(rows, project_code) is None:
                return {"ok": False, "message": f"实验项目 {project_code} 不存在"}
            ver = self._find_version(rows, project_code, str(version) if version else None, version_id)
            if ver is None:
                return {"ok": False, "message": f"不存在方案版本「{version}」的登记表"}
            form_id = self._next_id(rows)
            form_no = str(_pick(payload, "form_no", "formNo", "登记表编号", default=f"BD-{project_code}-{ver['version']}-{form_id:04d}"))
            form = {
                "id": form_id,
                "kind": "form",
                "form_no": form_no,
                "project_code": project_code,
                "form_version": ver["version"],
                "version_id": ver["id"],
                "form_kind": "blank_claimed",
                "status": "填写中",
                "claimed_by": claimed_by,
                "claimed_at": _now(),
                "values": {field: "" for field in REGISTRATION_FIELDS},
                "attachments": [],
                "submissions": [],
                "last_check": None,
                "note": "登记员领取的空白登记表，尚未提交。",
            }
            rows.append(form)
            return {
                "ok": True,
                "message": f"已领取 {ver['version']} 登记表 {form_no}，请按该版本附件要求填写并提交",
                "form_no": form_no,
                "data": {"form": deepcopy(form), "required_attachments": deepcopy(ver["required_attachments"])},
            }

    def submit_registration(self, payload: dict[str, Any]) -> dict[str, Any]:
        """提交一笔登记表（一次办理只绑定一个可执行版本）。

        返回三种业务结果：
        - 完整且有资格：``ok=True``，生成受理记录与登记回执；
        - 有资格但缺项/缺件：``ok=False, accepted=False, eligible=True``，给出实际缺件；
        - 无受理资格（旧版新表且非换版前领取）：``ok=False, accepted=False, eligible=False``。
        """
        self.bootstrap()
        result = self._submit_registration_tx(payload)
        if result.get("ok"):
            self.sync_project_module()
        return result

    def _submit_registration_tx(self, payload: dict[str, Any]) -> dict[str, Any]:
        project_code = str(
            _pick(
                payload, "project_code", "project_id", "projectId", "project", "项目编号",
                default=P4_PROJECT_CODE,
            )
        )
        registrar = str(
            _pick(payload, "registrar", "operator", "operator_name", "登记人", "登记员", default="项目登记员")
        )
        client_key = _pick(payload, "request_key", "idempotency_key", "request_id", "幂等键")

        with store.edit(self.MODULE):
            rows = store.rows(self.MODULE)
            project = self._find_project(rows, project_code)
            if project is None:
                return {"ok": False, "message": f"实验项目 {project_code} 不存在，无法登记"}

            # 登记提交自身的幂等：同一登记请求键只生成一笔受理。
            if client_key:
                existing_reg = next(
                    (r for r in rows if r.get("kind") == "registration" and r.get("request_key") == str(client_key)),
                    None,
                )
                if existing_reg is not None:
                    receipt = next(
                        (r for r in rows if r.get("kind") == "receipt" and r.get("receipt_no") == existing_reg.get("receipt_no")),
                        None,
                    )
                    return {
                        "ok": True,
                        "duplicate": True,
                        "message": f"该登记请求已受理（登记号 {existing_reg.get('registration_no')}，回执 {existing_reg.get('receipt_no')}），未重复办理",
                        "registration_no": existing_reg.get("registration_no"),
                        "receipt_no": existing_reg.get("receipt_no"),
                        "version": existing_reg.get("form_version"),
                        "handling_no": existing_reg.get("handling_no"),
                        "data": {"registration": deepcopy(existing_reg), "receipt": deepcopy(receipt) if receipt else None},
                    }

            # 1) 定位原表（领取记录）与表式版本。
            form_ref = _pick(payload, "form_id", "form_no", "form_ref", "form", "登记表编号", "原表编号")
            form: dict[str, Any] | None = None
            if form_ref is not None:
                if str(form_ref).isdigit():
                    form = next((r for r in rows if r.get("kind") == "form" and int(r.get("id", -1)) == int(form_ref)), None)
                else:
                    form = next((r for r in rows if r.get("kind") == "form" and r.get("form_no") == str(form_ref)), None)
                if form is None:
                    return {"ok": False, "message": f"找不到已领取的登记表：{form_ref}，请先领取或改用新表登记"}

            explicit_version = _pick(
                payload,
                "form_version", "version", "version_code", "protocol_version", "version_no",
                "方案版本", "表式版本", "版本号",
            )
            if form is not None:
                bound_version = form.get("form_version")
                if explicit_version and str(explicit_version) != str(bound_version):
                    return {
                        "ok": False,
                        "eligible": False,
                        "rebind_blocked": True,
                        "message": (
                            f"原表 {form.get('form_no')} 是 {bound_version} 表式，不能未经说明直接改挂 {explicit_version}；"
                            f"请领取 {explicit_version} 新版登记表后另行办理，原表仍按 {bound_version} 核对。"
                        ),
                        "form_no": form.get("form_no"),
                        "form_version": bound_version,
                        "requested_version": explicit_version,
                    }
            elif explicit_version:
                bound_version = str(explicit_version)
            else:
                latest = self.latest_enablement_receipt(rows, project_code)
                if latest is None:
                    return {"ok": False, "message": "项目尚无生效的方案启用回执，无法确定新表采用的有效版本，请先提交换版启用请求"}
                bound_version = latest["version"]

            version = self._find_version(rows, project_code, bound_version)
            if version is None or version.get("status") != "已批准":
                return {"ok": False, "message": f"登记表绑定的方案版本「{bound_version}」不存在或未获批"}

            latest_enable = self.latest_enablement_receipt(rows, project_code)
            active_version = latest_enable["version"] if latest_enable else None
            is_current = bound_version == active_version
            is_claimed_old_form = (
                form is not None
                and form.get("form_version") != active_version
                and form.get("status") in ("已领取", "填写中", "受理退回")
            )

            # 2) 受理资格判定（旧原表不自动改挂新版）。
            if is_current:
                eligible = True
                eligibility_reason = "按项目当前有效版本办理"
                legacy_notice = None
            elif is_claimed_old_form:
                eligible = True
                eligibility_reason = "换版前已领取的原表，保留按原版本受理资格"
                legacy_notice = (
                    f"该表为换版前领取的 {bound_version} 原表，本次仍按 {bound_version} 原版核对受理；"
                    f"项目当前有效版本为 {active_version}，如需按新版办理请另行领取 {active_version} 登记表。"
                )
            else:
                return {
                    "ok": False,
                    "accepted": False,
                    "eligible": False,
                    "project_code": project_code,
                    "version": bound_version,
                    "active_version": active_version,
                    "message": (
                        f"{bound_version} 已随方案换版停止受理新的原表登记（项目当前有效版本为 {active_version}）；"
                        f"请领取 {active_version} 新版登记表后再提交，未提交的旧表不会被自动改挂新版。"
                    ),
                    "受理资格": "不具备",
                    "required_attachments": deepcopy(version.get("required_attachments", [])),
                }

            # 3) 合并表内填写内容与附件，按所绑定版本核对缺项。
            payload_values = payload.get("values") if isinstance(payload.get("values"), dict) else {}
            values: dict[str, Any] = {field: "" for field in REGISTRATION_FIELDS}
            if form is not None:
                values.update({k: v for k, v in form.get("values", {}).items() if k in REGISTRATION_FIELDS or True})
            values.update({k: str(v) for k, v in payload_values.items() if v is not None})
            for field in REGISTRATION_FIELDS:
                if _pick(payload, field) is not None:
                    values[field] = str(_pick(payload, field))

            if "attachments" in payload:
                attachments = normalize_attachments(payload.get("attachments"))
            elif form is not None:
                attachments = normalize_attachments(form.get("attachments"))
            else:
                attachments = []

            missing_fields = [field for field in REGISTRATION_FIELDS if not str(values.get(field) or "").strip()]
            required = version.get("required_attachments", [])
            missing_attachments = [a for a in required if not attachment_is_present(a, attachments)]

            check = {
                "checked_at": _now(),
                "eligible": eligible,
                "eligibility_reason": eligibility_reason,
                "missing_fields": missing_fields,
                "missing_attachments": [{"code": a.get("code"), "name": a.get("name")} for a in missing_attachments],
                "missing_attachment_names": [a["name"] for a in missing_attachments],
            }

            if missing_fields or missing_attachments:
                if form is not None:
                    form["values"] = values
                    form["attachments"] = attachments
                    form["last_check"] = check
                    form.setdefault("submissions", []).append(
                        {
                            "submitted_at": _now(),
                            "result": "缺件退回",
                            "missing_fields": missing_fields,
                            "missing_attachment_names": check["missing_attachment_names"],
                        }
                    )
                parts = []
                if missing_fields:
                    parts.append(f"缺少必填项「{'、'.join(missing_fields)}」")
                if missing_attachments:
                    parts.append(
                        f"缺少 {bound_version} 要求的附件：{'、'.join(a['name'] for a in missing_attachments)}"
                    )
                message = (
                    f"原表（{bound_version}）{'具备换版前领取受理资格' if legacy_notice else '具备受理资格'}，"
                    f"但材料不齐：{'；'.join(parts)}。请补齐后重新提交，系统不会把原表改挂到其他版本。"
                )
                return {
                    "ok": False,
                    "accepted": False,
                    "eligible": True,
                    "legacy_claim": bool(legacy_notice),
                    "notice": legacy_notice,
                    "message": message,
                    "project_code": project_code,
                    "form_no": form.get("form_no") if form else None,
                    "version": bound_version,
                    "active_version": active_version,
                    "missing_fields": missing_fields,
                    "missingFields": missing_fields,
                    "missing_attachments": check["missing_attachments"],
                    "missingAttachments": check["missing_attachments"],
                    "missing_attachment_names": check["missing_attachment_names"],
                    "missingAttachmentNames": check["missing_attachment_names"],
                    "required_attachments": deepcopy(required),
                    "requiredAttachments": deepcopy(required),
                    "values": values,
                    "受理资格": "具备（待补件）",
                    "缺必填项": missing_fields,
                    "缺件材料": check["missing_attachment_names"],
                }

            # 4) 齐全且有资格 → 受理，生成登记记录与登记回执（快照当时版本）。
            handling_no = max((int(r.get("handling_no", 0)) for r in rows if r.get("kind") == "registration" and r.get("project_code") == project_code), default=0) + 1
            registration_no = str(values.get("登记编号") or f"DJ-{project_code}-{bound_version}-{handling_no:03d}").strip()
            if any(r.get("kind") == "registration" and r.get("registration_no") == registration_no for r in rows):
                registration_no = f"{registration_no}-{self._next_id(rows):04d}"
            receipt_no = f"RCPT-{registration_no}"
            reg_id = self._next_id(rows)
            receipt_id = reg_id + 1
            stamp = _now()
            approval_snapshot = {
                key: version.get(key)
                for key in ("protocol_code", "title", "approval_no", "approval_date", "approver", "approval_basis")
            }
            registration = {
                "id": reg_id,
                "kind": "registration",
                "registration_no": registration_no,
                "receipt_no": receipt_no,
                "receipt_id": receipt_id,
                "request_key": str(client_key) if client_key else f"reg:{project_code}:{registration_no}",
                "project_code": project_code,
                "handling_no": handling_no,
                "form_version": bound_version,
                "version_id": version.get("id"),
                "form_no": form.get("form_no") if form else None,
                "registrar": registrar,
                "values": values,
                "attachments": attachments,
                "status": "已受理",
                "accepted_at": stamp,
                "legacy_claim": bool(legacy_notice),
            }
            receipt = {
                "id": receipt_id,
                "kind": "receipt",
                "receipt_no": receipt_no,
                "receipt_type": "registration",
                "project_code": project_code,
                "protocol_code": version.get("protocol_code"),
                "version": bound_version,
                "sequence": len([r for r in rows if r.get("kind") == "receipt"]) + 1,
                "switch_id": latest_enable.get("id") if latest_enable and bound_version == active_version else None,
                "registration_id": reg_id,
                "request_key": registration["request_key"],
                "handling_no": handling_no,
                "effective_from_handling": handling_no,
                "status": "有效",
                "issued_at": stamp,
                "operator": registrar,
                "approval": deepcopy(approval_snapshot),
                "required_attachments": deepcopy(required),
                "provided_attachments": deepcopy(attachments),
                "message": (
                    f"第 {handling_no} 笔登记按方案 {bound_version} 受理完成；批准依据（{version.get('approval_no')}）"
                    f"与本次采用的 {len(required)} 项附件已随回执快照固化。"
                    + (f" {legacy_notice}" if legacy_notice else "")
                ),
            }
            rows.append(registration)
            rows.append(receipt)
            if form is not None:
                form["status"] = "已受理"
                form["values"] = values
                form["attachments"] = attachments
                form["last_check"] = check
                form["registration_no"] = registration_no
                form["receipt_no"] = receipt_no
                form["submissions"].append(
                    {"submitted_at": stamp, "result": "已受理", "registration_no": registration_no, "receipt_no": receipt_no}
                )

            message = (
                f"第 {handling_no} 笔登记已按方案 {bound_version} 完整受理，登记号 {registration_no}，"
                f"回执 {receipt_no}；本笔采用附件：{'、'.join(a['name'] for a in required)}。"
            )
            return {
                "ok": True,
                "accepted": True,
                "eligible": True,
                "duplicate": False,
                "legacy_claim": bool(legacy_notice),
                "notice": legacy_notice,
                "message": message,
                "project_code": project_code,
                "registration_no": registration_no,
                "registrationNo": registration_no,
                "receipt_no": receipt_no,
                "receiptNo": receipt_no,
                "version": bound_version,
                "active_version": active_version,
                "handling_no": handling_no,
                "handlingNo": handling_no,
                "adopted_attachments": deepcopy(required),
                "adoptedAttachments": deepcopy(required),
                "provided_attachments": deepcopy(attachments),
                "回执编号": receipt_no,
                "受理序号": handling_no,
                "registration": deepcopy(registration),
                "receipt": deepcopy(receipt),
                "data": {"registration": deepcopy(registration), "receipt": deepcopy(receipt)},
            }


switch_service = SchemeSwitchService()
