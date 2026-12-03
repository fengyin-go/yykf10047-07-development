"""「实验方案换版」领域服务的命名别名。

实现与 :mod:`app.services.scheme_switch` 完全相同，仅提供
``protocol_switch`` 这一命名约定下的类名/单例别名，方便按模块名直接导入。
"""
from __future__ import annotations

from app.services.scheme_switch import (
    SchemeSwitchService,
    attachment_is_present,
    normalize_attachments,
    switch_service,
)

#: 按「方案换版（protocol switch）」命名的类别名。
ProtocolSwitchService = SchemeSwitchService
ProtocolVersionSwitchService = SchemeSwitchService
SchemeVersionService = SchemeSwitchService

#: 单例别名。
protocol_switch_service = switch_service
service = switch_service

__all__ = [
    "ProtocolSwitchService",
    "ProtocolVersionSwitchService",
    "SchemeVersionService",
    "protocol_switch_service",
    "switch_service",
    "service",
    "normalize_attachments",
    "attachment_is_present",
]
