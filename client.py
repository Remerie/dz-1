import json
import logging
import socket
import struct
import sys
from pathlib import Path

HOST = "127.0.0.1"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8080

logging.basicConfig(
    filename=Path(__file__).with_name("client.log"),
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    encoding="utf-8",
)
logger = logging.getLogger("CLIENT")


def send_request(request):
    """Отправляет запрос и возвращает код ответа и разобранное JSON-тело."""
    logger.info("Отправка запроса: %s", request.replace("\n", " | "))

    with socket.create_connection((HOST, PORT), timeout=5) as client:
        client.settimeout(5)
        client.sendall(request.encode("utf-8"))
        client.shutdown(socket.SHUT_WR)

        response = bytearray()
        while True:
            chunk = client.recv(4096)
            if not chunk:
                break
            response.extend(chunk)

    response_text = response.decode("utf-8").strip()
    status_line, separator, body_text = response_text.partition("\n")

    if not separator:
        raise ValueError("Сервер вернул ответ без JSON-тела")

    try:
        status_code = int(status_line.split(maxsplit=1)[0])
        body = json.loads(body_text)
    except (ValueError, json.JSONDecodeError, IndexError) as error:
        raise ValueError(f"Некорректный ответ сервера: {response_text}") from error

    logger.info("Получен ответ: %s %s", status_code, body)
    return status_code, body


def run_check(name, request, expected_status, validator=None):
    """Выполняет тест и проверяет код и, при необходимости, тело ответа."""
    print(f"\n{name}")
    try:
        status_code, body = send_request(request)

        if status_code != expected_status:
            raise AssertionError(
                f"Ожидался код {expected_status}, получен {status_code}: {body}"
            )

        if validator is not None and not validator(body):
            raise AssertionError(f"Тело ответа не прошло проверку: {body}")

        print(f"[OK] Получен ожидаемый ответ: {status_code}, {body}")
        logger.info("Тест пройден: %s", name)
        return body

    except (OSError, ValueError, AssertionError) as error:
        print(f"[ОШИБКА] {error}")
        logger.exception("Тест не пройден: %s", name)
        return None


def reset_connection():
    """Принудительно сбрасывает TCP-соединение для проверки устойчивости сервера."""
    print("\nПроверка принудительного обрыва TCP-соединения")
    try:
        with socket.create_connection((HOST, PORT), timeout=5) as client:
            client.sendall(b"GET /users")
            linger_format = "hh" if sys.platform == "win32" else "ii"
            client.setsockopt(
                socket.SOL_SOCKET,
                socket.SO_LINGER,
                struct.pack(linger_format, 1, 0),
            )

        logger.info("TCP-соединение принудительно сброшено")
        print("[OK] Соединение принудительно сброшено")
        return True
    except OSError as error:
        logger.exception("Не удалось выполнить тест обрыва соединения")
        print(f"[ОШИБКА] {error}")
        return False


def main():
    logger.info("Клиент запущен")
    print("Клиент запущен")

    passed = 0
    total = 0

    total += 1
    users = run_check(
        "1. Получение списка пользователей",
        "GET /users",
        200,
        lambda body: isinstance(body, dict) and "user1" in body and "user2" in body,
    )
    passed += users is not None

    total += 1
    user = run_check(
        "2. Получение данных пользователя",
        "GET /users/user1",
        200,
        lambda body: isinstance(body, dict) and body.get("name") == "Алексей",
    )
    passed += user is not None

    previous_score = user.get("score") if isinstance(user, dict) else None
    total += 1
    updated_user = run_check(
        "3. Изменение игрового счёта через POST",
        'POST /users/user1/score\n{"score": 100}',
        200,
        lambda body: (
            isinstance(body, dict)
            and isinstance(previous_score, (int, float))
            and body.get("score") == previous_score + 100
        ),
    )
    passed += updated_user is not None

    invalid_requests = [
        (
            "4. Несуществующий пользователь",
            "GET /users/user99",
            404,
        ),
        (
            "5. Несуществующий маршрут",
            "GET /foo",
            404,
        ),
        (
            "6. Пустое тело POST",
            "POST /users/user1/score\n",
            400,
        ),
        (
            "7. Некорректный JSON",
            'POST /users/user1/score\n{"score":',
            400,
        ),
        (
            "8. Неверный тип score в JSON",
            'POST /users/user1/score\n{"score": "100"}',
            400,
        ),
    ]

    for name, request, expected_status in invalid_requests:
        total += 1
        result = run_check(
            name,
            request,
            expected_status,
            lambda body: isinstance(body, dict) and "error" in body,
        )
        passed += result is not None

    total += 1
    result = run_check(
        "9. Неподдерживаемый метод DELETE",
        "DELETE /users",
        405,
        lambda body: isinstance(body, dict) and "error" in body,
    )
    passed += result is not None

    total += 1
    result = run_check(
        "10. Проверка обработки внутренней ошибки",
        "TEST 500",
        500,
        lambda body: isinstance(body, dict) and "error" in body,
    )
    passed += result is not None

    total += 1
    reset_ok = reset_connection()
    health_check = run_check(
        "11. Проверка работы сервера после обрыва соединения",
        "GET /users",
        200,
        lambda body: isinstance(body, dict) and "user1" in body,
    )
    passed += reset_ok and health_check is not None

    print(f"\nИтог: {passed}/{total} проверок пройдено.")
    logger.info("Клиент завершил работу: %s/%s проверок пройдено", passed, total)

    if passed == total:
        print("Все проверки пройдены.")
    else:
        print("Есть проверки, которые не прошли. См. сообщения выше и client.log.")


if __name__ == "__main__":
    main()
