"""
KnowBoth 추천 테스트 서버 (표준 라이브러리만 사용)

실행:  python frontend/server.py          → http://127.0.0.1:8000
       python frontend/server.py --port 8080

API
  GET  /api/catalog     설문 화면용 기술 그룹·하위 영역·소프트스킬·경력 선택지
  POST /api/recommend   설문 입력(JSON) → 5개 직군 Match·TOP3·영역별 비교
  GET  /dashboard       팀 대시보드(frontend/dashboard.html). 공고 분석이 아래 /api/posting-fit 을 사용
  POST /api/posting-fit 새 채용공고(제목·본문) + 설문 입력 → 직무 판단 + 직무 기준 6개 영역 ± 차이
                        (팀 직무 분류 모델 사용: scikit-learn · joblib · pandas 필요)
"""

from __future__ import annotations

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

FRONTEND_DIR = Path(__file__).resolve().parent
ROOT = FRONTEND_DIR.parent
sys.path.insert(0, str(ROOT))

from services.recommendation_service import build_skill_catalog, recommend  # noqa: E402

# 정적 파일은 이 목록에 있는 것만 내보낸다 (경로 조작 방지)
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/test": ("test.html", "text/html; charset=utf-8"),
    "/test.html": ("test.html", "text/html; charset=utf-8"),
    "/dashboard": ("dashboard.html", "text/html; charset=utf-8"),        # 팀 대시보드 (공고 분석 = 직무 분류 모델)
    "/dashboard.html": ("dashboard.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
MAX_BODY = 200_000


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, body: bytes, content_type: str):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status, data):
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/catalog":
            return self._json(200, build_skill_catalog())
        if path in STATIC_FILES:
            name, ctype = STATIC_FILES[path]
            return self._send(200, (FRONTEND_DIR / name).read_bytes(), ctype)
        self._json(404, {"error": "없는 주소예요."})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if path not in ("/api/recommend", "/api/posting-fit"):
            return self._json(404, {"error": "없는 주소예요."})
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            return self._json(400, {"error": "요청 크기를 확인해 주세요."})
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if path == "/api/recommend":
                return self._json(200, recommend(payload))
            # 분류 모델(scikit-learn)은 이 기능을 쓸 때만 불러온다
            from services.posting_fit_service import analyze_posting_fit
            return self._json(200, analyze_posting_fit(payload))
        except RuntimeError as e:                   # 분류 모델 패키지 미설치
            return self._json(503, {"error": str(e)})
        except ValueError as e:                     # 입력 누락·형식 오류 (JSON 오류 포함)
            return self._json(400, {"error": str(e)})
        except Exception as e:                      # 계산 중 예기치 못한 오류
            return self._json(500, {"error": f"계산 중 오류가 났어요: {e}"})

    def log_message(self, fmt, *args):             # 콘솔 로그를 짧게
        sys.stderr.write("[server] " + (fmt % args) + "\n")


def main():
    parser = argparse.ArgumentParser(description="KnowBoth 추천 테스트 서버")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"KnowBoth 추천 테스트: http://{args.host}:{args.port}  (종료: Ctrl+C)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
