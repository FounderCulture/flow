from enum import Enum
import inspect
import random
from datetime import date, datetime
from smartcontext.flow.constant import FLOW_BUG_FEATURE_DB_ID
from smartcontext.flow.notion.client import get_database_id_from_url
from smartcontext.flow.slack.base import BaseHandler
from smartcontext.flow.slack.singleton import get_notion_client_singleton, get_notion_meta_db_singleton, \
    get_thread_db_singleton, get_web_client_singleton
from smartcontext.flow.slack.thread_handler import _process_thread_info
from smartcontext.flow.util.checkin_util import load_checkin_questions
from tinydb import Query


def get_part_of_day(h):
    return ("morning" if 5 <= h <= 11 else "afternoon"
    if 12 <= h <= 17 else "evening" if 18 <= h <= 22 else "night")


class MeetingHandler(BaseHandler):
    def __init__(self, say, event, logger, params, thread_info=None):
        self._say = say
        self._event = event
        self._logger = logger
        self._params = params

        notion_meta = get_notion_meta_db_singleton()
        NotionQuery = Query()
        notion_db_id = notion_meta.search(NotionQuery.type == 'db_id')
        if not notion_db_id:
            say('I have not found any Notion DB. Do you want to configure one?'
                'If so, please use `database <url>` to update database url.')
        else:
            notion_db_id = notion_db_id[0]['id']
        self._notion_db_id = notion_db_id

        if thread_info is None:
            self._thread_info = {
                'channel': self._event['channel'],
                'thread_ts': self._event['event_ts'],
                'notion_page': {
                    'id': self._notion_db_id,
                },
                'messages': [],
                'type': 'meeting',
                'state': 'NOT_STARTED'
            }
        else:
            self._thread_info = thread_info

    def _save_thread_info(self, thread_info):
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

    def _is_database_update_cmd(self):
        """Checks if it is a database update command."""
        return self._params is not None and len(self._params) == 1 and self._params[0].startswith('http')

    def _handle_database(self):
        url = self._params[0].strip('<>')
        if url.startswith('http') is False:
            raise ValueError(f'Unexpected parameter for meeting command: {self._params}')

        notion_db_id = get_database_id_from_url(url)
        notion_meta = get_notion_meta_db_singleton()
        NotionQuery = Query()
        db_update_result = notion_meta.upsert({
            'type': 'db_id',
            'id': notion_db_id
        }, NotionQuery.type == 'db_id')
        self._logger.error(f'DB update results: {db_update_result}')
        self._thread_say(f'Woot! I have successfully updated the Meeting Database page ID to be {notion_db_id}'
                         )

    @staticmethod
    def _get_default_title():
        today = date.today()
        date_str = today.strftime("%B-%d-%Y Sync")
        time_range_str = get_part_of_day(datetime.now().hour)
        return f'{date_str} {time_range_str} Sync'

    def _create_meeting_note(self, title=None):
        title = title or self._get_default_title()
        try:

            response = get_notion_client_singleton().create_page(
                self._notion_db_id, title=title, properties=None, children=None)
            notion_url = response['url']

            say_event = self._say(f""":butterfly: Hi there! Let's get you into flow for your upcoming meeting:
    ===================
    - Horray! I created this Notion meeting note for you: <{notion_url}|{title}>
    ===================
    _If you need any more help, or have ideas, text DROdio @ +1.202.250.3846_
            """)
        except Exception as e:
            self._logger.error(f'Found an error when creating Notion page: {e}')
            self._say(f"""Hi, we cannot create notion page in notion DB https://www.notion.so/{self._notion_db_id}.
  - First, please check if it is a database page (not a normal page). We will append a new page to that database.
      If you want to update it, please run `Flow meeting <URL>` to update the database.
  - Second, if it is a database page, check if you have shared your meeting database with the notion app.
You could follow instruction <https://www.notion.so/How-to-set-up-the-FlowBot-to-a-new-slack-workspace-3b1e9565c20c4bccaca4a5d7c87edada#02f43f6c54c545a597d6cd1c3f13a693|here>.
"""
                )
            return False

        self._thread_info['thread_ts'] = say_event['ts']
        self._thread_info['state'] = 'THREAD_CREATED'
        self._save_thread_info(self._thread_info)

        return True

    def _post_checkin_question(self):
        checkin_questions = load_checkin_questions()
        picked_question = random.choice(checkin_questions)
        self._thread_say(
            f"You can start your meeting with this check-in question: *{picked_question}*. "
            f"If you want a quick one. Please type `@Flow checkin quick` in this thread."
        )
        self.state = 'CHECKIN_QUESTION_ASKED'
        return True

    @property
    def state(self):
        return self._thread_info['state']

    @state.setter
    def state(self, value):
        self._thread_info['state'] = value
        self._save_thread_info(self._thread_info)

    def handle(self):
        if self.state == 'NOT_STARTED':
            # Update database is possible only for the channel command (not within thread).
            if self._is_database_update_cmd():
                return self._handle_database()
            return self._create_meeting_note() and self._post_checkin_question()
        elif self.state in ('THREAD_CREATED', 'CHECKIN_QUESTION_ASKED'):
            # People try to ask a new checkin question.
            if self._params is not None and self._params[0] == 'checkin':
                _handle_checkin(self._thread_say, self._event, self._logger, self._params[1:])
            # People are trying to answer checkin question.
            else:
                #_process_thread_info(self._thread_say, self._event, self._logger, self._params, self._thread_info)
                # TODO: we should send the message to some database to store.
                self._logger.error('CHECKIN CAPTURE NOT IMPLEMENTED!!')
                self._thread_say("Thanks for telling us the answers of your checkin questions! I have saved it for "
                                 "future reference. Hope you enjoyed the checkin question. Please start to discuss "
                                 "your agenda.")
                self.state = 'IN_PROGRESS'
        elif self.state == 'IN_PROGRESS':
            # TODO: should capture it as meeting note
            self._logger.error('NOTE CAPTURE NOT IMPLEMENTED!!')
            self._thread_say("Have captured it as meeting note!")



def _handle_ticket(say, event, logger, params, ticket_type):
    logger.info(f'Okay, got your event: {event}. message: {params}')
    if params is None:
        say(f'I realized that you tried to file a {ticket_type} without title. '
            f'Do you want to try again with `@Flow {ticket_type} <title>`?')
        return

    # We need to create a ticket in the bug ticket.
    try:
        title = ' '.join(params)
        response = get_notion_client_singleton().create_page(
            FLOW_BUG_FEATURE_DB_ID,
            title=title,
            properties={
                'Ticket Type': {
                    'select': {
                        'name': ticket_type
                    }
                },
                'Tags': {
                    'multi_select': [{
                        'name': 'Backlog'
                    }]
                }
            },
            children=None)
    except Exception as e:
        logger.error(f'Found an error when creating Notion page: {e}')
        get_web_client_singleton().chat_postMessage(
            channel=event['channel'],
            thread_ts=event['event_ts'],
            text=
            "Hi, we cannot file a ticket for you now. Please text DROdio @ +1.202.250.3846"
        )
        return

    # Insert a new thread to the thread db.
    thread_db = get_thread_db_singleton()
    title = ' '.join(params)
    thread_info = {
        'type': ticket_type,
        'thread_ts': event['event_ts'],
        'channel': event['channel'],
        'title': title,
        'messages': [],
        'notion_page': response
    }
    logger.error(f'Thread info: {thread_info}')
    thread_db.insert(thread_info)

    get_web_client_singleton().chat_postMessage(
        channel=event['channel'],
        thread_ts=event['event_ts'],
        text=f"Thanks the heads up! I've notified the Flow team and file a <{response['url']}|ticket>.\n"
             "You can add more details to the ticket by replying in this thread. Just @mention `@flow` when you respond"
             "at the beginning of your replies, otherwise I won't get them."
        # You could also use a blocks[] array to send richer content
    )
    logger.warning(f"A new ticket has been filed at {response['url']}")


def _handle_bug(say, event, logger, params):
    _handle_ticket(say, event, logger, params, ticket_type='bug')


def _handle_feature(say, event, logger, params):
    _handle_ticket(say, event, logger, params, ticket_type='feature')


def _handle_checkin(say, event, logger, params):
    question_file_path = '~/projects/smartcontext/flow/slack/checkin_questions.txt'
    question_type = ''
    if params is not None and len(params) >= 1:
        if params[0] == 'quick':
            question_file_path = '~/projects/smartcontext/flow/slack/quick_checkin_questions.txt'
            question_type = 'quick '
        else:
            say("I don't understand what you said. I only support quick questions now. Please type "
                "`@Flow checkin quick` to see quick questions and `@Flow checkin` for normal questions."
                )
            return

    checkin_questions = load_checkin_questions(question_file_path)
    picked_question = random.choice(checkin_questions)
    say(f"Well hello there! Here's a {question_type} check-in question to help you get into flow in your next meeting:"
        f"\n===================\n*{picked_question}*\n===================\n_Keep the check-in to less than "
        "10% of the overall meeting length!_")


CMD_HANDLERS = {
    'checkin': _handle_checkin,
    # Refactor the bug and feature to be class like MeetingHandler.
    'bug': _handle_bug,
    'feature': _handle_feature,
    'meeting': MeetingHandler,
}


def run_handler(handler, *args, **kwargs):
    if inspect.isclass(handler) and issubclass(handler, BaseHandler):
        handler_object = handler(*args, **kwargs)
        handler_object.handle()
    else:
        handler(*args, **kwargs)