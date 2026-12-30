import hashlib
import json
import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class FakeSGLangServer:
    def __init__(self, scenario="ok"):
        self.scenario = scenario
        self.requests = []
        self.client_ports = set()
        self.prefix_hashes = Counter()
        self.active = self.peak_concurrency = 0
        self.structured_attempts = self.plain_attempts = 0
        self.stop = threading.Event()
        self.lock = threading.Lock()

    @property
    def prefix_variants(self):
        return len(self.prefix_hashes)

    def __enter__(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            disable_nagle_algorithm = True

            def log_message(self, *args):
                pass

            def do_POST(self):
                if self.path != "/v1/chat/completions":
                    return self.send_error(404)
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fmt = payload.get("response_format", {}).get("type")
                prefix = hashlib.sha256(payload["messages"][0]["content"].encode()).hexdigest()
                mode = fake.scenario
                status = 500 if mode == "http_500" else 200
                if fmt and mode.startswith("unsupported_"):
                    status = 400 if mode == "unsupported_json_schema" else 422
                port = self.client_address[1]
                with fake.lock:
                    fake.requests.append(dict(payload=payload, response_format=fmt, prefix_hash=prefix,
                                              status=status, port=port))
                    fake.client_ports.add(port)
                    fake.prefix_hashes[prefix] += 1
                    fake.structured_attempts += int(bool(fmt))
                    fake.plain_attempts += int(not fmt)
                    fake.active += 1
                    fake.peak_concurrency = max(fake.peak_concurrency, fake.active)
                try:
                    if mode in ("timeout", "slow") and fake.stop.wait(30 if mode == "timeout" else .05):
                        # Shutdown cancels the delayed reply and the HTTP/1.1 read loop.
                        self.close_connection = True
                        return
                    answer = "请查看已保存的随访安排。"
                    content = {"malformed_json": "{", "extra_key": '{"answer":"a","extra":1}',
                               "duplicate_key": '{"answer":"a","answer":"b"}',
                               "non_string": 1, "oversize": json.dumps({"answer": "字"*601}),
                               "unsafe_answer": '{"answer":"建议服用999片。"}'}
                    msg = {"content": content.get(mode, json.dumps({"answer": answer}))}
                    if mode in ("tool_calls", "function_call", "refusal"):
                        msg[mode] = "rejected"
                    body = json.dumps({"choices": [{"message": msg}]}).encode()
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                finally:
                    with fake.lock:
                        fake.active -= 1

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base_url = f"http://127.0.0.1:{self.server.server_port}/v1"
        self.thread = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        self.thread.start()
        return self

    def close(self):
        self.stop.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def __exit__(self, *args):
        self.close()
