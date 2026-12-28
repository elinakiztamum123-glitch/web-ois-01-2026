import logging
from typing import Protocol

logger = logging.getLogger("app.notify")


class Notifier(Protocol):
    def send(self, message_id: int, recipient: str, subject: str, body: str) -> None:
        """Доставить сообщение"""


class LogNotifier:
    def send(self, message_id: int, recipient: str, subject: str, body: str) -> None:
        logger.info(
            "Письмо №%s для %s: %s. %s",
            message_id,
            recipient,
            subject,
            body,
            extra={"action": "notify_sent", "message_id": message_id},
        )
