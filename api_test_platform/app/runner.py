from __future__ import annotations

import json
import re
import time
from typing import Any
from urllib.parse import urljoin

import httpx


JsonDict = dict[str, Any]


def coerce_mapping(value: Any) -> JsonDict:
    if value in (None, ""):
        return {}
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSON 格式错误：{exc.msg}") from exc
        if not isinstance(parsed, dict):
            raise ValueError("该字段必须是 JSON 对象")
        return parsed
    raise ValueError("该字段必须是 JSON 对象")


def coerce_list(value: Any) -> list[JsonDict]:
    if value in (None, ""):
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSON 格式错误：{exc.msg}") from exc
        if not isinstance(parsed, list):
            raise ValueError("该字段必须是 JSON 数组")
        return parsed
    raise ValueError("该字段必须是 JSON 数组")


def parse_body(value: Any) -> Any:
    if value in (None, ""):
        return None
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if stripped == "":
            return None
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            return value
    return value


def render_value(value: Any, context: JsonDict) -> Any:
    if isinstance(value, str):
        def replace(match: re.Match[str]) -> str:
            key = match.group(1).strip()
            replacement = context.get(key, match.group(0))
            return str(replacement)

        return re.sub(r"\{\{\s*([A-Za-z0-9_.-]+)\s*\}\}", replace, value)
    if isinstance(value, list):
        return [render_value(item, context) for item in value]
    if isinstance(value, dict):
        return {key: render_value(item, context) for key, item in value.items()}
    return value


def build_url(base_url: str, path_or_url: str) -> str:
    if path_or_url.startswith(("http://", "https://")):
        return path_or_url
    if not base_url:
        raise ValueError("缺少环境 Base URL，或请输入完整 URL")
    return urljoin(base_url.rstrip("/") + "/", path_or_url.lstrip("/"))


def request_body_kwargs(body: Any) -> JsonDict:
    parsed = parse_body(body)
    if parsed is None:
        return {}
    if isinstance(parsed, (dict, list)):
        return {"json": parsed}
    return {"content": str(parsed).encode("utf-8")}


def to_json_safely(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return None


def execute_request(
    method: str,
    url: str,
    headers: JsonDict | None = None,
    query_params: JsonDict | None = None,
    body: Any = None,
) -> JsonDict:
    start = time.perf_counter()
    request_data = {
        "method": method.upper(),
        "url": url,
        "headers": headers or {},
        "query_params": query_params or {},
        "body": parse_body(body),
    }
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            response = client.request(
                method=method.upper(),
                url=url,
                headers=headers or {},
                params=query_params or {},
                **request_body_kwargs(body),
            )
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return {
            "ok": True,
            "request": request_data,
            "response": {
                "status_code": response.status_code,
                "headers": dict(response.headers),
                "body": response.text,
                "json": to_json_safely(response),
                "elapsed_ms": elapsed_ms,
            },
            "duration_ms": elapsed_ms,
            "error": "",
        }
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return {
            "ok": False,
            "request": request_data,
            "response": {
                "status_code": None,
                "headers": {},
                "body": "",
                "json": None,
                "elapsed_ms": elapsed_ms,
            },
            "duration_ms": elapsed_ms,
            "error": str(exc),
        }


def get_json_path_value(data: Any, expression: str) -> tuple[bool, Any]:
    if expression in ("", "$"):
        return True, data
    path = expression
    if path.startswith("$."):
        path = path[2:]
    elif path.startswith("$"):
        path = path[1:]
    if not path:
        return True, data

    current = data
    tokens = re.findall(r"([A-Za-z0-9_-]+)|\[(\d+)\]", path)
    for key_token, index_token in tokens:
        if key_token:
            if isinstance(current, dict) and key_token in current:
                current = current[key_token]
            else:
                return False, None
        elif index_token:
            index = int(index_token)
            if isinstance(current, list) and 0 <= index < len(current):
                current = current[index]
            else:
                return False, None
    return True, current


def compare_values(actual: Any, operator: str, expected: Any) -> bool:
    operator = operator or "eq"
    if operator == "eq":
        return actual == expected
    if operator == "ne":
        return actual != expected
    if operator == "contains":
        return str(expected) in str(actual)
    if operator == "not_contains":
        return str(expected) not in str(actual)
    if operator in {"gt", "ge", "lt", "le"}:
        try:
            actual_number = float(actual)
            expected_number = float(expected)
        except (TypeError, ValueError):
            return False
        if operator == "gt":
            return actual_number > expected_number
        if operator == "ge":
            return actual_number >= expected_number
        if operator == "lt":
            return actual_number < expected_number
        if operator == "le":
            return actual_number <= expected_number
    if operator == "exists":
        return actual is not None
    return False


def extract_variables(extractors: list[JsonDict], response: JsonDict) -> tuple[JsonDict, list[JsonDict]]:
    extracted: JsonDict = {}
    details: list[JsonDict] = []
    body = response.get("body", "")
    headers = response.get("headers", {})
    json_body = response.get("json")

    for extractor in extractors:
        name = str(extractor.get("name", "")).strip()
        source = extractor.get("source", "json")
        expression = str(extractor.get("expression", "")).strip()
        value = None
        success = False

        if name:
            if source == "json":
                success, value = get_json_path_value(json_body, expression)
            elif source == "header":
                lowered = {str(key).lower(): item for key, item in headers.items()}
                value = lowered.get(expression.lower())
                success = value is not None
            elif source == "regex":
                match = re.search(expression, body)
                if match:
                    value = match.group(1) if match.groups() else match.group(0)
                    success = True
            elif source == "body":
                success = expression in body
                value = expression if success else None

        if success and name:
            extracted[name] = value
        details.append(
            {
                "name": name,
                "source": source,
                "expression": expression,
                "success": success,
                "value": value,
            }
        )
    return extracted, details


def evaluate_assertions(assertions: list[JsonDict], response: JsonDict) -> list[JsonDict]:
    results: list[JsonDict] = []
    body = response.get("body", "")
    headers = response.get("headers", {})
    json_body = response.get("json")
    status_code = response.get("status_code")
    elapsed_ms = response.get("elapsed_ms")

    for assertion in assertions:
        assertion_type = assertion.get("type", "status_code")
        operator = assertion.get("operator", "eq")
        expected = assertion.get("expected")
        expression = str(assertion.get("expression", "")).strip()
        actual: Any = None
        exists = True

        if assertion_type == "status_code":
            actual = status_code
        elif assertion_type == "json_path":
            exists, actual = get_json_path_value(json_body, expression)
            if operator == "exists":
                actual = actual if exists else None
        elif assertion_type == "body_contains":
            actual = body
            operator = "contains"
        elif assertion_type == "header_exists":
            lowered = {str(key).lower(): item for key, item in headers.items()}
            actual = lowered.get(expression.lower())
            operator = "exists"
        elif assertion_type == "header":
            lowered = {str(key).lower(): item for key, item in headers.items()}
            actual = lowered.get(expression.lower())
        elif assertion_type == "response_time":
            actual = elapsed_ms
        else:
            exists = False

        passed = exists and compare_values(actual, operator, expected)
        results.append(
            {
                "type": assertion_type,
                "expression": expression,
                "operator": operator,
                "expected": expected,
                "actual": actual,
                "passed": passed,
            }
        )
    return results


def run_debug(environment: JsonDict | None, payload: JsonDict) -> JsonDict:
    context = (environment or {}).get("variables", {}).copy()
    method = payload["method"]
    target = render_value(payload["url"], context)
    headers = render_value(coerce_mapping(payload.get("headers")), context)
    query_params = render_value(coerce_mapping(payload.get("query_params")), context)
    body = render_value(payload.get("body", ""), context)
    base_url = (environment or {}).get("base_url", "")
    url = build_url(base_url, target)
    return execute_request(method, url, headers, query_params, body)


def run_case(environment: JsonDict, test_case: JsonDict, context: JsonDict) -> JsonDict:
    working_context = context
    working_context.update(environment.get("variables", {}))
    method = test_case["method"]
    target = render_value(test_case["path"], working_context)
    headers = render_value(test_case.get("headers", {}), working_context)
    query_params = render_value(test_case.get("query_params", {}), working_context)
    body = render_value(test_case.get("body", ""), working_context)
    url = build_url(environment.get("base_url", ""), target)

    execution = execute_request(method, url, headers, query_params, body)
    extractor_values, extractor_details = extract_variables(test_case.get("extractors", []), execution["response"])
    working_context.update(extractor_values)
    assertion_results = evaluate_assertions(test_case.get("assertions", []), execution["response"])
    passed = execution["ok"] and all(item["passed"] for item in assertion_results)

    return {
        "case_id": test_case["id"],
        "case_name": test_case["name"],
        "status": "passed" if passed else "failed",
        "request": execution["request"],
        "response": execution["response"],
        "assertions": assertion_results,
        "extracted": {
            "values": extractor_values,
            "details": extractor_details,
        },
        "duration_ms": execution["duration_ms"],
        "error": execution["error"],
    }
