import os
from pathlib import Path


def get_app_id():
    return os.environ['SLACK_BOT_TOKEN'] + '|' + os.environ['SLACK_APP_TOKEN']


def get_app_config_dir():
    base = os.path.expanduser('~/projects/smartcontext/app_config/')
    app_config_dir = os.path.join(base, get_app_id())
    Path(app_config_dir).mkdir(parents=True, exist_ok=True)
    return app_config_dir


def get_help_message():
    with open(os.path.expanduser('~/projects/smartcontext/flow/slack/help.txt')) as fid:
        return fid.read()
