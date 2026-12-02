#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "🚀 啟動 Python FastAPI 台股資料與十年回測後端 (Port 8000)..."
"$ROOT_DIR/backend/.venv/bin/uvicorn" app.main:app \
  --app-dir "$ROOT_DIR/backend" \
  --host 0.0.0.0 \
  --port 8000 &
BACKEND_PID=$!

cleanup() {
  echo "正在關閉後端服務..."
  kill "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

sleep 2

echo "📱 啟動 Next.js 手機優先響應式前端網站 (Port 3000)..."
LOCAL_IP=$(hostname -I 2>/dev/null | awk '{print $1}' || echo "localhost")
echo "------------------------------------------------------------"
echo "💻 電腦瀏覽網址: http://localhost:3000"
echo "📱 手機同 Wi-Fi 瀏覽網址: http://${LOCAL_IP}:3000"
echo "------------------------------------------------------------"

npm --prefix "$ROOT_DIR/frontend" run start
