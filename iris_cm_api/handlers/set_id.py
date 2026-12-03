import re
from vkbottle import BotBlueprint
from vkbottle.bot import Message
from iris_cm_api import utils

bot = BotBlueprint()
bot.labeler.vbml_ignore_case = True


@bot.on.chat_message(text=[
    "установить ид <chat_id>",
    "🗓 Код беседы: <chat_id>",
    "🗓 Код чата: <chat_id>",
    "🗓 Код чату: <chat_id>",
])
async def set_iris_id_wrapper(m: Message, chat_id: str):
    is_iris = (m.from_id == -174105461)
    if not is_iris:
        if not await utils.is_admin(m.ctx_api, m.peer_id, m.from_id):
            return "⚠ Эта команда доступна только администраторам чата."

    m_code = re.search(r"([0-9a-f]{8})", str(chat_id), re.IGNORECASE)
    if not m_code:
        if is_iris:
            return
        if len(chat_id) > 8:
            return "⚠ Слишком большой ID"
        if len(chat_id) < 8:
            return "⚠ Слишком короткий ID"
        code = str(chat_id).lower()
    else:
        code = m_code.group(1).lower()

    chat = await utils.get_chat(m.peer_id)
    chat.iris_id = code
    await chat.save()

    if not is_iris or chat.enable:
        return "✅ ID чата установлен"
