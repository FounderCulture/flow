import logging
import os
import random
import re
from datetime import date, datetime
from smartcontext.flow.notion.client import get_database_id_from_url
from smartcontext.flow.slack.handler.checkin import CheckinHandler
from smartcontext.flow.slack.handler.base import NotionBaseHandler
from smartcontext.flow.slack.singleton import get_notion_meta_db_singleton, get_notion_client_singleton, \
    get_web_client_singleton
from smartcontext.flow.util.s3_util import upload_slack_file_to_s3
from tinydb import Query


def get_part_of_day(h):
    return ("morning" if 5 <= h <= 11 else "afternoon"
    if 12 <= h <= 17 else "evening" if 18 <= h <= 22 else "night")


class MeetingHandler(NotionBaseHandler):
    CMD = 'meeting'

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
            say_event = self._say(f""":thread: *[Meeting Note]*
Hooray! I created this Notion meeting note for you: <{notion_url}|{title}>. Please reply in this thread to add meeting notes."""
                                  )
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

        self._thread_react('flow')

        self._thread_info.update({
            'thread_ts': say_event['ts'],
            'channel': self._event['channel'],
            'title': title,
            'messages': [],
            'notion_page': response,
            'state': 'IN_PROGRESS'
        })
        self._save_thread_info(self._thread_info)
        self._thread_say("Please add your meeting notes below. :point_down:")

        return True

    def _post_checkin_question(self):
        handler = CheckinHandler(self._say, self._event, self._logger,
                                 params=[])
        handler.handle()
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
                self._handle_database()

            self._say(
                "Hi there! Let's get you into flow for your upcoming meeting. I will create one thread for"
                " each part of the meeting. Please follow the help message in each thread.\n"
                "_If you need any more help, or have ideas, text DROdio @ +1.202.250.3846_")
            self._post_checkin_question()
            self._create_meeting_note()
        elif self.state == 'IN_PROGRESS':
            # TODO: should capture it as meeting note
            self._logger.error('NOTE CAPTURE NOT IMPLEMENTED!!')
            self._post_update()
            self._thread_react('flow')
        else:
            self._say(
                f'Flow is in inconsistent state {self.state}. Please rerun the command in a new channel message.'
            )
