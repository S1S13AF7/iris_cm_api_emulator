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
    "db_sqlite3": True,
    "db_pymysql": True,
    "mysql": {
        "host": "localhost",
        "user": "root",
        "password": "",
        "db": "db",
    },
}

RUNTIME_PROXY_STATE = {
    "proxy_url": "",
    "use_proxy": False,
}

RUNTIME_DB_STATE = {
    "db_sqlite3": True,
    "db_pymysql": False,
    "mysql": dict(DEFAULT_JSON_CONF["mysql"]),
}

_CONFIG_INITIALIZED = False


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


def get_mysql_conn():
    if not RUNTIME_DB_STATE.get("db_pymysql"):
        return None
    try:
        import pymysql
        import pymysql.cursors
    except ImportError:
        RUNTIME_DB_STATE["db_pymysql"] = False
        return None

    m_cfg = RUNTIME_DB_STATE.get("mysql") or {}
    try:
        return pymysql.connect(
            host=str(m_cfg.get("host") or "localhost"),
            user=str(m_cfg.get("user") or "root"),
            password=str(m_cfg.get("password") or ""),
            db=str(m_cfg.get("db") or "db"),
            charset="utf8mb4",
            autocommit=True,
            cursorclass=pymysql.cursors.DictCursor,
        )
    except Exception:
        RUNTIME_DB_STATE["db_pymysql"] = False
        return None


def init_mysql_schema(conn) -> bool:
    if not conn:
        return False
    try:
        with conn.cursor() as cur:
            cur.execute(
                """CREATE TABLE IF NOT EXISTS `userbot_bind` (
                    `platform` enum('vk','tg') NOT NULL DEFAULT 'vk',
                    `id_user` bigint(20) NOT NULL DEFAULT 0,
                    `code` varchar(8) NOT NULL DEFAULT '',
                    `date` int(11) NOT NULL DEFAULT 0,
                    `id_chat` bigint(20) NOT NULL DEFAULT 0,
                    `id_duty` bigint(20) NOT NULL DEFAULT 0,
                    `title` text NOT NULL,
                    PRIMARY KEY (`platform`, `id_user`, `code`)
                ) ENGINE=MyISAM DEFAULT CHARSET=utf8mb4;"""
            )
            cur.execute("SHOW COLUMNS FROM `userbot_bind` LIKE 'platform'")
            if not cur.fetchone():
                cur.execute(
                    "ALTER TABLE `userbot_bind` "
                    "ADD COLUMN `platform` enum('vk','tg') NOT NULL DEFAULT 'vk' FIRST"
                )
        return True
    except Exception:
        return False


def load_json_config(base_dir: str = None, force: bool = False) -> dict:
    global _CONFIG_INITIALIZED
    if _CONFIG_INITIALIZED and not force:
        return {
            "proxy_url": RUNTIME_PROXY_STATE["proxy_url"],
            "use_proxy": RUNTIME_PROXY_STATE["use_proxy"],
            "db_sqlite3": RUNTIME_DB_STATE["db_sqlite3"],
            "db_pymysql": RUNTIME_DB_STATE["db_pymysql"],
            "mysql": dict(RUNTIME_DB_STATE["mysql"]),
        }

    if not base_dir:
        base_dir = get_project_dir()
    conf_path = os.path.join(os.path.abspath(base_dir), "conf.json")
    need_save = False

    if not os.path.exists(conf_path):
        cfg = json.loads(json.dumps(DEFAULT_JSON_CONF))
        need_save = True
    else:
        try:
            with open(conf_path, "r", encoding="utf-8-sig") as f:
                cfg = json.load(f)
            if not isinstance(cfg, dict):
                raise ValueError("conf.json должен содержать JSON-объект")
        except Exception as e:
            print(f"⚠️ Ошибка чтения conf.json ({e}) — файл не перезаписан")
            return {
                "proxy_url": RUNTIME_PROXY_STATE["proxy_url"],
                "use_proxy": RUNTIME_PROXY_STATE["use_proxy"],
                "db_sqlite3": RUNTIME_DB_STATE["db_sqlite3"],
                "db_pymysql": RUNTIME_DB_STATE["db_pymysql"],
                "mysql": dict(RUNTIME_DB_STATE["mysql"]),
            }

    for k, v in DEFAULT_JSON_CONF.items():
        if k not in cfg:
            cfg[k] = json.loads(json.dumps(v)) if isinstance(v, dict) else v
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

    db_sqlite3 = True
    if not bool(cfg.get("db_sqlite3", True)):
        cfg["db_sqlite3"] = True
        need_save = True

    db_pymysql = bool(cfg.get("db_pymysql", False))
    raw_mysql = cfg.get("mysql") if isinstance(cfg.get("mysql"), dict) else {}
    mysql_cfg = {}
    for mk, mv in DEFAULT_JSON_CONF["mysql"].items():
        mysql_cfg[mk] = str(raw_mysql.get(mk, mv)) if raw_mysql.get(mk) is not None else mv
        if mk not in raw_mysql:
            need_save = True
    for mk, mv in raw_mysql.items():
        if mk not in mysql_cfg:
            mysql_cfg[mk] = mv

    RUNTIME_PROXY_STATE.update({
        "proxy_url": proxy_url if use_proxy else "",
        "use_proxy": use_proxy,
    })
    RUNTIME_DB_STATE.update({
        "db_sqlite3": db_sqlite3,
        "db_pymysql": db_pymysql,
        "mysql": dict(mysql_cfg),
    })

    if db_pymysql:
        conn = get_mysql_conn()
        if conn and init_mysql_schema(conn):
            print("✅ MySQL")
            conn.close()
        else:
            if conn:
                conn.close()
            db_pymysql = False
            cfg["db_pymysql"] = False
            RUNTIME_DB_STATE["db_pymysql"] = False
            need_save = True

    ordered_cfg = {}
    if "api_http" in cfg:
        ordered_cfg["api_http"] = str(cfg["api_http"]).strip()
    ordered_cfg.update({
        "proxy_url": proxy_url,
        "use_proxy": use_proxy,
        "db_sqlite3": db_sqlite3,
        "db_pymysql": db_pymysql,
        "mysql": mysql_cfg,
    })
    for k, v in cfg.items():
        if k not in ordered_cfg:
            ordered_cfg[k] = v

    if need_save:
        with open(conf_path, "w", encoding="utf-8") as f:
            json.dump(ordered_cfg, f, ensure_ascii=False, indent="\t")

    _CONFIG_INITIALIZED = True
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
