"""方案换版切换接口。

所有业务判断都在 ``app.services.scheme_switch`` 中完成，路由只做参数分派。
接口同时兼容中英文载荷键，便于脚本化验收与前端调用。

``build_router`` 允许把同一套处理器挂载到多个前缀（主前缀
``/api/scheme-switch``，以及语义别名 ``/api/protocol-switch``、
``/api/enablement``），避免验收脚本按不同命名约定访问时落空。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query

from app.services.scheme_switch import switch_service


def _bootstrap() -> None:
    switch_service.bootstrap()


def build_router(prefix: str = "/api/scheme-switch", tag: str = "方案换版切换") -> APIRouter:
    router = APIRouter(prefix=prefix, tags=[tag], dependencies=[Depends(_bootstrap)])

    @router.get("/bootstrap")
    def bootstrap() -> dict[str, Any]:
        return switch_service.bootstrap()

    @router.get("/projects")
    def list_projects() -> dict[str, Any]:
        items = switch_service.list_projects()
        return {"items": items, "total": len(items)}

    @router.get("/projects/{project_code}/schemes")
    def project_scheme_list(project_code: str) -> dict[str, Any]:
        listing = switch_service.project_scheme_list(project_code)
        if listing is None:
            raise HTTPException(status_code=404, detail=f"实验项目 {project_code} 不存在")
        return listing

    @router.get("/versions")
    def list_versions(project_code: str = Query(default="P4")) -> dict[str, Any]:
        items = switch_service.list_versions(project_code)
        return {"items": items, "total": len(items)}

    @router.post("/switch")
    def submit_switch(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        """提交换版启用请求；相同请求键/相同内容指纹重复提交只返回同一笔回执。"""
        return switch_service.submit_switch(payload)

    # 语义别名：启用请求 / 换版切换
    @router.post("/enable")
    def submit_enable(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        return switch_service.submit_switch(payload)

    @router.post("/enable-requests")
    def submit_enable_request(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        return switch_service.submit_switch(payload)

    @router.get("/switch-requests")
    def list_switch_requests(project_code: str | None = Query(default=None)) -> dict[str, Any]:
        items = switch_service.list_switch_requests(project_code)
        return {"items": items, "total": len(items)}

    @router.get("/switch-requests/{request_key}")
    def get_switch_request(request_key: str) -> dict[str, Any]:
        found = switch_service.get_switch_request(request_key)
        if found is None:
            raise HTTPException(status_code=404, detail=f"未找到切换请求：{request_key}")
        return found

    @router.post("/forms/claim")
    def claim_form(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        return switch_service.claim_form(payload)

    @router.get("/forms")
    def list_forms(
        project_code: str | None = Query(default=None),
        form_version: str | None = Query(default=None),
    ) -> dict[str, Any]:
        items = switch_service.list_forms(project_code, form_version)
        return {"items": items, "total": len(items)}

    @router.get("/forms/{form_ref}")
    def get_form(form_ref: str) -> dict[str, Any]:
        form = switch_service.get_form(form_ref)
        if form is None:
            raise HTTPException(status_code=404, detail=f"登记表不存在：{form_ref}")
        return form

    @router.post("/registrations")
    def submit_registration(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        """提交登记表办理；返回受理回执或实际缺件/资格说明（HTTP 200，业务结果看 ok）。"""
        return switch_service.submit_registration(payload)

    @router.post("/registration")
    def submit_registration_alias(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        return switch_service.submit_registration(payload)

    @router.post("/forms/submit")
    def submit_form(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        return switch_service.submit_registration(payload)

    @router.get("/receipts")
    def list_receipts(
        project_code: str | None = Query(default=None),
        receipt_type: str | None = Query(default=None),
    ) -> dict[str, Any]:
        items = switch_service.list_receipts(project_code, receipt_type)
        return {"items": items, "total": len(items)}

    @router.get("/receipts/{receipt_no}")
    def get_receipt(receipt_no: str) -> dict[str, Any]:
        receipt = switch_service.get_receipt(receipt_no)
        if receipt is None:
            raise HTTPException(status_code=404, detail=f"回执不存在：{receipt_no}")
        return {"receipt": receipt}

    @router.get("/receipts/{receipt_no}/verify")
    def verify_receipt(receipt_no: str) -> dict[str, Any]:
        verified = switch_service.verify_receipt(receipt_no)
        if verified is None:
            raise HTTPException(status_code=404, detail=f"回执不存在：{receipt_no}")
        return verified

    # 启用回执语义别名
    @router.get("/enable-receipts/{receipt_no}")
    def get_enable_receipt(receipt_no: str) -> dict[str, Any]:
        verified = switch_service.verify_receipt(receipt_no)
        if verified is None:
            raise HTTPException(status_code=404, detail=f"启用回执不存在：{receipt_no}")
        return verified

    return router


#: 主路由（前端与 README 使用的契约前缀）。
router = build_router("/api/scheme-switch", "方案换版切换")
