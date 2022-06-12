import re
from smartcontext.flow.util.app_util import get_help_message
import shlex


def get_message_tokens(say, event, logger):
    message_text = event['text']
    message_text = re.sub(r'<@U[A-Za-z0-9]+>', '', message_text)

    # This is to handle the special quote char in slack.
    message_text = message_text.replace('‘', "'").replace('’', "'")
    message_text = message_text.replace('“', '"').replace('”', '"')
    # message_text = message_text.lower().strip()
    message_text = message_text.strip()
    print('message_text: ', message_text)
    message_tokens = shlex.split(message_text)
    return message_tokens