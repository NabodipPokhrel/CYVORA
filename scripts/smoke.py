"""Real HTTP smoke check; --launch always uses a new temporary SQLite DB."""
import argparse
import base64
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

import httpx

from app import __version__

ROOT = Path(__file__).resolve().parents[1]


def check(base, health_only=False):
    with httpx.Client(base_url=base, timeout=2 if health_only else 15, trust_env=False) as client:
        health = client.get("/health")
        health.raise_for_status()
        assert health.json() == {"status": "ok", "database": "connected", "version": __version__}, health.text
        if health_only:
            return
        routes = ("/", "/consumer", "/business", "/scanner", "/website-checker",
                  "/verify", "/directory", "/emergency", "/community", "/community?mode=demo",
                  "/awareness", "/demo", "/status", "/consumer/register", "/consumer/login",
                  "/business/register", "/business/login", "/admin/login", "/static/css/style.css",
                  "/static/demo/scholarship-sample.png")
        for path in routes:
            response = client.get(path)
            assert response.status_code == 200, (path, response.status_code)
            assert response.headers["X-Content-Type-Options"] == "nosniff", path
        for path in ("/consumer/dashboard", "/business/trust", "/admin/community", "/consumer/safety", "/business/feedback", "/consumer/feedback"):
            response = client.get(path)
            assert response.status_code == 303 and response.headers["location"].startswith("/"), path
        response = client.get("/missing-test-page")
        assert response.status_code == 404 and "Return home" in response.text
        headers = {"X-CYVORA-Scan": "1"}
        response = client.post("/api/scan/message", headers=headers,
                               json={"value": "URGENT! Send your OTP now. Pay the advance fee to claim your prize."})
        response.raise_for_status()
        assert response.json()["score"] >= 70
        encoded = base64.b64encode((ROOT/"app/static/demo/scholarship-sample.png").read_bytes()).decode()
        response = client.post("/api/scan/image", headers=headers,
                               json={"image_base64": encoded, "language": "eng", "use_ai": False})
        response.raise_for_status()
        assert "Scholarship" in response.json()["details"]["ocr_text"]
        assert response.json()["score"] >= 70
        print(f"CYVORA {__version__}: database, {len(routes)} public routes, 6 protected routes, error handling, scanner and OCR passed.")


def launch():
    with tempfile.TemporaryDirectory(prefix="cyvora-smoke-") as directory:
        path = Path(directory)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        env = {**os.environ, "DATABASE_URL": f"sqlite:///{(path/'smoke.db').as_posix()}",
               "APP_ENV": "test", "ALLOWED_HOSTS": "127.0.0.1,localhost",
               "PUBLIC_BASE_URL": base, "OPENAI_API_KEY": "", "AI_MODEL": ""}
        with (path/"server.log").open("w+", encoding="utf-8") as log:
            server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app",
                                       "--host", "127.0.0.1", "--port", str(port), "--no-proxy-headers"],
                                      cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
            try:
                for _ in range(80):
                    try:
                        check(base, health_only=True)
                        break
                    except (httpx.HTTPError, AssertionError):
                        if server.poll() is not None:
                            raise RuntimeError("Server exited")
                        time.sleep(.25)
                else:
                    raise RuntimeError("Server did not start")
                check(base)
                assert (path/"smoke.db").is_file()
            except Exception:
                log.seek(0)
                print(log.read(), file=sys.stderr)
                raise
            finally:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--health-only", action="store_true")
    parser.add_argument("--launch", action="store_true")
    args = parser.parse_args()
    if args.launch:
        launch()
    else:
        check(args.url, args.health_only)
