from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "api_test_platform.sqlite3"
PASSWORD_ITERATIONS = 120_000


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def dumps(value: Any) -> str:
    return json.dumps(value if value is not None else {}, ensure_ascii=False)


def loads(value: str | None, default: Any) -> Any:
    if value is None or value == "":
        return default
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return default
    return default if parsed is None else parsed


def hash_password(password: str, salt: str | None = None) -> str:
    password_salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        password_salt.encode("utf-8"),
        PASSWORD_ITERATIONS,
    ).hex()
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${password_salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations, salt, expected = stored_hash.split("$", 3)
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        int(iterations),
    ).hex()
    return hmac.compare_digest(digest, expected)


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS environments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                base_url TEXT NOT NULL,
                variables TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS test_cases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                method TEXT NOT NULL,
                path TEXT NOT NULL,
                headers TEXT NOT NULL DEFAULT '{}',
                query_params TEXT NOT NULL DEFAULT '{}',
                body TEXT NOT NULL DEFAULT '',
                extractors TEXT NOT NULL DEFAULT '[]',
                assertions TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS suites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                case_ids TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                suite_id INTEGER NOT NULL,
                project_id INTEGER NOT NULL,
                environment_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                total INTEGER NOT NULL,
                passed INTEGER NOT NULL,
                failed INTEGER NOT NULL,
                duration_ms REAL NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (suite_id) REFERENCES suites(id) ON DELETE CASCADE,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY (environment_id) REFERENCES environments(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS run_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER NOT NULL,
                case_id INTEGER NOT NULL,
                case_name TEXT NOT NULL,
                status TEXT NOT NULL,
                request_data TEXT NOT NULL,
                response_data TEXT NOT NULL,
                assertions TEXT NOT NULL,
                extracted TEXT NOT NULL,
                duration_ms REAL NOT NULL,
                error TEXT NOT NULL DEFAULT '',
                FOREIGN KEY (run_id) REFERENCES runs(id) ON DELETE CASCADE
            );
            """
        )

        existing = conn.execute("SELECT COUNT(*) AS count FROM projects").fetchone()["count"]
        if existing == 0:
            seed_demo(conn)
        admin = conn.execute("SELECT id FROM users WHERE username = ?", ("admin",)).fetchone()
        if admin is None:
            conn.execute(
                "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                ("admin", hash_password("123456"), now_iso()),
            )


def seed_demo(conn: sqlite3.Connection) -> None:
    created_at = now_iso()
    cursor = conn.execute(
        "INSERT INTO projects (name, description, created_at) VALUES (?, ?, ?)",
        ("示例项目", "用于演示接口调试、变量提取、断言和套件报告", created_at),
    )
    project_id = cursor.lastrowid

    cursor = conn.execute(
        """
        INSERT INTO environments (project_id, name, base_url, variables, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            project_id,
            "JSONPlaceholder",
            "https://jsonplaceholder.typicode.com",
            dumps({"post_id": 1}),
            created_at,
        ),
    )
    environment_id = cursor.lastrowid
    _ = environment_id

    cursor = conn.execute(
        """
        INSERT INTO test_cases (
            project_id, name, method, path, headers, query_params, body,
            extractors, assertions, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            project_id,
            "查询文章详情",
            "GET",
            "/posts/{{post_id}}",
            dumps({"Accept": "application/json"}),
            dumps({}),
            "",
            dumps([{"name": "user_id", "source": "json", "expression": "$.userId"}]),
            dumps(
                [
                    {"type": "status_code", "operator": "eq", "expected": 200},
                    {"type": "json_path", "expression": "$.id", "operator": "eq", "expected": 1},
                    {"type": "response_time", "operator": "lt", "expected": 3000},
                ]
            ),
            created_at,
        ),
    )
    case_id = cursor.lastrowid

    conn.execute(
        """
        INSERT INTO suites (project_id, name, case_ids, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (project_id, "示例冒烟套件", dumps([case_id]), created_at),
    )


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return dict(row)


def normalize_record(record: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(record)
    for key, default in (
        ("variables", {}),
        ("headers", {}),
        ("query_params", {}),
        ("extractors", []),
        ("assertions", []),
        ("case_ids", []),
        ("request_data", {}),
        ("response_data", {}),
        ("extracted", {}),
    ):
        if key in normalized:
            normalized[key] = loads(normalized[key], default)
    return normalized


def fetch_all(table: str, order_by: str = "id DESC") -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(f"SELECT * FROM {table} ORDER BY {order_by}").fetchall()
    return [normalize_record(dict(row)) for row in rows]


def fetch_by_id(table: str, item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (item_id,)).fetchone()
    return normalize_record(dict(row)) if row else None


def public_user(user: dict[str, Any] | None) -> dict[str, Any] | None:
    if user is None:
        return None
    return {
        "id": user["id"],
        "username": user["username"],
        "created_at": user["created_at"],
    }


def fetch_user_by_username(username: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?",
            (username,),
        ).fetchone()
    return dict(row) if row else None


def create_user(username: str, password: str) -> dict[str, Any]:
    with connect() as conn:
        cursor = conn.execute(
            "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
            (username, hash_password(password), now_iso()),
        )
        conn.commit()
        user_id = cursor.lastrowid
    user = fetch_by_id("users", user_id)
    if user is None:
        raise RuntimeError("Failed to fetch inserted user")
    return user


def create_session(user_id: int) -> str:
    session_id = secrets.token_urlsafe(32)
    with connect() as conn:
        conn.execute(
            "INSERT INTO sessions (id, user_id, created_at) VALUES (?, ?, ?)",
            (session_id, user_id, now_iso()),
        )
        conn.commit()
    return session_id


def delete_session(session_id: str | None) -> None:
    if not session_id:
        return
    with connect() as conn:
        conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        conn.commit()


def fetch_user_by_session(session_id: str | None) -> dict[str, Any] | None:
    if not session_id:
        return None
    with connect() as conn:
        row = conn.execute(
            """
            SELECT users.*
            FROM sessions
            JOIN users ON users.id = sessions.user_id
            WHERE sessions.id = ?
            """,
            (session_id,),
        ).fetchone()
    return dict(row) if row else None


def insert_record(table: str, values: dict[str, Any]) -> dict[str, Any]:
    values = dict(values)
    values.setdefault("created_at", now_iso())
    columns = list(values.keys())
    placeholders = ", ".join(["?"] * len(columns))
    sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"
    params = [values[column] for column in columns]
    with connect() as conn:
        cursor = conn.execute(sql, params)
        conn.commit()
        new_id = cursor.lastrowid
    record = fetch_by_id(table, new_id)
    if record is None:
        raise RuntimeError(f"Failed to fetch inserted {table} record")
    return record


def update_record(table: str, item_id: int, values: dict[str, Any]) -> dict[str, Any] | None:
    columns = list(values.keys())
    assignments = ", ".join([f"{column} = ?" for column in columns])
    params = [values[column] for column in columns] + [item_id]
    with connect() as conn:
        conn.execute(f"UPDATE {table} SET {assignments} WHERE id = ?", params)
        conn.commit()
    return fetch_by_id(table, item_id)


def delete_record(table: str, item_id: int) -> None:
    with connect() as conn:
        conn.execute(f"DELETE FROM {table} WHERE id = ?", (item_id,))
        conn.commit()


def remove_case_from_other_project_suites(case_id: int, project_id: int) -> None:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, project_id, case_ids FROM suites WHERE project_id != ?",
            (project_id,),
        ).fetchall()
        for row in rows:
            case_ids = loads(row["case_ids"], [])
            next_case_ids = [item for item in case_ids if int(item) != case_id]
            if next_case_ids != case_ids:
                conn.execute(
                    "UPDATE suites SET case_ids = ? WHERE id = ?",
                    (dumps(next_case_ids), row["id"]),
                )
        conn.commit()


def fetch_cases_by_ids(case_ids: list[int]) -> list[dict[str, Any]]:
    if not case_ids:
        return []
    placeholders = ", ".join(["?"] * len(case_ids))
    with connect() as conn:
        rows = conn.execute(
            f"SELECT * FROM test_cases WHERE id IN ({placeholders})",
            case_ids,
        ).fetchall()
    by_id = {row["id"]: normalize_record(dict(row)) for row in rows}
    return [by_id[case_id] for case_id in case_ids if case_id in by_id]


def insert_run(
    suite_id: int,
    project_id: int,
    environment_id: int,
    summary: dict[str, Any],
    results: list[dict[str, Any]],
) -> dict[str, Any]:
    with connect() as conn:
        cursor = conn.execute(
            """
            INSERT INTO runs (
                suite_id, project_id, environment_id, status, total, passed, failed,
                duration_ms, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                suite_id,
                project_id,
                environment_id,
                summary["status"],
                summary["total"],
                summary["passed"],
                summary["failed"],
                summary["duration_ms"],
                now_iso(),
            ),
        )
        run_id = cursor.lastrowid
        for result in results:
            conn.execute(
                """
                INSERT INTO run_results (
                    run_id, case_id, case_name, status, request_data, response_data,
                    assertions, extracted, duration_ms, error
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    result["case_id"],
                    result["case_name"],
                    result["status"],
                    dumps(result.get("request", {})),
                    dumps(result.get("response", {})),
                    dumps(result.get("assertions", [])),
                    dumps(result.get("extracted", {})),
                    result.get("duration_ms", 0),
                    result.get("error", ""),
                ),
            )
        conn.commit()
    run = fetch_by_id("runs", run_id)
    if run is None:
        raise RuntimeError("Failed to fetch inserted run")
    return run


def fetch_report(run_id: int) -> dict[str, Any] | None:
    run = fetch_by_id("runs", run_id)
    if run is None:
        return None
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM run_results WHERE run_id = ? ORDER BY id ASC",
            (run_id,),
        ).fetchall()
    run["results"] = [normalize_record(dict(row)) for row in rows]
    run["suite"] = fetch_by_id("suites", run["suite_id"])
    run["project"] = fetch_by_id("projects", run["project_id"])
    run["environment"] = fetch_by_id("environments", run["environment_id"])
    return run
