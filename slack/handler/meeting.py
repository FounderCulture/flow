import logging
import os
import random
import re
from datetime import date, datetime
from smartcontext.flow.notion.client import get_database_id_from_url
from smartcontext.flow.slack.handler.base import BaseHandler, NotionBaseHandler
from smartcontext.flow.slack.singleton import get_notion_meta_db_singleton, get_notion_client_singleton, \
    get_web_client_singleton, get_checkin_questions_db_singleton
from smartcontext.flow.util.checkin_util import load_checkin_questions
from smartcontext.flow.util.s3_util import upload_slack_file_to_s3
from tinydb import Query


def get_part_of_day(h):
    return ("morning" if 5 <= h <= 11 else "afternoon"
            if 12 <= h <= 17 else "evening" if 18 <= h <= 22 else "night")


class MeetingHandler(NotionBaseHandler):
    def _init_thread_info(self):
        super()._init_thread_info()
        self._thread_info.update({'type': 'meeting', 'state': 'NOT_STARTED'})

    def _is_database_update_cmd(self):
        """Checks if it is a database update command."""
        return self._params is not None and len(
            self._params) == 1 and self._params[0].startswith('http')

    def _handle_database(self):
        url = self._params[0].strip('<>')
        if url.startswith('http') is False:
            raise ValueError(
                f'Unexpected parameter for meeting command: {self._params}')

        notion_db_id = get_database_id_from_url(url)
        notion_meta = get_notion_meta_db_singleton()
        NotionQuery = Query()
        db_update_result = notion_meta.upsert(
            {
                'type': 'db_id',
                'id': notion_db_id
            }, NotionQuery.type == 'db_id')
        self._logger.error(f'DB update results: {db_update_result}')
        self._thread_say(
            f'Woot! I have successfully updated the Meeting Database page ID to be {notion_db_id}'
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
                self._notion_db_id,
                title=title,
                properties=None,
                children=None)
            notion_url = response['url']

            say_event = self._say(
                f""":butterfly: Hi there! Let's get you into flow for your upcoming meeting:
    ===================
    - Horray! I created this Notion meeting note for you: <{notion_url}|{title}>
    ===================
    _If you need any more help, or have ideas, text DROdio @ +1.202.250.3846_
            """)
        except Exception as e:
            self._logger.error(
                f'Found an error when creating Notion page: {e}')
            self._say(
                f"""Hi, we cannot create notion page in notion DB https://www.notion.so/{self._notion_db_id}.
  - First, please check if it is a database page (not a normal page). We will append a new page to that database.
      If you want to update it, please run `Flow meeting <URL>` to update the database.
  - Second, if it is a database page, check if you have shared your meeting database with the notion app.
You could follow instruction <https://www.notion.so/How-to-set-up-the-FlowBot-to-a-new-slack-workspace-3b1e9565c20c4bccaca4a5d7c87edada#02f43f6c54c545a597d6cd1c3f13a693|here>.
""")
            return False

        self._thread_info.update({
            'thread_ts': say_event['ts'],
            'channel': self._event['channel'],
            'title': title,
            'messages': [],
            'notion_page': response,
            'state': 'THREAD_CREATED'
        })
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

    def _post_update(self):
        notion_page_id = self._thread_info['notion_page']['id']
        thread_messages = self._thread_info['messages']
        logging.error(f'event: {self._event}')

        message_url = get_web_client_singleton().chat_getPermalink(
            channel=self._event['channel'], message_ts=self._event['ts'])
        permalink = message_url.get('permalink')
        # Strip the flow mention ID.
        message = re.sub(f"<@{self._event['parent_user_id']}>", '',
                         self._event['text'])
        data = {
            'children': [{
                'object': 'block',
                'type': 'paragraph',
                'paragraph': {
                    'text': [{
                        'type': 'text',
                        'text': {
                            'content': f"[{len(thread_messages) + 1}] ",
                            'link': {
                                'url': permalink,
                            },
                        }
                    }, {
                        'type': 'text',
                        'text': {
                            'content': message
                        }
                    }],
                }
            }]
        }

        # If there are attachments, we will also append them
        if 'files' in self._event:
            for file in self._event['files']:
                s3_info, s3_url = upload_slack_file_to_s3(file, self._logger)
                self._logger.error(f's3 info: {s3_url}')
                _, file_extension = os.path.splitext(
                    file['url_private_download'])
                if file_extension in ('.mp4', '.webm'):
                    data['children'].append({
                        'object': 'block',
                        'type': 'video',
                        'video': {
                            'type': 'external',
                            'external': {
                                'url': s3_url
                            }
                        }
                    })
                elif file_extension in ('.jpg', '.jpeg', '.png'):
                    data['children'].append({
                        'object': 'block',
                        'type': 'image',
                        'image': {
                            'type': 'external',
                            'external': {
                                'url': s3_url
                            }
                        }
                    })
                else:
                    data['children'].append({
                        'object': 'block',
                        'type': 'paragraph',
                        'paragraph': {
                            'text': [{
                                'type': 'text',
                                'text': {
                                    'content': 'file',
                                    'link': {
                                        'url': s3_url,
                                    },
                                }
                            }],
                        }
                    })

        get_notion_client_singleton().append_block_children(
            notion_page_id, data)
        # self._thread_say(
        #     f"Thanks for adding the details, I have forwarded the message to the ticket. "
        #     "You could still @ me and add more details in this thread.")

        self._thread_info['messages'].append([self._event, self._params])
        self._save_thread_info(self._thread_info)

    def handle(self):
        if self.state == 'NOT_STARTED':
            # Update database is possible only for the channel command (not within thread).
            if self._is_database_update_cmd():
                return self._handle_database()
            return self._create_meeting_note() and self._post_checkin_question(
            )
        elif self.state in ('THREAD_CREATED', 'CHECKIN_QUESTION_ASKED'):
            # People try to ask a new checkin question.
            if self._params is not None and self._params[0] == 'checkin':
                _handle_checkin(self._thread_say, self._event, self._logger,
                                self._params[1:])
            # People are trying to answer checkin question.
            else:
                # _process_thread_info(self._thread_say, self._event, self._logger, self._params, self._thread_info)
                # TODO: we should send the message to some database to store.
                self._logger.error('CHECKIN CAPTURE NOT IMPLEMENTED!!')
                self._post_update()
                self._thread_say(
                    "Thanks for telling us the answers of your checkin questions! I have saved it for "
                    "future reference. Hope you enjoyed the checkin question. Please start to discuss "
                    "your agenda.")
                self._thread_react('flow')
                self.state = 'IN_PROGRESS'
        elif self.state == 'IN_PROGRESS':
            # TODO: should capture it as meeting note
            self._logger.error('NOTE CAPTURE NOT IMPLEMENTED!!')
            # self._thread_say("Have captured it as meeting note!")
            self._post_update()
            self._thread_react('flow')


def _handle_checkin(say, event, logger, params):
    question_type = 'normal'
    CheckinQuery = Query()
    checkin_questions_db = get_checkin_questions_db_singleton()

    help_message = """
    - `@Flow checkin` for normal questions.
    - `@Flow checkin quick` to see quick questions.
    - `@Flow checkin add <question>` to add a normal question
    - `@Flow checkin add_quick <question>` to add a quick question
    - `@Flow checkin remove <question or ID>` to remove a question from database.
    - `@Flow checkin ls` to list all questions in the database. It will print many rows. Each row has the following
         format.
         `[19] {'question_type': 'normal', 'question': 'how do you pronounce "gif"?'}`
         The integer in the bracket is the ID. The remaining contents are the question type and question itself.
    - `@Flow checkin ls start,end` to list all questions whose IDs are in range of [start, end), where
        start, end are two integers.
    - `@Flow checkin reset` to drop all custom questions and use default checkin questions.
    - `@Flow checkin help` to print this help message.
"""

    def _reset_database():
        preset_checkin_questions = load_checkin_questions(
            '~/projects/smartcontext/flow/slack/checkin_questions.txt')
        preset_quick_checkin_questions = load_checkin_questions(
            '~/projects/smartcontext/flow/slack/quick_checkin_questions.txt'
        )
        all_checkin_questions_record = []
        checkin_questions_db.drop_tables()
        for q in preset_checkin_questions:
            all_checkin_questions_record.append({
                'question_type': 'normal',
                'question': q.lower()
            })
        for q in preset_quick_checkin_questions:
            all_checkin_questions_record.append({
                'question_type': 'quick',
                'question': q.lower()
            })
        db_results = checkin_questions_db.insert_multiple(
            all_checkin_questions_record)
        say(f'I have deleted all old questions and inserted [{len(db_results)}] questions from default lists.'
            )

    if params is not None and len(params) >= 1:
        question = ' '.join(params[1:])
        sub_cmd = params[0]

        if sub_cmd in ('add', 'add_quick', 'remove', 'ls', 'reset', 'help'):
            if sub_cmd == 'help':
                say(help_message)
            if sub_cmd == 'reset':
                _reset_database()

            if sub_cmd == 'add':
                db_results = checkin_questions_db.upsert(
                    {
                        'question': question,
                        'question_type': 'normal'
                    }, CheckinQuery.quesion == question)
                say(f'Checkin question `{question}` has been added! Doc ID: {db_results}')
            elif sub_cmd == 'add_quick':
                db_results = checkin_questions_db.upsert(
                    {
                        'question': question,
                        'question_type': 'quick'
                    }, CheckinQuery.quesion == question)
                say(f'Quick checkin question `{question}` has been added! Doc ID: {db_results}')
            elif sub_cmd == 'remove':
                # Try to remove a specific doc ID.
                if len(params) > 1 and params[1].isdigit():
                    db_results = checkin_questions_db.remove(doc_ids=[int(params[1])])
                else:
                    db_results = checkin_questions_db.remove(
                        CheckinQuery.question == question)
                if len(db_results) == 0:
                    say(f'Cannot find exact match of the question `{question}` to remove')
                else:
                    say(f"Checkin question has been deleted! Removed doc IDs: {db_results}"
                        )
            elif sub_cmd == 'ls':
                db_result = checkin_questions_db.all()
                if len(params) > 1:
                    if params[1].isdigit():
                        start = int(params[1])
                        end = start + 1
                    elif ',' in params[1]:
                        tokens = params[1].split(',')
                        start = int(tokens[0])
                        end = int(tokens[1])
                    else:
                        say(f'Unsupported parameter for `@Flcw checkin ls')

                    db_result = [d for d in db_result if d.doc_id >= start and d.doc_id < end]
                result = '\n'.join([f'[{q.doc_id}] {str(q)}' for q in db_result])
                say(f'Checkin questions\n {result}')
            return
        elif sub_cmd == 'quick':
            question_type = 'quick'
        else:
            say(f"I don't understand what you said. I only support quick questions now. My help message {help_message}"
                )
            return

    checkin_questions_result = checkin_questions_db.search(
        CheckinQuery.question_type == question_type)
    checkin_questions = []
    if checkin_questions_result:
        checkin_questions = [q['question'] for q in checkin_questions_result]
    if len(checkin_questions) == 0:
        _reset_database()
        _handle_checkin(say, event, logger, params)

    preset_checkin_questions = []
    picked_question = random.choice(checkin_questions +
                                    preset_checkin_questions)
    say(f"Well hello there! Here's a {question_type} check-in question to help you get into flow in your next meeting:"
        f"\n===================\n*{picked_question}*\n===================\n_Keep the check-in to less than "
        "10% of the overall meeting length!_")


class CheckinHandler(BaseHandler):
    def _init_thread_info(self):
        super()._init_thread_info()
        self._thread_info.update({'type': 'checkin', 'state': 'CHANNEL'})

    def handle(self):
        if len(self._params) < 1:
            params = None
        else:
            params = self._params[1:]
        if self.state == 'CHANNEL':
            _handle_checkin(self._say, self._event, self._logger, params)
            self.state = 'THREAD'
        elif self.state == 'THREAD':
            _handle_checkin(self._thread_say, self._event, self._logger,
                            params)

        self._save_thread_info()
