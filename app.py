from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import base64
import json
import re
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from config import BASE_URL, API_KEY, LLM_MODEL, IMAGE_MODEL

ROOT = Path(__file__).parent
STATIC = ROOT / "static"
SKILL_PATH = ROOT / "skills" / "image-prompt-director" / "SKILL.md"
IMAGE_DIR = STATIC / "generated"
IMAGE_DIR.mkdir(parents=True, exist_ok=True)

SYSTEM_PROMPT = SKILL_PATH.read_text(encoding="utf-8")
HISTORY = []

def extract_json(text):
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end <= start:
        return None

    try:
        return json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError:
        return None

def normalize(data, raw):
    reply = data.get("reply")
    if not isinstance(reply, str) or not reply.strip():
        reply = raw.strip()[:1000]

    prompt = data.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        prompt = None

    questions = []
    if not prompt:
        for item in (data.get("questions") or [])[:3]:
            if not isinstance(item, dict):
                continue

            q = item.get("q")
            if not isinstance(q, str) or not q.strip():
                continue

            options = []
            for option in (item.get("options") or [])[:4]:
                if isinstance(option, str) and option.strip():
                    options.append(option.strip())

            questions.append({"q": q.strip(), "options": options})

    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        title = None

    return {
        "reply": reply.strip(),
        "questions": questions,
        "prompt": prompt.strip() if prompt else None,
        "title": title.strip() if title else None,
        "ready": bool(data.get("ready")) and bool(prompt)
    }

def call_llm(message):
    HISTORY.append({"role": "user", "content": message})

    url = BASE_URL.rstrip("/") + "/chat/completions"
    payload = {
        "model": LLM_MODEL,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + HISTORY[-12:],
        "temperature": 0.7
    }

    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + API_KEY
        },
        method="POST"
    )

    with urllib.request.urlopen(request, timeout=120) as response:
        raw = response.read().decode("utf-8")

    try:
        outer = json.loads(raw)
        content = outer["choices"][0]["message"]["content"]
    except Exception:
        content = raw

    data = extract_json(content)

    if data is None:
        result = {
            "reply": content.strip()[:1000],
            "questions": [],
            "prompt": None,
            "title": None,
            "ready": False
        }
    else:
        result = normalize(data, content)

    HISTORY.append({"role": "assistant", "content": content})
    return result

def image_ext(data):
    if data.startswith(b"\xff\xd8"):
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return "png"

def generate_image(prompt, size):
    url = BASE_URL.rstrip("/") + "/images/generations"

    payload = {
        "model": IMAGE_MODEL,
        "prompt": prompt,
        "n": 1,
        "size": size
    }

    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + API_KEY
        },
        method="POST"
    )

    with urllib.request.urlopen(request, timeout=180) as response:
        raw = response.read().decode("utf-8")

    data = json.loads(raw)
    items = data.get("data") or []

    if not items:
        raise RuntimeError("图片接口没有返回图片：" + raw[:300])

    item = items[0]
    b64 = item.get("b64_json")
    remote = item.get("url")

    if b64:
        if b64.startswith("data:"):
            b64 = b64.split(",", 1)[-1]
        image = base64.b64decode(b64)
    elif remote:
        image_request = urllib.request.Request(
            remote,
            headers={"User-Agent": "Mozilla/5.0"}
        )
        with urllib.request.urlopen(image_request, timeout=120) as response:
            image = response.read()
    else:
        raise RuntimeError("图片接口没有返回 url 或 b64_json")

    ext = image_ext(image)
    name = uuid.uuid4().hex + "." + ext
    (IMAGE_DIR / name).write_bytes(image)

    return "/generated/" + name

class Handler(BaseHTTPRequestHandler):
    def send_json(self, obj):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            data = (STATIC / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if self.path.startswith("/generated/"):
            name = self.path[len("/generated/"):]
            if re.fullmatch(r"[a-f0-9]{32}\.(png|jpg|webp)", name):
                path = IMAGE_DIR / name
                if path.is_file():
                    data = path.read_bytes()
                    if name.endswith(".png"):
                        ctype = "image/png"
                    elif name.endswith(".jpg"):
                        ctype = "image/jpeg"
                    else:
                        ctype = "image/webp"

                    self.send_response(200)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return

        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        if self.path == "/api/chat":
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
            message = body.get("message", "")

            try:
                result = call_llm(message)
            except urllib.error.HTTPError as error:
                detail = error.read().decode("utf-8", "replace")
                result = {
                    "reply": f"模型返回错误 HTTP {error.code}：{detail}",
                    "questions": [],
                    "prompt": None,
                    "title": None,
                    "ready": False,
                    "error": True
                }
            except Exception as error:
                result = {
                    "reply": f"调用模型失败：{error}",
                    "questions": [],
                    "prompt": None,
                    "title": None,
                    "ready": False,
                    "error": True
                }

            self.send_json(result)
            return
        if self.path == "/api/reset":
            HISTORY.clear()
            self.send_json({"ok": True})
            return

        if self.path == "/api/generate":
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
            prompt = str(body.get("prompt", "")).strip()
            size = str(body.get("size", "1024x1536")).strip()

            if not prompt:
                self.send_json({"error": "提示词为空"})
                return

            try:
                image_url = generate_image(prompt, size)
                self.send_json({"url": image_url})
            except urllib.error.HTTPError as error:
                detail = error.read().decode("utf-8", "replace")
                self.send_json({"error": f"图片接口 HTTP {error.code}：{detail}"})
            except Exception as error:
                self.send_json({"error": f"出图失败：{error}"})
            return

        self.send_response(404)
        self.end_headers()

    def log_message(self, fmt, *args):
        print(fmt % args)

if __name__ == "__main__":
    print("已加载技能：", SKILL_PATH)
    server = ThreadingHTTPServer(("127.0.0.1", 8000), Handler)
    print("服务已启动： http://127.0.0.1:8000")
    server.serve_forever()
