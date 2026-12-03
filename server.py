import json
import logging
import socket
import sys
from pathlib import Path

HOST = "127.0.0.1"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8080

logging.basicConfig(
    filename=Path(__file__).with_name("server.log"),
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    encoding="utf-8",
)
logger = logging.getLogger("SERVER")

USERS_DATA = {
    "user1": {
        "name": "Алексей",
        "game": "Dota 2",
        "level": 42,
        "score": 15320,
        "playtime_hours": 210,
    },
    "user2": {
        "name": "Мария",
        "game": "Valorant",
        "level": 30,
        "score": 9870,
        "playtime_hours": 95,
    },
    "user3": {
        "name": "Игорь",
        "game": "CS2",
        "level": 55,
        "score": 21000,
        "playtime_hours": 340,
    },
}

STATUS_MESSAGES = {
    200: "OK",
    400: "Bad Request",
    404: "Not Found",
    405: "Method Not Allowed",
    500: "Internal Server Error",
}


def make_response(status_code, body):
    """Возвращает код ответа и тело в формате JSON."""
    return status_code, body


def process_request(raw_request):
    """Обрабатывает текстовый TCP-запрос и возвращает код и JSON-тело."""
    if not raw_request.strip():
        return make_response(400, {"error": "Пустой запрос"})

    request_line, separator, body = raw_request.partition("\n")
    request_line = request_line.strip()
    body = body.strip()

    if request_line == "TEST 500":
        raise RuntimeError("Тестовая ошибка сервера")

    parts = request_line.split()
    if len(parts) != 2:
        return make_response(400, {"error": "Неверный формат запроса"})

    method, path = parts

    if method not in ("GET", "POST"):
        return make_response(405, {"error": "Метод не поддерживается"})

    if method == "GET":
        if path == "/users":
            return make_response(200, USERS_DATA)

        if path.startswith("/users/"):
            user_id = path[len("/users/"):]

            if not user_id or "/" in user_id:
                return make_response(404, {"error": "Маршрут не найден"})

            if user_id not in USERS_DATA:
                return make_response(404, {"error": "Пользователь не найден"})

            return make_response(200, USERS_DATA[user_id])

        return make_response(404, {"error": "Маршрут не найден"})

    route_parts = path.strip("/").split("/")
    if (
        len(route_parts) != 3
        or route_parts[0] != "users"
        or not route_parts[1]
        or route_parts[2] != "score"
    ):
        return make_response(404, {"error": "Маршрут не найден"})

    user_id = route_parts[1]
    if user_id not in USERS_DATA:
        return make_response(404, {"error": "Пользователь не найден"})

    if not body:
        return make_response(400, {"error": "Тело POST-запроса отсутствует"})

    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return make_response(400, {"error": "Некорректный JSON"})

    if not isinstance(data, dict):
        return make_response(400, {"error": "Поле score должно быть числом"})

    score = data.get("score")
    if isinstance(score, bool) or not isinstance(score, (int, float)):
        return make_response(400, {"error": "Поле score должно быть числом"})

    USERS_DATA[user_id]["score"] += score
    return make_response(200, USERS_DATA[user_id])


def send_response(connection, status_code, body):
    status_message = STATUS_MESSAGES.get(status_code, "Internal Server Error")
    response = (
        f"{status_code} {status_message}\n"
        f"{json.dumps(body, ensure_ascii=False)}\n"
    )
    connection.sendall(response.encode("utf-8"))


def run_server():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((HOST, PORT))
        server.listen()

        logger.info("Сервер запущен на %s:%s", HOST, PORT)
        print(f"Сервер запущен: {HOST}:{PORT}")

        while True:
            connection, address = server.accept()
            logger.info("Клиент %s:%s подключился", address[0], address[1])

            with connection:
                try:
                    with connection.makefile("r", encoding="utf-8") as request_file:
                        raw_request = request_file.read()

                    logger.info(
                        "Клиент %s:%s отправил запрос: %s",
                        address[0],
                        address[1],
                        raw_request.strip().replace("\n", " | "),
                    )

                    status_code, response_body = process_request(raw_request)

                except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError) as error:
                    logger.warning("Клиент оборвал соединение: %s", error)
                    continue

                except Exception:
                    logger.exception("Внутренняя ошибка при обработке запроса")
                    status_code, response_body = make_response(
                        500,
                        {"error": "Внутренняя ошибка сервера"},
                    )

                try:
                    send_response(connection, status_code, response_body)
                    logger.info("Отправлен ответ: %s %s", status_code, STATUS_MESSAGES[status_code])
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError) as error:
                    logger.warning("Не удалось отправить ответ клиенту: %s", error)


if __name__ == "__main__":
    run_server()
