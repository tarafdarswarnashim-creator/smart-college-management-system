import hashlib
import hmac
import json
import logging
import os
import secrets
import sqlite3
import threading
import time
from collections import defaultdict, deque
from contextlib import contextmanager
from datetime import date
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse


ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
DB_PATH = os.environ.get("DATABASE_PATH", str(ROOT / "college.db"))
SESSION_SECONDS = 60 * 60 * 12
COOKIE_NAME = "smart_college_session"
LOGIN_WINDOW_SECONDS = 900
LOGIN_MAX_ATTEMPTS = 5
LOGIN_ATTEMPTS = defaultdict(deque)
LOGIN_LOCK = threading.Lock()
RESOURCES = {
    "students": {
        "columns": ("name", "email", "program", "year", "status"),
        "required": ("name", "email", "program", "year"),
        "enums": {"status": {"Active", "On leave", "Graduated"}},
        "integers": {"year": (1, 8)},
    },
    "faculty": {
        "columns": ("name", "email", "department", "title"),
        "required": ("name", "email", "department", "title"),
        "enums": {},
        "integers": {},
    },
    "courses": {
        "columns": ("code", "title", "department", "credits", "instructor"),
        "required": ("code", "title", "department", "credits"),
        "enums": {},
        "integers": {"credits": (1, 10)},
    },
    "attendance": {
        "columns": ("student_id", "course_code", "date", "status"),
        "required": ("student_id", "course_code", "date", "status"),
        "enums": {"status": {"Present", "Absent", "Late"}},
        "integers": {"student_id": (1, 2**31 - 1)},
    },
    "payments": {
        "columns": ("student_id", "description", "amount", "due_date", "status"),
        "required": ("student_id", "description", "amount", "due_date", "status"),
        "enums": {"status": {"Paid", "Pending", "Overdue"}},
        "integers": {"student_id": (1, 2**31 - 1)},
    },
}

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


@contextmanager
def connect():
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db():
    if (os.environ.get("RENDER") or os.environ.get("ENVIRONMENT") == "production") and not os.environ.get("ADMIN_PASSWORD"):
        raise RuntimeError("Set ADMIN_PASSWORD in the Render environment before deployment.")
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                program TEXT NOT NULL,
                year INTEGER NOT NULL CHECK(year BETWEEN 1 AND 8),
                status TEXT NOT NULL DEFAULT 'Active'
            );
            CREATE TABLE IF NOT EXISTS faculty (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                department TEXT NOT NULL,
                title TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS courses (
                id INTEGER PRIMARY KEY,
                code TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                department TEXT NOT NULL,
                credits INTEGER NOT NULL CHECK(credits BETWEEN 1 AND 10),
                instructor TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY,
                student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                course_code TEXT NOT NULL REFERENCES courses(code) ON UPDATE CASCADE ON DELETE CASCADE,
                date TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('Present', 'Absent', 'Late'))
            );
            CREATE TABLE IF NOT EXISTS payments (
                id INTEGER PRIMARY KEY,
                student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                description TEXT NOT NULL,
                amount REAL NOT NULL CHECK(amount >= 0),
                due_date TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('Paid', 'Pending', 'Overdue'))
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                expires_at INTEGER NOT NULL
            );
            """
        )
        if db.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0:
            db.executemany(
                "INSERT INTO students(name,email,program,year,status) VALUES(?,?,?,?,?)",
                [
                    ("Ava Patel", "ava.patel@example.edu", "Computer Science", 3, "Active"),
                    ("Noah Williams", "noah.williams@example.edu", "Business", 2, "Active"),
                    ("Mia Chen", "mia.chen@example.edu", "Design", 4, "On leave"),
                    ("Ethan Johnson", "ethan.johnson@example.edu", "Engineering", 1, "Active"),
                    ("Isabella Garcia", "isabella.garcia@example.edu", "Computer Science", 2, "Active"),
                ],
            )
            db.executemany(
                "INSERT INTO faculty(name,email,department,title) VALUES(?,?,?,?)",
                [
                    ("Dr. Evelyn Reed", "e.reed@example.edu", "Computer Science", "Professor"),
                    ("Prof. Marcus Lee", "m.lee@example.edu", "Business", "Associate Professor"),
                    ("Dr. Sofia Ahmed", "s.ahmed@example.edu", "Engineering", "Senior Lecturer"),
                ],
            )
            db.executemany(
                "INSERT INTO courses(code,title,department,credits,instructor) VALUES(?,?,?,?,?)",
                [
                    ("CS-301", "Applied Artificial Intelligence", "Computer Science", 4, "Dr. Evelyn Reed"),
                    ("BA-204", "Strategic Management", "Business", 3, "Prof. Marcus Lee"),
                    ("EN-110", "Principles of Engineering", "Engineering", 4, "Dr. Sofia Ahmed"),
                ],
            )
            db.executemany(
                "INSERT INTO attendance(student_id,course_code,date,status) VALUES(?,?,date('now'),?)",
                [(1, "CS-301", "Present"), (2, "BA-204", "Present"), (3, "CS-301", "Late"),
                 (4, "EN-110", "Present"), (5, "CS-301", "Absent")],
            )
            db.executemany(
                "INSERT INTO payments(student_id,description,amount,due_date,status) VALUES(?,?,?,?,?)",
                [(1, "Fall semester tuition", 4200, "2026-09-01", "Paid"),
                 (2, "Campus services", 380, "2026-09-15", "Pending"),
                 (3, "Fall semester tuition", 4200, "2026-08-20", "Overdue"),
                 (4, "Laboratory fee", 240, "2026-09-10", "Pending")],
            )


def password_digest(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


class CollegeHandler(BaseHTTPRequestHandler):
    server_version = "SmartCollege/1.0"

    def log_message(self, fmt, *args):
        logging.info("%s - %s", self.address_string(), fmt % args)

    def send_json(self, status, value, headers=None):
        body = json_bytes(value)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.add_security_headers()
        if headers:
            for name, value in headers.items():
                self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def body_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("Invalid content length.") from exc
        if length < 1 or length > 32_768:
            raise ValueError("Request body must be between 1 byte and 32 KB.")
        try:
            body = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError("Request body must be valid JSON.") from exc
        if not isinstance(body, dict):
            raise ValueError("Request body must be a JSON object.")
        return body

    def current_token(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except (TypeError, ValueError):
            return None
        morsel = cookie.get(COOKIE_NAME)
        return morsel.value if morsel else None

    def is_authenticated(self):
        token = self.current_token()
        if not token:
            return False
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        with connect() as db:
            row = db.execute(
                "SELECT expires_at FROM sessions WHERE token_hash = ?", (token_hash,)
            ).fetchone()
            if row and row["expires_at"] > int(time.time()):
                return True
            if row:
                db.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
        return False

    def dispatch(self):
        path = unquote(urlparse(self.path).path)
        if path == "/health":
            return self.send_json(HTTPStatus.OK, {"status": "ok"})
        if path in ("/", "/index.html"):
            return self.send_static("index.html", "text/html; charset=utf-8")
        if path.startswith("/static/") and path.removeprefix("/static/") in ("app.js", "styles.css", "favicon.svg"):
            filename = path.removeprefix("/static/")
            content_type = (
                "text/javascript; charset=utf-8" if filename.endswith(".js")
                else "image/svg+xml" if filename.endswith(".svg")
                else "text/css; charset=utf-8"
            )
            return self.send_static(filename, content_type)

        if path == "/api/login" and self.command == "POST":
            return self.login()
        if path == "/api/logout" and self.command == "POST":
            return self.logout()
        if path == "/api/session" and self.command == "GET":
            if self.is_authenticated():
                return self.send_json(
                    HTTPStatus.OK,
                    {"authenticated": True, "username": os.environ.get("ADMIN_USERNAME", "admin")},
                )
            return self.send_json(HTTPStatus.OK, {"authenticated": False})
        if not self.is_authenticated():
            return self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "Sign in to continue."})
        if path == "/api/dashboard" and self.command == "GET":
            return self.dashboard()
        if path.startswith("/api/"):
            return self.resource_request(path.removeprefix("/api/"))
        return self.send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})

    def send_static(self, filename, content_type):
        try:
            body = (STATIC / filename).read_bytes()
        except OSError:
            return self.send_json(HTTPStatus.NOT_FOUND, {"error": "Page not found."})
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.add_security_headers()
        self.end_headers()
        self.wfile.write(body)

    def add_security_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self'; base-uri 'self'; "
            "form-action 'self'; frame-ancestors 'none'",
        )

    def login(self):
        try:
            body = self.body_json()
        except ValueError as exc:
            return self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        username = os.environ.get("ADMIN_USERNAME", "admin")
        password = os.environ.get("ADMIN_PASSWORD", "admin123")
        supplied_user = body.get("username")
        supplied_password = body.get("password")
        salt = b"smart-college-auth-v1"
        if not isinstance(supplied_user, str) or not isinstance(supplied_password, str):
            return self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Username and password are required."})
        client_ip = self.client_address[0]
        now = time.time()
        with LOGIN_LOCK:
            attempts = LOGIN_ATTEMPTS[client_ip]
            while attempts and now - attempts[0] >= LOGIN_WINDOW_SECONDS:
                attempts.popleft()
            if len(attempts) >= LOGIN_MAX_ATTEMPTS:
                retry_after = max(1, int(LOGIN_WINDOW_SECONDS - (now - attempts[0])))
                return self.send_json(
                    HTTPStatus.TOO_MANY_REQUESTS,
                    {"error": "Too many sign-in attempts. Try again later."},
                    {"Retry-After": str(retry_after)},
                )
        valid = hmac.compare_digest(supplied_user, username) and hmac.compare_digest(
            password_digest(supplied_password, salt), password_digest(password, salt)
        )
        if not valid:
            with LOGIN_LOCK:
                LOGIN_ATTEMPTS[client_ip].append(now)
            return self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "Incorrect username or password."})
        with LOGIN_LOCK:
            LOGIN_ATTEMPTS.pop(client_ip, None)
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        with connect() as db:
            db.execute("DELETE FROM sessions WHERE expires_at <= ?", (int(time.time()),))
            db.execute(
                "INSERT INTO sessions(token_hash, expires_at) VALUES(?, ?)",
                (token_hash, int(time.time()) + SESSION_SECONDS),
            )
        secure = "; Secure" if os.environ.get("RENDER") else ""
        cookie = f"{COOKIE_NAME}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION_SECONDS}{secure}"
        return self.send_json(
            HTTPStatus.OK, {"username": username}, {"Set-Cookie": cookie}
        )

    def logout(self):
        token = self.current_token()
        if token:
            with connect() as db:
                db.execute("DELETE FROM sessions WHERE token_hash = ?", (hashlib.sha256(token.encode()).hexdigest(),))
        secure = "; Secure" if os.environ.get("RENDER") else ""
        return self.send_json(
            HTTPStatus.OK, {"status": "signed out"},
            {"Set-Cookie": f"{COOKIE_NAME}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0{secure}"},
        )

    def dashboard(self):
        with connect() as db:
            data = {
                "students": db.execute("SELECT COUNT(*) FROM students").fetchone()[0],
                "faculty": db.execute("SELECT COUNT(*) FROM faculty").fetchone()[0],
                "courses": db.execute("SELECT COUNT(*) FROM courses").fetchone()[0],
                "attendance": db.execute(
                    "SELECT ROUND(100.0 * SUM(status = 'Present') / NULLIF(COUNT(*), 0)) FROM attendance"
                ).fetchone()[0] or 0,
                "finance": dict(db.execute(
                    "SELECT COALESCE(SUM(CASE WHEN status = 'Paid' THEN amount ELSE 0 END), 0) AS collected, "
                    "COALESCE(SUM(CASE WHEN status != 'Paid' THEN amount ELSE 0 END), 0) AS outstanding FROM payments"
                ).fetchone()),
                "recent_students": [dict(row) for row in db.execute(
                    "SELECT * FROM students ORDER BY id DESC LIMIT 5"
                )],
                "recent_attendance": [dict(row) for row in db.execute(
                    "SELECT a.id, s.name AS student, a.course_code, a.date, a.status "
                    "FROM attendance a JOIN students s ON s.id = a.student_id "
                    "ORDER BY a.id DESC LIMIT 5"
                )],
            }
        return self.send_json(HTTPStatus.OK, data)

    def resource_request(self, suffix):
        parts = suffix.strip("/").split("/")
        resource = parts[0]
        if resource not in RESOURCES or len(parts) > 2:
            return self.send_json(HTTPStatus.NOT_FOUND, {"error": "Resource not found."})
        record_id = parts[1] if len(parts) == 2 else None
        if record_id is not None and (not record_id.isdigit() or int(record_id) < 1):
            return self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Record id must be a positive integer."})
        if self.command == "GET":
            return self.read_resource(resource, record_id)
        if self.command == "POST" and record_id is None:
            return self.create_resource(resource)
        if self.command == "PATCH" and record_id is not None:
            return self.update_resource(resource, int(record_id))
        if self.command == "DELETE" and record_id is not None:
            return self.delete_resource(resource, int(record_id))
        return self.send_json(HTTPStatus.METHOD_NOT_ALLOWED, {"error": "Method not allowed."})

    def read_resource(self, resource, record_id):
        with connect() as db:
            if resource == "attendance":
                query = (
                    "SELECT a.*, s.name AS student FROM attendance a "
                    "JOIN students s ON s.id = a.student_id"
                )
                id_column = "a.id"
            elif resource == "payments":
                query = (
                    "SELECT p.*, s.name AS student FROM payments p "
                    "JOIN students s ON s.id = p.student_id"
                )
                id_column = "p.id"
            else:
                query = f"SELECT * FROM {resource}"
                id_column = "id"
            if record_id:
                row = db.execute(f"{query} WHERE {id_column} = ?", (int(record_id),)).fetchone()
                if not row:
                    return self.send_json(HTTPStatus.NOT_FOUND, {"error": "Record not found."})
                return self.send_json(HTTPStatus.OK, dict(row))
            rows = db.execute(query + f" ORDER BY {id_column} DESC").fetchall()
        return self.send_json(HTTPStatus.OK, [dict(row) for row in rows])

    def validate_record(self, resource, data, partial=False):
        spec = RESOURCES[resource]
        if not data or any(key not in spec["columns"] for key in data):
            raise ValueError("Provide valid fields for this record.")
        for field in spec["required"]:
            if not partial and (field not in data or data[field] is None or data[field] == ""):
                raise ValueError(f"{field.replace('_', ' ').capitalize()} is required.")
            if partial and field in data and (data[field] is None or data[field] == ""):
                raise ValueError(f"{field.replace('_', ' ').capitalize()} cannot be empty.")
        cleaned = {}
        for key, value in data.items():
            if key in spec["integers"]:
                minimum, maximum = spec["integers"][key]
                if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                    raise ValueError(f"{key.replace('_', ' ').capitalize()} must be an integer from {minimum} to {maximum}.")
            elif resource == "payments" and key == "amount":
                if isinstance(value, bool) or not isinstance(value, (float, int)) or value < 0:
                    raise ValueError("Amount must be a non-negative number.")
                value = float(value)
            elif not isinstance(value, str):
                raise ValueError(f"{key.replace('_', ' ').capitalize()} must be text.")
            elif not value.strip() or len(value) > 200:
                raise ValueError(f"{key.replace('_', ' ').capitalize()} must be 1 to 200 characters.")
            if key in spec["enums"] and value not in spec["enums"][key]:
                raise ValueError(f"Choose a valid {key.replace('_', ' ')}.")
            cleaned[key] = value.strip() if isinstance(value, str) else value
        if "email" in cleaned and ("@" not in cleaned["email"] or len(cleaned["email"]) > 254):
            raise ValueError("Enter a valid email address.")
        for field in ("date", "due_date"):
            if field in cleaned:
                try:
                    parsed_date = date.fromisoformat(cleaned[field])
                except ValueError as exc:
                    raise ValueError(f"{field.replace('_', ' ').capitalize()} must use YYYY-MM-DD format.") from exc
                if parsed_date.isoformat() != cleaned[field]:
                    raise ValueError(f"{field.replace('_', ' ').capitalize()} must use YYYY-MM-DD format.")
        if resource == "payments" and "amount" not in cleaned and not partial:
            raise ValueError("Amount is required.")
        return cleaned

    def create_resource(self, resource):
        try:
            record = self.validate_record(resource, self.body_json())
            keys = list(record)
            query = f"INSERT INTO {resource} ({','.join(keys)}) VALUES ({','.join('?' for _ in keys)})"
            with connect() as db:
                cursor = db.execute(query, [record[key] for key in keys])
                row = db.execute(f"SELECT * FROM {resource} WHERE id = ?", (cursor.lastrowid,)).fetchone()
        except ValueError as exc:
            return self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except sqlite3.IntegrityError as exc:
            return self.send_json(HTTPStatus.CONFLICT, {"error": "A related record is missing or a unique value is already in use."})
        return self.send_json(HTTPStatus.CREATED, dict(row))

    def update_resource(self, resource, record_id):
        try:
            record = self.validate_record(resource, self.body_json(), partial=True)
            assignments = ", ".join(f"{key} = ?" for key in record)
            with connect() as db:
                cursor = db.execute(
                    f"UPDATE {resource} SET {assignments} WHERE id = ?",
                    [*record.values(), record_id],
                )
                if cursor.rowcount == 0:
                    return self.send_json(HTTPStatus.NOT_FOUND, {"error": "Record not found."})
                row = db.execute(f"SELECT * FROM {resource} WHERE id = ?", (record_id,)).fetchone()
        except ValueError as exc:
            return self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except sqlite3.IntegrityError:
            return self.send_json(HTTPStatus.CONFLICT, {"error": "A related record is missing or a unique value is already in use."})
        return self.send_json(HTTPStatus.OK, dict(row))

    def delete_resource(self, resource, record_id):
        with connect() as db:
            cursor = db.execute(f"DELETE FROM {resource} WHERE id = ?", (record_id,))
        if cursor.rowcount == 0:
            return self.send_json(HTTPStatus.NOT_FOUND, {"error": "Record not found."})
        return self.send_json(HTTPStatus.OK, {"deleted": True})

    def do_GET(self):
        self.handle_request()

    def do_POST(self):
        self.handle_request()

    def do_PATCH(self):
        self.handle_request()

    def do_DELETE(self):
        self.handle_request()

    def handle_request(self):
        try:
            self.dispatch()
        except BrokenPipeError:
            return
        except Exception:
            logging.exception("Request failed: %s %s", self.command, self.path)
            try:
                self.send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "An unexpected server error occurred."})
            except (BrokenPipeError, OSError):
                pass


if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), CollegeHandler)
    logging.info("Smart College listening on port %s", port)
    server.serve_forever()
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(120) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('admin','student','teacher') NOT NULL,
    student_id INT NULL,
    teacher_id INT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (student_id)
        REFERENCES students(id) ON DELETE CASCADE,

    FOREIGN KEY (teacher_id)
        REFERENCES teachers(id) ON DELETE CASCADE
);
