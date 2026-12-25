# Упрощённое IPFS-хранилище

- **ipfs-node** (минимум 2 экземпляра) хранит файлы в виде чанков и манифестов. CID — это SHA-256 содержимого.
- **Postgres** — своя база у каждой ноды. В ней лежат чанки (`blocks`) и манифесты (`manifests`).
- **uploader** генерирует PNG-картинку и загружает её на ноду 1.

Нужны Docker и Docker Compose.

## Запуск

```bash
docker compose up --build -d --wait
```

| Сервис | Swagger |
|---|---|
| Нода 1 | http://localhost:8001/docs |
| Нода 2 | http://localhost:8002/docs |
| Нода 3 (по желанию) | http://localhost:8003/docs |
| uploader | http://localhost:8080/docs |

Подключить третью ноду к работающей сети:

```bash
docker compose --profile extra up --build -d --wait
```

Остановка: `docker compose --profile extra down`. Данные остаются в томах; с ключом `-v` они удаляются.

## Пример

```bash
# сгенерировать картинку и получить CID
curl -X POST http://localhost:8080/generate

# загрузить свой файл
curl -X PUT -F "file=@photo.jpg" http://localhost:8001/files

# скачать файл с ноды 2
curl http://localhost:8002/files/<CID> -o result.png

# какие ноды знает нода 1
curl http://localhost:8001/peers
```

## Тесты

Юнит-тесты (сервисы должны быть запущены):

```bash
docker compose exec node1 python -m pytest tests -v
```

Интеграционные тесты (сами запускают сервисы):

```bash
bash tests/integration.sh   # репликация: нода 1 остановлена, файл отдаёт нода 2
bash tests/discovery.sh     # новая нода 3 находит сеть и копирует старые файлы
```


