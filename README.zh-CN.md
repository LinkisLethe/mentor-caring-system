# 导师关怀管理系统

[![Flask](https://img.shields.io/badge/Flask-Python%203.12-000000?style=flat-square&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![Validation](https://img.shields.io/github/actions/workflow/status/LinkisLethe/BNBU_MCS/validate.yml?branch=main&style=flat-square&label=validation)](https://github.com/LinkisLethe/BNBU_MCS/actions/workflows/validate.yml)
[![License](https://img.shields.io/badge/license-MIT-2ea44f?style=flat-square)](LICENSE)

[English](README.md) · [完整更新记录](CHANGELOG.md)

Mentor Caring System（MCS）是一个使用 Flask 开发的学生关怀流程管理系统。项目把组织设置、角色分配、导师安排、学生记录、预约、沟通、特殊案例、数据导入和记录导出整合在同一套权限体系中。公开版本保留了 V12 的应用结构和运行说明，同时将私人账号、学校标识、凭据、数据库及仅用于提交的文件替换或移除。

## 系统功能与结构

### 主要流程

- 系统提供管理员、院系顾问、导师、MCP 协调员、学生和支持人员 6 类角色视图。
- 组织数据覆盖学院、系、专业、教师、院系顾问、协调员、导师、MCP 小组及学生分配关系。
- 学生详情页可以按学年查看当前及历史小组、导师和访谈记录。
- 导师可以搜索学生、管理访谈记录、查看组员、发送预约邀请、设置可用时间段并跟进已确认预约。
- 学生可以查看导师信息、阅读和回复允许范围内的消息、接受预约邀请并选择可用时间段。
- 院系顾问和协调员可以在各自权限范围内查看记录、处理特殊案例、发送消息并导出筛选后的数据。
- Excel 导入会在写入数据库前校验组织与分配数据；Word 和 Excel 导出会直接生成下载文件，不作为长期业务文件保存。
- 活动日志、权限检查、同专业约束、有效角色检查和查询范围控制都在应用层执行。

V2 至 V12 的完整修改记录，包括预约、导入、消息、角色、初始化数据、页面导航和导出调整，保存在 [CHANGELOG.md](CHANGELOG.md)。

### 应用结构

代码在主要目录中保持 MVC 和三层架构的职责划分：

- 边界对象和页面渲染：`app/templates`
- 控制对象和路由协调：`app/controller`
- 实体对象和数据库模型：`app/models`
- 查询、校验、序列化和导出映射：`app/models/mappers`
- 权限、表单校验和时区工具：`app/utils`
- 持久层：通过共享 `db` 对象使用 Flask-SQLAlchemy
- 回归测试和规则测试：`tests`

`app/controller/workflow_controller.py` 负责协调涉及多个实体的操作，例如分配、记录、消息、预约和数据库写入。导入校验与查询映射不放在模板中，因此角色权限和数据过滤可以单独测试。

## 安装与配置

### 环境要求

推荐使用 Python 3.12。主要依赖包括 Flask、Flask-SQLAlchemy、PyMySQL、openpyxl、python-docx 和 python-dotenv。

直接安装依赖：

```bash
python -m pip install -r requirements.txt
```

Windows 可选虚拟环境：

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

macOS 或 Linux 可选虚拟环境：

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

### 环境变量

默认配置使用 SQLite，不要求配置 SMTP。只有需要修改数据库或邮件设置时，才复制示例文件：

```powershell
Copy-Item .env.example .env
```

```bash
cp .env.example .env
```

常用设置如下。所有值都是占位内容，非本地使用前必须自行替换。

```dotenv
DB_MODE=sqlite
SECRET_KEY=replace-with-a-random-secret
DATABASE_URL=mysql+pymysql://user:password@localhost:3306/mcs_demo?charset=utf8mb4
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
MAIL_FROM=
SMTP_USE_TLS=true
SMTP_USE_SSL=false
SMTP_DELIVERY_DOMAIN=student.example.edu
MCS_STUDENT_EMAIL_DOMAIN=student.example.edu
MCS_STUDENT_ID_LENGTH=10
```

未配置 SMTP 时，站内消息功能仍可正常使用。SQLite 演示数据库位于 `instance/mcs_demo.db`，`instance/` 和生成的数据库不会进入 Git。

### 启动

在仓库根目录初始化演示数据并启动应用。

Windows：

```powershell
python seed_demo_users.py
python run.py
```

macOS 或 Linux：

```bash
python3 seed_demo_users.py
python3 run.py
```

访问 `http://127.0.0.1:5001`。需要使用其他端口时：

```powershell
$env:PORT="5002"
python run.py
```

```bash
PORT=5002 python3 run.py
```

如需重建 SQLite 演示数据库，删除旧文件后重新初始化：

```powershell
Remove-Item .\instance\mcs_demo.db
python seed_demo_users.py
```

```bash
rm instance/mcs_demo.db
python3 seed_demo_users.py
```

## 演示数据与验证

### 演示账号

公开账号和学生编号均为合成数据，所有初始化账号的本地演示密码都是 `pwd`。

| 角色 | 账号 |
| --- | --- |
| 管理员 | `admin` |
| 院系顾问 | `consultant1` |
| 导师 | `mentor1` |
| 导师 | `mentor5` |
| MCP 协调员 | `coord1` |
| 学生 | `9000000091` |
| 学生 | `9000000092` |
| 学生 | `9000000094` |
| 学生 | `9000000096` |
| 学生 | `9000000098` |
| 支持人员 | `support1` |

`fm_free1` 至 `fm_free4` 是用于手动角色分配测试的额外教师账号。初始化数据中，`mentor1` 有有效小组和历史记录，`mentor5` 保持可分配状态，用于更换导师和分配流程测试。

### 导入与导出检查

源项目中的私有表格包含课程和组织数据，因此没有公开。使用自己的安全测试文件时，仍按原来的顺序操作：

1. 管理员导入与 Appendix A 对应的组织数据。
2. 院系顾问导入与 Appendix B 对应的导师和学生分配数据。
3. 院系顾问导入与 Appendix C 对应的协调员分配数据。

导入预览会在写入前报告格式、权限范围、专业、小组和分配冲突。导出页面会即时生成筛选后的 Excel 或 Word 文件；上传文件和导出结果不会作为长期记录保存。

### 测试

运行与 CI 相同的检查：

```bash
python -m compileall -q app run.py seed_demo_users.py
python -m unittest discover -s tests -q
python -c "from app import create_app; app = create_app(); print('create_app ok')"
```

公开测试集共有 66 项。由于私有源表格不公开，其中 2 项表格样例测试会明确跳过；模型、角色、路由、导出、通知、初始化和工作流测试仍会运行。

### 数据处理与许可证

`.env`、SQLite 数据库、上传文件、生成的导出文件、私有表格、`.venv/`、`__pycache__/` 和其他缓存均不进入版本控制。仓库只包含合成演示数据，没有按生产环境部署。源码使用 [MIT License](LICENSE)。
