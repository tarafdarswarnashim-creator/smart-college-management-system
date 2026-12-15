import http.cookiejar
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import app


class CollegeApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        app.DB_PATH = str(Path(cls.temp_dir.name) / "test.sqlite")
        app.init_db()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), app.CollegeHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        cls.temp_dir.cleanup()

    def setUp(self):
        self.cookies = http.cookiejar.CookieJar()
        self.client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies))

    def request(self, path, method="GET", body=None, client=None):
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(
            self.base_url + path,
            data=data,
            method=method,
            headers={"Content-Type": "application/json"} if data else {},
        )
        try:
            response = (client or self.client).open(request)
        except urllib.error.HTTPError as error:
            response = error
        return response.code, json.loads(response.read())

    def sign_in(self):
        code, result = self.request("/api/login", "POST", {"username": "admin", "password": "admin123"})
        self.assertEqual(code, 200, result)

    def test_api_requires_login_and_supports_record_workflows(self):
        code, _ = self.request("/api/students")
        self.assertEqual(code, 401)

        self.sign_in()
        code, result = self.request("/api/dashboard")
        self.assertEqual(code, 200)
        self.assertGreater(result["students"], 0)

        code, student = self.request("/api/students", "POST", {
            "name": "Test Learner",
            "email": "test.learner@example.edu",
            "program": "Computer Science",
            "year": 1,
            "status": "Active",
        })
        self.assertEqual(code, 201, student)

        code, attendance = self.request("/api/attendance", "POST", {
            "student_id": student["id"],
            "course_code": "CS-301",
            "date": "2026-12-15",
            "status": "Present",
        })
        self.assertEqual(code, 201, attendance)
        code, saved_attendance = self.request(f"/api/attendance/{attendance['id']}")
        self.assertEqual(code, 200)
        self.assertEqual(saved_attendance["student"], "Test Learner")

        code, payment = self.request("/api/payments", "POST", {
            "student_id": student["id"],
            "description": "Tuition",
            "amount": 1250,
            "due_date": "2026-12-31",
            "status": "Pending",
        })
        self.assertEqual(code, 201, payment)
        code, saved_payment = self.request(f"/api/payments/{payment['id']}")
        self.assertEqual(code, 200)
        self.assertEqual(saved_payment["student"], "Test Learner")

        code, faculty = self.request("/api/faculty", "POST", {
            "name": "Test Professor",
            "email": "test.professor@example.edu",
            "department": "Science",
            "title": "Lecturer",
        })
        self.assertEqual(code, 201, faculty)

        code, _ = self.request(f"/api/attendance/{attendance['id']}", "PATCH", {"status": "Absent"})
        self.assertEqual(code, 200)
        code, _ = self.request(f"/api/students/{student['id']}", "DELETE")
        self.assertEqual(code, 200)
        code, _ = self.request(f"/api/attendance/{attendance['id']}")
        self.assertEqual(code, 404)
        code, _ = self.request(f"/api/payments/{payment['id']}")
        self.assertEqual(code, 404)

    def test_invalid_records_are_rejected(self):
        self.sign_in()
        code, result = self.request("/api/students", "POST", {
            "name": "Invalid Year",
            "email": "invalid@example.edu",
            "program": "Engineering",
            "year": 99,
        })
        self.assertEqual(code, 400)
        self.assertIn("Year", result["error"])

        code, result = self.request("/api/students", "POST", {
            "name": "Unexpected Field",
            "email": "unexpected@example.edu",
            "program": "Engineering",
            "year": 1,
            "is_admin": True,
        })
        self.assertEqual(code, 400)
        self.assertIn("valid fields", result["error"])

        code, result = self.request("/api/attendance", "POST", {
            "student_id": 1,
            "course_code": "CS-301",
            "date": "not-a-date",
            "status": "Present",
        })
        self.assertEqual(code, 400)
        self.assertIn("YYYY-MM-DD", result["error"])

    def test_login_rejects_invalid_password(self):
        code, result = self.request("/api/login", "POST", {"username": "admin", "password": "wrong"})
        self.assertEqual(code, 401)
        self.assertIn("Incorrect", result["error"])


if __name__ == "__main__":
    unittest.main()
