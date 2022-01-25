import re
from smartcontext.flow.util.app_util import get_help_message


def get_message_tokens(say, event, logger):
    message_text = event['text']
    message_text = re.sub(r'<@U[A-Za-z0-9]+>', '', message_text)
    message_text = message_text.lower().strip()
    if message_text == '' or message_text == 'help':
        say(get_help_message())
        return
    message_tokens = message_text.split()
    return message_tokens