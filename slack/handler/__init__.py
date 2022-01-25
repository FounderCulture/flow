from smartcontext.flow.slack.handler.base import BaseHandler
from smartcontext.flow.slack.handler.meeting import _handle_checkin, MeetingHandler, CheckinHandler
from smartcontext.flow.slack.handler.ticket import BugHandler, FeatureHandler
from smartcontext.flow.slack.singleton import get_thread_db_singleton
from smartcontext.flow.util.app_util import get_help_message
from smartcontext.flow.util.text_util import get_message_tokens
from tinydb import Query

CMD_HANDLERS = {
    'checkin': CheckinHandler,
    'bug': BugHandler,
    'feature': FeatureHandler,
    'meeting': MeetingHandler,
}


def create_handler(thread_info, say, event, logger):
    handler_class = CMD_HANDLERS[thread_info['type']]
    return handler_class(say, event, logger, thread_info=thread_info)


def handle_thread_message(say, event, logger):
    logger.warning(f'Handle thread event: {event}')
    thread_db = get_thread_db_singleton()
    ThreadQuery = Query()
    thread_info = thread_db.search(
        (ThreadQuery.thread_ts == event['thread_ts'])
        & (ThreadQuery.channel == event['channel']))
    if not thread_info:
        logger.error(f'Cannot find thread in the thread DB for event {event}')
        say("""It looks like you @me in a thread that I am not familar with. It could be either because it is not a
thread created by me or my memory has been cleared. Would you mind start a new thread and @ mention me again?'
""")
        return
    else:
        thread_info = thread_info[0]

    handler = create_handler(thread_info, say, event, logger)
    handler.handle()


def handle_channel_message(say, event, logger):
    message_tokens = get_message_tokens(say, event, logger)
    cmd = message_tokens[0]
    if cmd not in CMD_HANDLERS:
        say('Sorry, I cannot understand you. Here is my help message.')
        say(get_help_message())
        return

    CMD_HANDLERS[cmd](say, event, logger).handle()


def is_thread_message(event):
    return 'thread_ts' in event
