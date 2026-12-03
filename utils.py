import configparser
import functools
import json
import os
import socket
import sys
from urllib.parse import urlparse

import aiohttp
import pydantic
from tortoise import Tortoise
from vkbottle import API
from vkbottle.bot import Message

from iris_cm_api.models import Chat

DEFAULT_JSON_CONF = {
    "proxy_url": "http://127.0.0.1:18080",
    "use_proxy": True,
}

RUNTIME_PROXY_STATE = {
    "proxy_url": "",
    "use_proxy": False,
}


def get_project_dir() -> str:
    exe_dir = os.path.dirname(os.path.abspath(sys.executable))
    parent = os.path.dirname(exe_dir)
    if os.path.basename(parent).lower() in ("env", "venv", ".venv"):
        return os.path.dirname(parent)
    return os.getcwd()


def check_proxy_alive(proxy_url: str, timeout: float = 2.0) -> bool:
    try:
        parsed = urlparse(str(proxy_url or "").strip())
        host = parsed.hostname
        port = parsed.port
        if not host or not port:
            return False
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except Exception:
        return False


def load_json_config(base_dir: str = None) -> dict:
    if not base_dir:
        base_dir = get_project_dir()
    conf_path = os.path.join(os.path.abspath(base_dir), "conf.json")
    need_save = False

    if not os.path.exists(conf_path):
        cfg = dict(DEFAULT_JSON_CONF)
        need_save = True
    else:
        try:
            with open(conf_path, "r", encoding="utf-8-sig") as f:
                cfg = json.load(f)
            if not isinstance(cfg, dict):
                raise ValueError("conf.json должен содержать JSON-объект")
        except Exception as e:
            print(f"⚠️ Ошибка чтения conf.json ({e}) — файл не перезаписан")
            return dict(RUNTIME_PROXY_STATE)

    for k, v in DEFAULT_JSON_CONF.items():
        if k not in cfg:
            cfg[k] = v
            need_save = True

    proxy_url = str(cfg.get("proxy_url") or DEFAULT_JSON_CONF["proxy_url"]).strip()
    use_proxy = bool(cfg.get("use_proxy", False))

    if use_proxy:
        if check_proxy_alive(proxy_url):
            print("✅ Proxy")
        else:
            use_proxy = False
            cfg["use_proxy"] = False
            need_save = True

    ordered_cfg = {
        "proxy_url": proxy_url,
        "use_proxy": use_proxy,
    }
    for k, v in cfg.items():
        if k not in ordered_cfg:
            ordered_cfg[k] = v

    if need_save:
        with open(conf_path, "w", encoding="utf-8") as f:
            json.dump(ordered_cfg, f, ensure_ascii=False, indent="\t")

    RUNTIME_PROXY_STATE.update({
        "proxy_url": proxy_url if use_proxy else "",
        "use_proxy": use_proxy,
    })
    return ordered_cfg


class BotConfig(pydantic.BaseModel):
    token: str

    @pydantic.validator('token')
    def token_validator(cls, v):
        if isinstance(v, str) and len(v) == 85:
            return v
        raise ValueError('85 символов для токена -_-')


class DatabaseConfig(pydantic.BaseModel):
    url: str = 'sqlite://db.sqlite3'

    @pydantic.validator('url')
    def url_validator(cls, v):
        if isinstance(v, str) and len(v):
            return v
        return 'sqlite://db.sqlite3'


class Config(pydantic.BaseModel):
    bot: BotConfig
    database: DatabaseConfig


async def init_tortoise(database_url: str):
    load_json_config(get_project_dir())
    await Tortoise.init(
        db_url=database_url,
        modules={'models': ['iris_cm_api.models']}
    )
    await Tortoise.generate_schemas()


def get_config(config_path: str = 'config.ini') -> Config:
    proj_dir = get_project_dir()
    load_json_config(proj_dir)
    if not os.path.isabs(config_path) and not os.path.exists(config_path):
        cand = os.path.join(proj_dir, config_path)
        if os.path.exists(cand):
            config_path = cand
    config = configparser.ConfigParser()
    config.read(config_path)
    return Config(**config._sections)


async def send_request(url: str, data: dict):
    async with aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(verify_ssl=False)
    ) as session:
        async with session.post(url, json=data) as resp:
            if await resp.text() == 'ok':
                return dict(response='ok')
            return await resp.json()


async def is_admin(api: API, peer_id: int, user_id: int) -> bool:
    conversation = await api.messages.get_conversation_members(peer_id=peer_id)
    for item in conversation.items:
        if user_id == item.member_id:
            return True if item.is_admin else False


def admin_only(func):
    @functools.wraps(func)
    async def wrapper(message: Message, *args, **kwargs):
        if await is_admin(message.ctx_api, message.peer_id, message.from_id):
            return await func(message, *args, **kwargs)
        return "⚠ Эта команда доступна только администраторам чата."

    return wrapper


async def get_chat(peer_id: int) -> Chat:
    return (await Chat.get_or_create(id=peer_id))[0]
