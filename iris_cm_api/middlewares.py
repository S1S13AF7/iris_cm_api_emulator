from vkbottle import BaseMiddleware
from vkbottle.bot import Message


class OnlyUsersMiddleware(BaseMiddleware):

    async def pre(self, message: Message):
        if message.from_id == -174105461:
            return True
        return message.from_id > 0
