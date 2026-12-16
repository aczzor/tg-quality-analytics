"""Правило ответов админ-бота (п.3 замечаний ревьюера спринта 1).

Если команда вызвана в группе — результат отправляется ТОЛЬКО в личный чат
администратору. Если отправить в личку не удалось — бот ничего не публикует
в группе.
"""
import logging

from aiogram.types import Message

logger = logging.getLogger(__name__)


async def reply_via_dm(trigger: Message, text: str) -> bool:
    """Отправляет ответ в личный чат пользователю, вызвавшему команду.

    Работает и для команд из групп, и из лички. Возвращает True, если
    личное сообщение доставлено. В группу ничего не пишет.
    """
    user_id = trigger.from_user.id
    try:
        await trigger.bot.send_message(chat_id=user_id, text=text)
        return True
    except Exception:
        # Личное сообщение не доставлено (бот заблокирован, диалог не начат и т.п.).
        # В группу НЕ публикуем ничего — только лог.
        logger.warning("Не удалось отправить ЛС пользователю %s; в группу не публикуем", user_id)
        return False
