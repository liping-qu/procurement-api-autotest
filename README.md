# 企业采购与审批管理系统 · 接口自动化测试框架

![API Autotest](https://github.com/liping-qu/procurement-api-autotest/actions/workflows/api-tests.yml/badge.svg)

针对 [purchase-approval-system](https://github.com/liping-qu/purchase-approval-system) 编写的接口自动化测试框架，基于 **Python + pytest + requests + PyYAML + jsonschema + Allure**，并接入 **GitHub Actions** 持续集成回归。

## 测试覆盖概览

| 模块 | 文件 | 覆盖重点 | 设计方法 |
| --- | --- | --- | --- |
| 认证与令牌 | `testcases/test_auth.py` | 登录、错误提示防枚举、Token 缺失/篡改载荷/篡改签名、改密后旧 Token 立即失效 | 等价类、安全测试、xfail 跟踪已知缺陷 |
| 参数校验 | `testcases/test_validation.py` | 事由 1–500 字、明细 1–50 行、数量 1–9999、单价精度、非法 action、0 调库存 | YAML 数据驱动、等价类 + 边界值 |
| 权限与越权 | `testcases/test_permission_matrix.py` | 5 角色 × 核心接口准入矩阵、不可见单据统一 404 防枚举、禁止自审、跨部门负责人越权 | `parametrize` 权限矩阵、水平/垂直越权 |
| 业务与异常 | `testcases/test_purchase_flow.py` | 草稿→编辑→提交→撤回→审批→下单→入库→库存与流水核验；驳回终态、重复审批/下单/入库 409、库存不足 409、`Idempotency-Key` 幂等回放与冲突 | 场景法、状态迁移、幂等与异常注入 |
| 接口契约 | `testcases/test_contract.py` | 统一信封 `{success, code, message, data, traceId}` JSON Schema、分页结构 | 契约测试 |

## 目录结构

```text
procurement-api-autotest/
├── config/config.yaml              # 环境地址、5 角色演示账号与种子 ID（支持 API_BASE_URL 覆盖）
├── data/                           # YAML 测试数据（数据与脚本分离）
│   ├── login.yaml
│   └── purchase_request_validation.yaml
├── common/
│   ├── config.py                   # 配置与 YAML 加载器
│   ├── client.py                   # requests.Session 封装 + 自动挂载请求/响应到 Allure
│   └── assertions.py               # 统一信封、HTTP 状态码与业务码成对断言
├── api/procurement.py              # 接口对象封装（Auth / Request / Approval / Order / Inventory / Admin）
├── testcases/                      # 按业务模块拆分的 pytest 用例
├── conftest.py                     # 5 角色 session 级 Token 复用 + 用例级独立造数/清理 fixture
├── pytest.ini                      # 标记定义与 Allure 输出目录
└── .github/workflows/api-tests.yml # CI：拉起 MySQL + Redis + 被测后端，执行全量接口回归并归档 Allure 结果
```

## 快速运行

### 1. 启动被测系统

参考 [purchase-approval-system](https://github.com/liping-qu/purchase-approval-system) 启动后端（默认 `http://localhost:8080`）。

### 2. 安装依赖并运行测试

```bash
pip install -r requirements.txt

# 运行全量用例
pytest

# 仅跑冒烟用例
pytest -m smoke

# 指定其他被测环境地址
API_BASE_URL=http://127.0.0.1:8080 pytest
```

### 3. 查看 Allure 报告

```bash
allure serve reports/allure-results
```

## 框架设计要点

- **零用例耦合**：业务用例通过 fixture 现造现用独立申请单，需要修改账号状态的用例由管理员临时建号并在 teardown 自动删除，支持任意单跑与乱序执行。
- **失败现场留存**：`ApiClient` 自动将每次请求的 URL、请求体、HTTP 状态码与响应体作为附件写入 Allure，失败时无需重新抓包即可定位。
- **缺陷显式追踪**：登录失败返回 HTTP 200（与接口约定“业务异常 4xx”不一致）已标记 `@pytest.mark.xfail(strict=True)`，修复后会自动提示转正。
