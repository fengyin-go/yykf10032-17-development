# 设备运维协作台

巡检员、设备主管和维修班组协同制定巡检计划、记录巡检结果、上报设备故障并跟踪维修进度。

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/routers/patrol_route.py  路线导入预览/版本/交接/任务详情接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/route_version.py  点位表解析、D/B 影响分析与版本发布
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
| 设备台账 | `equipment` | 设备 | 设备编号、设备名称、规格型号 |
| 巡检计划 | `patrol_plan` | 计划单 | 巡检区域、巡检周期、负责班组 |
| 巡检任务 | `patrol_task` | 任务单 | 关联计划、巡检设备、任务日期 |
| 巡检记录 | `check_result` | 巡检记录 | 关联任务、巡检项目、检查结果 |
| 故障上报 | `fault_report` | 故障单 | 故障设备、故障现象、发现时间 |
| 维修派单 | `repair_order` | 维修单 | 关联故障、维修班组、维修人员 |
| 配件管理 | `spare_part` | 配件 | 配件编号、配件名称、适用设备 |
| 巡检路线 | `patrol_route` | 路线 | 路线名称、覆盖区域、巡检点位 |
| 仪表抄录 | `meter_reading` | 抄表单 | 仪表编号、安装位置、上次读数 |
| 设备校准 | `calibration` | 校准单 | 设备编号、校准项目、标准值 |
| 安全检查 | `safety_check` | 检查单 | 检查区域、检查项目、检查结果 |
| 能耗分析 | `energy_usage` | 能耗记录 | 设备编号、用电度数、用气立方 |
| 加班管理 | `overtime_work` | 加班单 | 申请人、加班事由、加班日期 |
| 工具借用 | `tools_borrow` | 借用单 | 工具名称、工具编号、借用人员 |
| 外委修理 | `external_repair` | 委外单 | 委外设备、故障描述、委外厂商 |
| 巡检标准 | `check_standard` | 标准单 | 标准名称、适用设备、检查项目 |
| 值班日志 | `patrol_log` | 日志 | 值班日期、值班人员、本班事项 |
| 人员培训 | `training` | 培训记录 | 培训主题、培训对象、培训日期 |
| 设备调拨 | `equip_transfer` | 调拨单 | 设备编号、调出部门、调入部门 |
| 保养记录 | `maintain_record` | 保养单 | 设备编号、保养类型、保养内容 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 每个模块在 `backend/app/services/<模块>.py` 中维护领域逻辑。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 巡检路线版本化与班次交接

巡检路线支持点位文件批量导入，先预览、后确认，解决「排班审核中」与「上一班已打印路线
在外巡检」两个版本并行交接的问题。

### 核心规则

- 班组可检查的点位只取自路线 `versions` 中最近一次**已确认**的版本；
- 上传点位文件只生成 `import_preview`，**未经确认绝不改变班组可检查点位**；
- 预览列明新增 D、撤下 B、保留 K；点位号漏填会标出上传表的**原始行号**（表头为第 1 行）；
- 确认后生成新路线版本；已签到任务的凭据锁定出发版本，新版本不影响原班；
- 巡检任务提交前核对凭据内全部应查点位，缺查不能提交；
- 已登记的检查结果保留来源路线、来源版本与来源点位；
- 路线停用后不能再发新的签到申请、不能再导入点位表，原有签到凭据继续有效，
  且不会因此产生新的签到任务。

### 专用接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/patrol_route/{id}/import-preview` | 上传点位文件文本，生成导入预览（D/B 影响、漏填行号） |
| GET | `/api/patrol_route/{id}/import-preview` | 查看待确认预览 |
| POST | `/api/patrol_route/{id}/confirm-import` | 确认预览，发布新可执行版本（停用路线审批失败） |
| POST | `/api/patrol_route/{id}/discard-import` | 作废预览，可执行点位不变 |
| GET | `/api/patrol_route/{id}/versions` | 路线版本历史 |
| GET | `/api/patrol_route/{id}/handoff` | 班次交接视图：B 归原班、D 归下一班 |
| GET | `/api/patrol_task/{id}/detail` | 任务详情：凭据、应查/已查/缺查点位、结果来源、交接 |
| POST | `/api/patrol_task/{id}/points/check` | 现场登记点位检查（点位须在凭据版本内） |

### 验收场景

第一班带 A、B、C 签到 → A 点完成测温 → 排班侧上传 A、C、D 点位表（仅预览）→
原班仍可测 B、不能测 D，已测 A 带原路线来源 → 确认发布 V2 → 原班凭据不变、
下一班签到取 V2（可测 D、不再查 B）→ 停用路线后新签到申请审批失败、旧凭据仍可用。
对应自动化测试见 `backend/tests/test_route_version.py`。
