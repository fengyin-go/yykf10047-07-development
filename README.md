# 实验记录协作台

实验室人员协同管理实验方案、试剂配制批次和观测记录，按项目归属核对实验结论。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 实验项目 | `project` | 实验项目 | 项目名称、立项日期、研究目标 |
| 实验方案 | `protocol` | 实验方案 | 方案编号、方案版本、适用范围 |
| 试剂配制 | `reagent` | 试剂配制 | 试剂名称、配制日期、批次编号 |
| 样本登记 | `sample` | 样本 | 样本编号、样本类型、采集日期 |
| 观测记录 | `observation` | 观测记录 | 观测时间、观测指标、测量数值 |
| 仪器校准 | `instrument` | 仪器校准 | 仪器名称、校准日期、校准结果 |
| 实验结论 | `conclusion` | 实验结论 | 结论编号、关联方案、结论摘要 |
| 偏差记录 | `deviation` | 偏差记录 | 偏差描述、发现时间、影响评估 |
| 温控日志 | `temperature` | 温控日志 | 记录时间、设定温度、实际温度 |
| 耗材领用 | `consumable` | 耗材领用 | 耗材名称、领用数量、领用日期 |
| 标本制作 | `specimen` | 标本制作 | 标本编号、来源样本、制作方法 |
| 培养监测 | `culture` | 培养监测 | 培养基批号、接种日期、生长状态 |
| 灭菌记录 | `sterilization` | 灭菌记录 | 灭菌方法、灭菌温度、持续时间 |
| 溶液标定 | `solution` | 溶液标定 | 溶液名称、标定日期、标定浓度 |
| 检测方法 | `method` | 检测方法 | 方法编号、方法来源、适用范围 |
| 方法验证 | `validation` | 方法验证 | 验证方法、验证参数、回收率值 |
| 废液处理 | `waste` | 废液处理 | 废液类型、产生日期、处理方式 |
| 安全巡检 | `safety` | 安全巡检 | 巡检日期、巡检区域、隐患描述 |
| 标准物质 | `reference` | 标准物质 | 物质名称、证书编号、定值日期 |
| 同行评审 | `review` | 同行评审 | 评审编号、评审意见、评审日期 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 方案换版启用（P4 / V2 · V3 · V4）

在通用 18（实际 20）个资源模块之外，新增了一条跨实体的「方案换版切换 + 项目启用回执」
领域链路，代码位于：

- `backend/app/scheme_scenario.py`：P4 场景台账（项目 P4、获批版本 V2/V3/V4、
  历史 V2 启用回执与完整登记回执、登记员已领取且填到一半的 V2 原表）。
- `backend/app/services/scheme_switch.py`：全部业务规则（幂等切换、受理资格、
  实际缺件、回执快照核对、项目方案清单同步）。
- `backend/app/routers/scheme_switch.py`：专用接口，前缀 `/api/scheme-switch`
  （路由先于通用 `/{module}` 注册）。
- `frontend/src/views/SchemeSwitchView.vue` + `frontend/src/api/scheme-switch.ts`：
  导航「方案换版启用」（路径 `/scheme-switch`）的操作页面。
- `backend/tests/test_scheme_switch.py`：覆盖验收叙述的 15 条用例。

### 场景规则

- V2 必备附件为「方案正文、伦理审查批件」；V3 另需「数据安全评估表」；
  V4 另需「生物安全备案凭证」（两种新增件不同）。
- 每次换版启用生成唯一**项目启用回执**，回执写明「自第 N 笔登记办理起采用新版本」，
  并快照当时的批准依据（批准文号/日期/审批人/依据全文）与附件清单。
- 同一份切换请求（`request_key`/`idempotency_key`，或缺省时按
  项目+目标版本+操作人+请求号+备注的内容指纹）重复提交，只返回同一笔有效回执，
  不新增切换记录与回执；响应丢失后凭请求键可查到同一次生效。
- 同一项目同一时刻只有一个「当前有效」版本（最新一笔生效切换）；一次登记办理
  只绑定一个版本，项目方案清单同步显示 `当前有效 / 历史启用（已换版）/ 已获批未启用`。
- 换版前已领取的 V2 原表继续提交时仍按 V2 原版判定：有资格但缺字段/附件时返回
  具体缺项；未领取过的旧版新表判定为无受理资格；把原表改挂新版本会被拦截并提示。
- 已按 V2 受理的记录与历史回执保存不可改写的快照，切换后仍可核对批准依据与当时附件。
- 启用状态会同步写入通用「实验项目」模块中 P4 行的 `方案清单` / `当前有效方案` 字段。

### 主要接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/scheme-switch/projects/P4/schemes` | 项目方案清单 + 当前有效版本 + 回执/表单/登记汇总 |
| GET | `/api/scheme-switch/versions?project_code=P4` | 获批版本及其附件要求、批准依据 |
| POST | `/api/scheme-switch/switch` | 提交换版启用请求（幂等；兼容 `/enable`、`/enable-requests`） |
| GET | `/api/scheme-switch/switch-requests/{request_key}` | 按请求键查切换请求与唯一有效回执 |
| GET | `/api/scheme-switch/switch-requests?project_code=P4` | 切换请求列表 |
| POST | `/api/scheme-switch/forms/claim` | 领取某版本空白登记表 |
| GET | `/api/scheme-switch/forms` / `/forms/{form_ref}` | 登记表列表/详情 |
| POST | `/api/scheme-switch/registrations` | 提交登记表办理（资格+缺件或受理回执；兼容 `/registration`、`/forms/submit`） |
| GET | `/api/scheme-switch/receipts?project_code=P4` | 回执台账 |
| GET | `/api/scheme-switch/receipts/{receipt_no}` | 回执原始快照 |
| GET | `/api/scheme-switch/receipts/{receipt_no}/verify` | 核对批准依据与附件快照一致性 |

业务失败（缺件、无资格、版本未获批等）沿用本仓约定：HTTP 200，响应体 `ok: false`
并带中文 `message` 与结构化 `missing_fields` / `missing_attachment_names` / `eligible`；
资源不存在返回 404。请求载荷兼容中英文与驼峰键名（如 `project_code`/`projectId`/`项目编号`、
`version`/`targetVersion`/`方案版本`、`request_key`/`idempotencyKey`/`幂等键`）。

### 自测

```bash
cd backend
.venv/bin/python -m pytest tests/ -q          # 23 条用例（含 15 条换版场景）
# 或走真实 HTTP：启动 ./run.sh 后访问前端 /scheme-switch，
# 或运行 /tmp 之外的脚本化验收（服务层与 HTTP 全流程均已验证）。
cd ../frontend && npm run typecheck && npm run build
```

