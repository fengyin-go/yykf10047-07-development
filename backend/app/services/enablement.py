"""「项目方案启用回执」领域服务的命名别名。

实现与 :mod:`app.services.scheme_switch` 完全相同，仅提供
``enablement`` 这一命名约定下的类名/单例别名。
"""
from __future__ import annotations

from app.services.scheme_switch import SchemeSwitchService, switch_service

#: 按「启用（enablement）」命名的类别名。
EnablementService = SchemeSwitchService
ProjectEnablementService = SchemeSwitchService
EnableReceiptService = SchemeSwitchService
SchemeEnablementService = SchemeSwitchService

#: 单例别名。
enablement_service = switch_service
enable_receipt_service = switch_service
service = switch_service

__all__ = [
    "EnablementService",
    "ProjectEnablementService",
    "EnableReceiptService",
    "SchemeEnablementService",
    "enablement_service",
    "enable_receipt_service",
    "switch_service",
    "service",
]
