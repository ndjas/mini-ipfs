#!/usr/bin/env bash
# Проверка репликации: файл доступен на ноде 2 после остановки ноды 1.
set -euo pipefail
cd "$(dirname "$0")/.."

TMP=$(mktemp -d)
cleanup() {
  rm -rf "$TMP"
  docker start ipfs-node1 >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "0. Запускаем сервисы"
docker compose up -d --build --wait

echo "1. Загружаем файл на ноду 1"
head -c 1000000 /dev/urandom > "$TMP/original"
RESPONSE=$(curl -sSf -X PUT -F "file=@$TMP/original" http://localhost:8001/files)
CID=$(echo "$RESPONSE" | grep -oE '[0-9a-f]{64}' | head -n 1)
echo "   CID: $CID"

echo "2. Останавливаем ноду 1"
docker stop ipfs-node1 >/dev/null

echo "3. Скачиваем файл с ноды 2"
curl -sSf "http://localhost:8002/files/$CID" -o "$TMP/copy"

if cmp "$TMP/original" "$TMP/copy"; then
  echo "OK: содержимое совпадает"
else
  echo "FAIL: содержимое отличается"
  exit 1
fi
