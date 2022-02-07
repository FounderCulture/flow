"""This file stores all singleton getter functions."""
import os
from slack_bolt import App
from slack_sdk import WebClient
from smartcontext.flow.notion.client import NotionClient
from smartcontext.flow.util.app_util import get_app_config_dir
from tinydb import TinyDB

_SINGLETONS = {}


def _get_singleton(key, constructor):
    if key not in _SINGLETONS:
        _SINGLETONS[key] = constructor()
    return _SINGLETONS[key]


def get_notion_client_singleton():
    return _get_singleton(
        'NOTION_CLIENT',
        lambda: NotionClient(api_key=os.environ['NOTION_API_KEY']))


def get_notion_meta_db_singleton():
    return _get_singleton(
        'NOTION_META_DB',
        lambda: TinyDB(os.path.join(get_app_config_dir(), 'notion_meta.json')))


def get_thread_db_singleton():
    return _get_singleton(
        'THREAD_DB',
        lambda: TinyDB(os.path.join(get_app_config_dir(), 'thread.json')))


def get_checkin_questions_db_singleton():
    return _get_singleton(
        'CHECKIN_QUESTIONS_DB',
        lambda: TinyDB(os.path.join(get_app_config_dir(), 'checkin_questions.json')))


def get_user_profile_db_singleton():
    return _get_singleton(
        'USER_PROFILE_DB',
        lambda: TinyDB(os.path.join(get_app_config_dir(), 'user_profile.json')))


def get_app_singleton():
    return _get_singleton(
        'APP',
        lambda: App(token=os.environ["SLACK_BOT_TOKEN"]))


def get_web_client_singleton():
    return _get_singleton(
        'WEB_CLIENT',
        lambda: WebClient(token=os.environ.get("SLACK_BOT_TOKEN")))
