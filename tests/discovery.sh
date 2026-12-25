#!/usr/bin/env bash
# Проверка обнаружения: новая нода 3 сама находит сеть и копирует старые файлы.
set -euo pipefail
cd "$(dirname "$0")/.."

TMP=$(mktemp -d)
cleanup() {
  rm -rf "$TMP"
  docker start ipfs-node1 ipfs-node2 >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "0. Запускаем ноды 1 и 2 (без ноды 3)"
docker compose --profile extra rm -sf node3 >/dev/null 2>&1
docker compose up -d --build --wait

echo "1. Загружаем файл на ноду 1"
head -c 1000000 /dev/urandom > "$TMP/original"
RESPONSE=$(curl -sSf -X PUT -F "file=@$TMP/original" http://localhost:8001/files)
CID=$(echo "$RESPONSE" | grep -oE '[0-9a-f]{64}' | head -n 1)
echo "   CID: $CID"

echo "2. Подключаем новую ноду 3"
docker compose --profile extra up -d --build --wait

echo "3. Ждём, пока нода 3 скопирует файл"
for _ in $(seq 60); do
  if curl -sf "http://localhost:8003/manifests/$CID?local=true" >/dev/null; then break; fi
  sleep 1
done
echo "   Ноды, известные ноде 3: $(curl -sSf http://localhost:8003/peers)"

echo "4. Останавливаем ноды 1 и 2, скачиваем файл с ноды 3"
docker stop ipfs-node1 ipfs-node2 >/dev/null
curl -sSf "http://localhost:8003/files/$CID" -o "$TMP/copy"

if cmp "$TMP/original" "$TMP/copy"; then
  echo "OK: новая нода получила файл"
else
  echo "FAIL: содержимое отличается"
  exit 1
fi
