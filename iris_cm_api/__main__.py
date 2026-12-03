import functools
import hashlib
import os
import socket
import sys

_lock_dir = os.path.dirname(os.path.abspath(__file__)).lower()
_lock_port = 20000 + (
    int(hashlib.md5(_lock_dir.encode("utf-8")).hexdigest()[:8], 16)
    % 40000
)
_instance_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
try:
    _instance_sock.bind(("127.0.0.1", _lock_port))
except OSError:
    sys.exit(0)

from tortoise import Tortoise
from vkbottle import Bot
from vkbottle.http.client.aiohttp import AiohttpClient
from iris_cm_api import middlewares
from iris_cm_api.handlers import blueprints
from iris_cm_api.utils import RUNTIME_PROXY_STATE, get_config, init_tortoise


def enable_vkbottle_proxy(proxy_url: str):
    for method_name in ("request_text", "request_json", "request_raw", "request_content"):
        orig_method = getattr(AiohttpClient, method_name, None)
        if callable(orig_method):
            @functools.wraps(orig_method)
            async def proxy_method(self, *args, _orig=orig_method, **kwargs):
                kwargs.setdefault("proxy", proxy_url)
                return await _orig(self, *args, **kwargs)

            setattr(AiohttpClient, method_name, proxy_method)


if __name__ == "__main__":
    config = get_config()

    if RUNTIME_PROXY_STATE.get("use_proxy") and RUNTIME_PROXY_STATE.get("proxy_url"):
        enable_vkbottle_proxy(RUNTIME_PROXY_STATE["proxy_url"])

    bot = Bot(config.bot.token)
    bot.labeler.vbml_ignore_case = True

    bot.loop_wrapper.on_startup += [init_tortoise(config.database.url)]
    bot.loop_wrapper.on_shutdown += [Tortoise.close_connections()]

    for bl in blueprints:
        bl.load(bot)

    bot.labeler.message_view.register_middleware(middlewares.OnlyUsersMiddleware())

    bot.run_forever()
