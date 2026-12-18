import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen


HERE = os.path.dirname(os.path.abspath(__file__))
PROFILE_FILE = os.path.join(HERE, "student_profile.json")
HISTORY_FILE = os.path.join(HERE, "counsel_history.json")
PROFILE_FIELDS = ("class_name", "name", "desired_major", "strengths", "keywords", "concern")


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        save_json(path, default)
        return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


class CounselHandler(BaseHTTPRequestHandler):
    def send_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        parsed_path = urlsplit(self.path)
        if parsed_path.path == "/":
            try:
                with open(os.path.join(HERE, "counsel_bot.html"), "rb") as file:
                    body = file.read()
            except OSError as error:
                self.send_error(404, str(error))
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif parsed_path.path == "/api/profile":
            profiles = load_json(PROFILE_FILE, {})
            if not isinstance(profiles, dict):
                self.send_json(500, {"error": "학생 정보 파일 형식이 올바르지 않습니다."})
                return
            student_id = parse_qs(parsed_path.query).get("student_id", [""])[0].strip()
            students = profiles.get("students", {})
            if not isinstance(students, dict):
                self.send_json(500, {"error": "학생 정보 파일 형식이 올바르지 않습니다."})
                return
            if student_id:
                profile = students.get(student_id)
                if profile is None:
                    self.send_json(200, {"found": False})
                elif not isinstance(profile, dict):
                    self.send_json(500, {"error": "저장된 학생 정보 형식이 올바르지 않습니다."})
                else:
                    self.send_json(200, dict(profile, found=True))
            else:
                self.send_json(200, {key: value for key, value in profiles.items() if key != "students"})
        elif parsed_path.path == "/api/history":
            history = load_json(HISTORY_FILE, [])
            if not isinstance(history, list):
                self.send_json(500, {"error": "대화 기록 파일 형식이 올바르지 않습니다."})
                return
            student_id = parse_qs(parsed_path.query).get("student_id", [""])[0].strip()
            if student_id:
                history = [
                    record for record in history
                    if isinstance(record, dict) and record.get("student_id") == student_id
                ]
            self.send_json(200, history)
        else:
            self.send_error(404)

    def do_POST(self):
        try:
            data = self.read_json()
        except (ValueError, UnicodeDecodeError):
            self.send_json(400, {"error": "요청 본문은 올바른 JSON이어야 합니다."})
            return

        if self.path == "/api/profile":
            if not isinstance(data, dict):
                self.send_json(400, {"error": "학생 정보는 JSON 객체여야 합니다."})
                return
            student_id = data.get("student_id")
            if not isinstance(student_id, str) or not student_id.strip():
                self.send_json(400, {"error": "학번을 입력해 주세요."})
                return
            student_id = student_id.strip()
            if any(not isinstance(data.get(field, ""), str) for field in PROFILE_FIELDS):
                self.send_json(400, {"error": "학생 정보는 모두 문자열이어야 합니다."})
                return

            profiles = load_json(PROFILE_FILE, {})
            if not isinstance(profiles, dict):
                self.send_json(500, {"error": "학생 정보 파일 형식이 올바르지 않습니다."})
                return
            students = profiles.setdefault("students", {})
            if not isinstance(students, dict):
                self.send_json(500, {"error": "학생 정보 파일 형식이 올바르지 않습니다."})
                return
            profile = {"student_id": student_id}
            profile.update({field: data.get(field, "") for field in PROFILE_FIELDS})
            students[student_id] = profile
            save_json(PROFILE_FILE, profiles)
            self.send_json(200, {"ok": True})
        elif self.path == "/api/counsel":
            question = data.get("question") if isinstance(data, dict) else None
            if not isinstance(question, str) or not question.strip():
                self.send_json(400, {"error": "question 문자열이 필요합니다."})
                return

            student_id = data.get("student_id") if isinstance(data, dict) else None
            if not isinstance(student_id, str) or not student_id.strip():
                self.send_json(400, {"error": "학번을 먼저 조회해 주세요."})
                return
            student_id = student_id.strip()
            profiles = load_json(PROFILE_FILE, {})
            students = profiles.get("students", {}) if isinstance(profiles, dict) else {}
            if not isinstance(students, dict):
                self.send_json(500, {"error": "학생 정보 파일 형식이 올바르지 않습니다."})
                return
            profile = students.get(student_id)
            if not isinstance(profile, dict):
                self.send_json(404, {"error": "학생 정보를 먼저 저장해 주세요."})
                return

            prompt = "학생 프로필:\n{}\n\n질문:\n{}".format(
                json.dumps(profile, ensure_ascii=False), question
            )
            request = Request(
                "http://localhost:11434/api/chat",
                data=json.dumps({
                    "model": "qwen3.5:4b",
                    "messages": [
    {
        "role": "system",
        "content": (
            "너는 선생님으로 학생에게 진로를 상담해주는 역할이야."
            "학생에게 친절하고 자연스러운 한국어로 답하세요. "
            "답변은 일반 텍스트로 작성하세요. "
            "이모지, 장식용 기호, 마크다운 제목, 굵은 글씨, 글머리표는 사용하지 마세요. "
            "항목을 나눠야 한다면 1. 2. 3. 형식으로 쓰세요. "
            "마침표, 쉼표, 물음표처럼 문장에 필요한 문장부호는 유지하세요."
        ),
    },
    {"role": "user", "content": prompt},
],

                    "stream": False,
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            try:
                with urlopen(request, timeout=180) as response:
                    result = json.loads(response.read().decode("utf-8"))
                answer = result["message"]["content"]
                if not isinstance(answer, str):
                    raise ValueError("Ollama 응답에 답변 문자열이 없습니다.")
            except (OSError, ValueError, KeyError, TypeError) as error:
                self.send_json(502, {"error": "Ollama 요청 실패: {}".format(error)})
                return

            history = load_json(HISTORY_FILE, [])
            if not isinstance(history, list):
                self.send_json(500, {"error": "대화 기록 파일 형식이 올바르지 않습니다."})
                return
            history.append({
                "time": self.date_time_string(),
                "student_id": student_id,
                "class_name": profile.get("class_name", ""),
                "name": profile.get("name", ""),
                "question": question,
                "answer": answer,
            })
            save_json(HISTORY_FILE, history)
            self.send_json(200, {"answer": answer})
        else:
            self.send_error(404)


if __name__ == "__main__":
    print("Serving on http://localhost:8000")
    ThreadingHTTPServer(("", 8000), CounselHandler).serve_forever()
