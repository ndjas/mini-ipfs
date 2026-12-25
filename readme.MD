# Упрощённое IPFS-хранилище

- **ipfs-node** (2 экземпляра) хранит файлы в виде чанков и манифестов. CID — это SHA-256 содержимого.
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
| uploader | http://localhost:8080/docs |

Остановка: `docker compose down`. Данные остаются в томах; `docker compose down -v` удаляет и их.

## Пример

```bash
# сгенерировать картинку и получить CID
curl -X POST http://localhost:8080/generate

# загрузить свой файл
curl -X PUT -F "file=@photo.jpg" http://localhost:8001/files

# скачать файл с ноды 2
curl http://localhost:8002/files/<CID> -o result.png
```

## Тесты

Юнит-тесты (сервисы должны быть запущены):

```bash
docker compose exec node1 python -m pytest tests -v
```

Интеграционный тест репликации (сам запускает сервисы):

```bash
bash tests/integration.sh
```


