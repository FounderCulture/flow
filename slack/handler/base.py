from smartcontext.flow.util.text_util import get_message_tokens
from smartcontext.flow.slack.singleton import get_notion_meta_db_singleton, get_thread_db_singleton, \
    get_web_client_singleton
from tinydb import Query


class BaseHandler:
    CMD = ''
    def __init__(self, say, event, logger, thread_info=None, params=None):
        self._say = say
        self._event = event
        self._logger = logger
        if params is not None:
            self._params = params
        else:
            self._params = get_message_tokens(say, event, logger)

        # Remove the redundant command params if it exists.
        if len(self._params) > 0 and self._params[0] == self.CMD:
            self._params = self._params[1:]

        if thread_info is None:
            self._init_thread_info()
        else:
            self._thread_info = thread_info

    def _init_thread_info(self):
        self._thread_info = {
            'channel': self._event['channel'],
            'thread_ts': self._event['event_ts'],
            'messages': [],
            'type': None,
            'state': None,
        }

    def _save_thread_info(self, thread_info=None):
        thread_info = thread_info or self._thread_info
        thread_db = get_thread_db_singleton()
        ThreadQuery = Query()
        db_update_result = thread_db.upsert(
            thread_info, (ThreadQuery.thread_ts == thread_info['thread_ts'])
                         & (ThreadQuery.channel == thread_info['channel']))
        self._logger.error(f'Thread DB update results: {db_update_result}')

    def _thread_say(self, text):
        if self._thread_info is None:
            raise Exception('I cannot find a thread to post message yet.')
        get_web_client_singleton().chat_postMessage(
            channel=self._thread_info['channel'],
            thread_ts=self._thread_info['thread_ts'],
            text=text
        )

    def _thread_react(self, emoji):
        get_web_client_singleton().reactions_add(
            channel=self._thread_info['channel'],
            name=emoji,
            timestamp=self._event['ts']
        )

    @property
    def state(self):
        return self._thread_info['state']

    @state.setter
    def state(self, value):
        state_value_before = self._thread_info.get('state', '')
        self._thread_info['state'] = value
        self._logger.info(f'State change: [{state_value_before}] -> [{value}]')
        self._save_thread_info()


class NotionBaseHandler(BaseHandler):
    def __init__(self, say, event, logger, thread_info=None):
        notion_meta = get_notion_meta_db_singleton()
        NotionQuery = Query()
        notion_db_id = notion_meta.search(NotionQuery.type == 'db_id')
        if not notion_db_id:
            say('I have not found any Notion DB. Do you want to configure one?'
                'If so, please use `database <url>` to update database url.')
        else:
            notion_db_id = notion_db_id[0]['id']
        self._notion_db_id = notion_db_id

        super().__init__(say, event, logger, thread_info)



    def _init_thread_info(self):
        super()._init_thread_info()
        self._thread_info.update({
            'notion_page': {
                'id': self._notion_db_id,
            },
        })
