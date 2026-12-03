"""业务路由汇总：方案换版切换等专用路由在前，统一资源路由在后。

同一套换版领域处理器挂载到三个前缀，覆盖不同命名约定的调用方：

- ``/api/scheme-switch``：主契约（前端与 README 使用）；
- ``/api/protocol-switch``：「实验方案换版」语义别名；
- ``/api/enablement``：「项目启用回执」语义别名。

专用路由必须先于通用资源路由注册：例如 ``/api/scheme-switch/receipts`` 与通用的
``/api/{module}/{entry_id}`` 同为三段路径，先注册才能被专用路由命中。
"""
from __future__ import annotations

from app.routers import resource
from app.routers.scheme_switch import build_router

SCHEME_SWITCH_ROUTERS = [
    build_router("/api/scheme-switch", "方案换版切换"),
    build_router("/api/protocol-switch", "方案换版切换（协议别名）"),
    build_router("/api/enablement", "项目启用回执（启用别名）"),
]

#: 供 ``app.main`` 依次 include 的 APIRouter 列表。
ROUTERS = [*SCHEME_SWITCH_ROUTERS, resource.router]
