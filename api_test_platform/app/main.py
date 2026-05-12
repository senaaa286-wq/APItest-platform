from __future__ import annotations

import time
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from . import database
from .runner import coerce_list, coerce_mapping, run_case, run_debug


app = FastAPI(title="接口测试平台", version="0.1.0")
BASE_DIR = database.BASE_DIR
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "app" / "static")), name="static")
SESSION_COOKIE = "api_test_session"
PUBLIC_PATHS = {
    "/login",
    "/health",
    "/favicon.ico",
    "/api/auth/login",
    "/api/auth/register",
    "/api/auth/me",
}


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = ""


class AuthIn(BaseModel):
    username: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=128)


class EnvironmentIn(BaseModel):
    project_id: int
    name: str = Field(min_length=1, max_length=80)
    base_url: str = Field(min_length=1, max_length=300)
    variables: dict[str, Any] | str | None = None


class DebugIn(BaseModel):
    environment_id: int | None = None
    method: str = "GET"
    url: str = Field(min_length=1)
    headers: dict[str, Any] | str | None = None
    query_params: dict[str, Any] | str | None = None
    body: Any = ""


class TestCaseIn(BaseModel):
    project_id: int
    name: str = Field(min_length=1, max_length=120)
    method: str = "GET"
    path: str = Field(min_length=1)
    headers: dict[str, Any] | str | None = None
    query_params: dict[str, Any] | str | None = None
    body: Any = ""
    extractors: list[dict[str, Any]] | str | None = None
    assertions: list[dict[str, Any]] | str | None = None


class SuiteIn(BaseModel):
    project_id: int
    name: str = Field(min_length=1, max_length=120)
    case_ids: list[int]


class SuiteRunIn(BaseModel):
    environment_id: int


def current_user_from_request(request: Request) -> dict[str, Any] | None:
    session_id = request.cookies.get(SESSION_COOKIE)
    user = database.fetch_user_by_session(session_id)
    return database.public_user(user)


def auth_response(user: dict[str, Any], message: str) -> JSONResponse:
    session_id = database.create_session(user["id"])
    response = JSONResponse({"ok": True, "message": message, "user": database.public_user(user)})
    response.set_cookie(
        SESSION_COOKIE,
        session_id,
        httponly=True,
        samesite="lax",
        max_age=7 * 24 * 60 * 60,
    )
    return response


@app.middleware("http")
async def require_login(request: Request, call_next):
    path = request.url.path
    is_public = path in PUBLIC_PATHS or path.startswith("/static/")
    if is_public:
        return await call_next(request)

    user = current_user_from_request(request)
    if user is None:
        if path.startswith("/api/"):
            return JSONResponse({"detail": "请先登录"}, status_code=401)
        return RedirectResponse("/login", status_code=303)
    request.state.user = user
    return await call_next(request)


@app.on_event("startup")
def startup() -> None:
    database.init_db()


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    if current_user_from_request(request):
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(request, "login.html")


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/auth/me")
def auth_me(request: Request) -> dict[str, Any]:
    user = current_user_from_request(request)
    return {"authenticated": user is not None, "user": user}


@app.post("/api/auth/login")
def login(payload: AuthIn) -> JSONResponse:
    username = payload.username.strip()
    user = database.fetch_user_by_username(username)
    if not user or not database.verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    return auth_response(user, "登录成功")


@app.post("/api/auth/register")
def register(payload: AuthIn) -> JSONResponse:
    username = payload.username.strip()
    if len(username) < 3:
        raise HTTPException(status_code=400, detail="用户名至少需要 3 个字符")
    if database.fetch_user_by_username(username):
        raise HTTPException(status_code=409, detail="用户名已存在")
    if len(payload.password) < 6:
        raise HTTPException(status_code=400, detail="密码至少需要 6 个字符")
    user = database.create_user(username, payload.password)
    return auth_response(user, "注册成功")


@app.post("/api/auth/logout")
def logout(request: Request) -> JSONResponse:
    database.delete_session(request.cookies.get(SESSION_COOKIE))
    response = JSONResponse({"ok": True, "message": "已退出登录"})
    response.delete_cookie(SESSION_COOKIE)
    return response


@app.get("/api/bootstrap")
def bootstrap(request: Request) -> dict[str, Any]:
    return {
        "user": getattr(request.state, "user", None),
        "projects": database.fetch_all("projects", "id ASC"),
        "environments": database.fetch_all("environments", "id ASC"),
        "test_cases": database.fetch_all("test_cases", "id ASC"),
        "suites": database.fetch_all("suites", "id ASC"),
        "runs": database.fetch_all("runs", "id DESC"),
        "examples": {
            "extractors": [
                {"name": "token", "source": "json", "expression": "$.data.token"},
                {"name": "trace_id", "source": "header", "expression": "x-trace-id"},
                {"name": "order_id", "source": "regex", "expression": "orderId=(\\d+)"},
            ],
            "assertions": [
                {"type": "status_code", "operator": "eq", "expected": 200},
                {"type": "json_path", "expression": "$.code", "operator": "eq", "expected": 0},
                {"type": "body_contains", "operator": "contains", "expected": "success"},
                {"type": "response_time", "operator": "lt", "expected": 1000},
            ],
        },
    }


@app.post("/api/projects")
def create_project(payload: ProjectIn) -> dict[str, Any]:
    return database.insert_record(
        "projects",
        {
            "name": payload.name.strip(),
            "description": payload.description.strip(),
        },
    )


@app.delete("/api/projects/{project_id}")
def delete_project(project_id: int) -> dict[str, bool]:
    database.delete_record("projects", project_id)
    return {"ok": True}


@app.put("/api/projects/{project_id}")
def update_project(project_id: int, payload: ProjectIn) -> dict[str, Any]:
    existing = database.fetch_by_id("projects", project_id)
    if not existing:
        raise HTTPException(status_code=404, detail="项目不存在")
    updated = database.update_record(
        "projects",
        project_id,
        {
            "name": payload.name.strip(),
            "description": payload.description.strip(),
        },
    )
    if not updated:
        raise HTTPException(status_code=404, detail="项目不存在")
    return updated


@app.post("/api/environments")
def create_environment(payload: EnvironmentIn) -> dict[str, Any]:
    project = database.fetch_by_id("projects", payload.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    variables = coerce_mapping(payload.variables)
    return database.insert_record(
        "environments",
        {
            "project_id": payload.project_id,
            "name": payload.name.strip(),
            "base_url": payload.base_url.strip(),
            "variables": database.dumps(variables),
        },
    )


@app.delete("/api/environments/{environment_id}")
def delete_environment(environment_id: int) -> dict[str, bool]:
    database.delete_record("environments", environment_id)
    return {"ok": True}


@app.put("/api/environments/{environment_id}")
def update_environment(environment_id: int, payload: EnvironmentIn) -> dict[str, Any]:
    existing = database.fetch_by_id("environments", environment_id)
    if not existing:
        raise HTTPException(status_code=404, detail="环境不存在")
    project = database.fetch_by_id("projects", payload.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    try:
        variables = coerce_mapping(payload.variables)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    updated = database.update_record(
        "environments",
        environment_id,
        {
            "project_id": payload.project_id,
            "name": payload.name.strip(),
            "base_url": payload.base_url.strip(),
            "variables": database.dumps(variables),
        },
    )
    if not updated:
        raise HTTPException(status_code=404, detail="环境不存在")
    return updated


@app.post("/api/debug")
def debug_request(payload: DebugIn) -> dict[str, Any]:
    environment = None
    if payload.environment_id:
        environment = database.fetch_by_id("environments", payload.environment_id)
        if not environment:
            raise HTTPException(status_code=404, detail="环境不存在")
    try:
        return run_debug(
            environment,
            {
                "method": payload.method,
                "url": payload.url,
                "headers": payload.headers,
                "query_params": payload.query_params,
                "body": payload.body,
            },
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/test-cases")
def create_test_case(payload: TestCaseIn) -> dict[str, Any]:
    project = database.fetch_by_id("projects", payload.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    try:
        headers = coerce_mapping(payload.headers)
        query_params = coerce_mapping(payload.query_params)
        extractors = coerce_list(payload.extractors)
        assertions = coerce_list(payload.assertions)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return database.insert_record(
        "test_cases",
        {
            "project_id": payload.project_id,
            "name": payload.name.strip(),
            "method": payload.method.upper(),
            "path": payload.path.strip(),
            "headers": database.dumps(headers),
            "query_params": database.dumps(query_params),
            "body": payload.body if isinstance(payload.body, str) else database.dumps(payload.body),
            "extractors": database.dumps(extractors),
            "assertions": database.dumps(assertions),
        },
    )


@app.put("/api/test-cases/{case_id}")
def update_test_case(case_id: int, payload: TestCaseIn) -> dict[str, Any]:
    existing = database.fetch_by_id("test_cases", case_id)
    if not existing:
        raise HTTPException(status_code=404, detail="用例不存在")
    project = database.fetch_by_id("projects", payload.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    try:
        headers = coerce_mapping(payload.headers)
        query_params = coerce_mapping(payload.query_params)
        extractors = coerce_list(payload.extractors)
        assertions = coerce_list(payload.assertions)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    updated = database.update_record(
        "test_cases",
        case_id,
        {
            "project_id": payload.project_id,
            "name": payload.name.strip(),
            "method": payload.method.upper(),
            "path": payload.path.strip(),
            "headers": database.dumps(headers),
            "query_params": database.dumps(query_params),
            "body": payload.body if isinstance(payload.body, str) else database.dumps(payload.body),
            "extractors": database.dumps(extractors),
            "assertions": database.dumps(assertions),
        },
    )
    database.remove_case_from_other_project_suites(case_id, payload.project_id)
    if not updated:
        raise HTTPException(status_code=404, detail="用例不存在")
    return updated


@app.delete("/api/test-cases/{case_id}")
def delete_test_case(case_id: int) -> dict[str, bool]:
    database.delete_record("test_cases", case_id)
    return {"ok": True}


@app.post("/api/suites")
def create_suite(payload: SuiteIn) -> dict[str, Any]:
    project = database.fetch_by_id("projects", payload.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    if not payload.case_ids:
        raise HTTPException(status_code=400, detail="请至少选择一个用例")
    return database.insert_record(
        "suites",
        {
            "project_id": payload.project_id,
            "name": payload.name.strip(),
            "case_ids": database.dumps(payload.case_ids),
        },
    )


@app.delete("/api/suites/{suite_id}")
def delete_suite(suite_id: int) -> dict[str, bool]:
    database.delete_record("suites", suite_id)
    return {"ok": True}


@app.post("/api/suites/{suite_id}/run")
def run_suite(suite_id: int, payload: SuiteRunIn) -> dict[str, Any]:
    suite = database.fetch_by_id("suites", suite_id)
    environment = database.fetch_by_id("environments", payload.environment_id)
    if not suite:
        raise HTTPException(status_code=404, detail="套件不存在")
    if not environment:
        raise HTTPException(status_code=404, detail="环境不存在")
    if suite["project_id"] != environment["project_id"]:
        raise HTTPException(status_code=400, detail="套件和环境不属于同一项目")

    test_cases = database.fetch_cases_by_ids(suite["case_ids"])
    if not test_cases:
        raise HTTPException(status_code=400, detail="套件中没有可执行用例")

    start = time.perf_counter()
    context: dict[str, Any] = {}
    results = [run_case(environment, test_case, context) for test_case in test_cases]
    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    passed = len([item for item in results if item["status"] == "passed"])
    failed = len(results) - passed
    summary = {
        "status": "passed" if failed == 0 else "failed",
        "total": len(results),
        "passed": passed,
        "failed": failed,
        "duration_ms": duration_ms,
    }
    run = database.insert_run(suite_id, suite["project_id"], payload.environment_id, summary, results)
    report = database.fetch_report(run["id"])
    return report if report else run


@app.get("/api/reports")
def list_reports() -> list[dict[str, Any]]:
    return database.fetch_all("runs", "id DESC")


@app.get("/api/reports/{run_id}")
def get_report(run_id: int) -> dict[str, Any]:
    report = database.fetch_report(run_id)
    if report is None:
        raise HTTPException(status_code=404, detail="报告不存在")
    return report
