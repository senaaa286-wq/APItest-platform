# 接口测试平台

一个基于 Python + FastAPI + SQLite 的接口测试平台 MVP，覆盖：

- 项目管理
- 环境管理
- 接口调试
- 用例管理
- 变量提取
- 断言配置
- 测试套件执行
- 测试报告

## 启动

```bash
cd "/Users/neao/Documents/New project/api_test_platform"
../.venv/bin/python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

浏览器访问：

```text
http://127.0.0.1:8000
```

## 登录

首次启动会自动创建初始管理员账号：

```text
用户名：admin
密码：123456
```

登录页支持注册新账号，注册成功后会自动登录。

## 数据库

SQLite 数据库会自动创建在：

```text
api_test_platform/data/api_test_platform.sqlite3
```

首次启动会自动写入一个示例项目、环境、用例和测试套件。
