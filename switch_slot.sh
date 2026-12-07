set -euo pipefail
cd "$(dirname "$0")"
TARGET="${1:?Cách dùng: ./switch_slot.sh blue|green}"
case "$TARGET" in blue|green) ;; *) echo "Chỉ nhận blue hoặc green"; exit 1;; esac
CONF=frontend/nginx.conf

echo "[1/4] Khởi động lại slot $TARGET để nạp trạng thái mới nhất"
docker compose restart "backend-$TARGET" >/dev/null

echo "[2/4] Chờ slot $TARGET sẵn sàng (tối đa 2 phút)"
READY=0
for _ in $(seq 1 40); do
  if docker compose exec -T "backend-$TARGET" python -c \
     "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/api/health', timeout=3).status == 200 else 1)" \
     >/dev/null 2>&1; then READY=1; break; fi
  sleep 3
done
if [ "$READY" != 1 ]; then echo "Slot $TARGET chưa sẵn sàng. HUỶ đổi, giữ nguyên slot hiện tại."; exit 1; fi

echo "[3/4] Trỏ Nginx sang slot $TARGET"
cp "$CONF" "$CONF.bak"
sed -E "s/^( *)server backend-[a-z]+:8000;/\1server backend-$TARGET:8000;/" "$CONF.bak" > /tmp/nginx.new
cat /tmp/nginx.new > "$CONF"      # giữ nguyên file (bind mount), không dùng sed -i
if ! docker compose exec -T frontend nginx -t >/dev/null 2>&1; then
  echo "Cấu hình Nginx lỗi, khôi phục bản cũ."; cat "$CONF.bak" > "$CONF"; exit 1
fi
docker compose exec -T frontend nginx -s reload

echo "[4/4] Kiểm tra"
sleep 1
curl -s "localhost:${GATEWAY_PORT:-80}/api/health"; echo
