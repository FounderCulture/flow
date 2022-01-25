from smartcontext.flow.constant import FLOW_BUG_FEATURE_DB_ID
from smartcontext.flow.slack.handler.base import BaseHandler
from smartcontext.flow.slack.singleton import get_notion_client_singleton, get_app_singleton, get_web_client_singleton
from smartcontext.flow.util.s3_util import upload_slack_file_to_s3


class TicketHandler(BaseHandler):
    TICKET_TYPE = None

    def _init_thread_info(self):
        super()._init_thread_info()
        self._thread_info.update({'type': 'ticket', 'state': 'NOT_STARTED'})

    def _create_ticket(self):
        if self._params is None:
            self._say(
                f'I realized that you tried to file a {self.TICKET_TYPE} without title. '
                f'Do you want to try again with `@Flow {self.TICKET_TYPE} <title>`?'
            )
            return

        # We need to create a ticket in the bug ticket.
        try:
            title = ' '.join(self._params)
            response = get_notion_client_singleton().create_page(
                FLOW_BUG_FEATURE_DB_ID,
                title=title,
                properties={
                    'Ticket Type': {
                        'select': {
                            'name': self.TICKET_TYPE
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
            self._logger.error(
                f'Found an error when creating Notion page: {e}')
            self._thread_say(
                "Hi, we cannot file a ticket for you now. Please text DROdio @ +1.202.250.3846"
            )
            return

        self._thread_info = {
            'type': self.TICKET_TYPE,
            'thread_ts': self._event['event_ts'],
            'channel': self._event['channel'],
            'title': title,
            'messages': [],
            'notion_page': response
        }

        self._thread_say(
            f"Thanks the heads up! I've notified the Flow team and file a <{response['url']}|ticket>.\n"
            "You can add more details to the ticket by replying in this thread. Just @mention `@flow` when you respond"
            "at the beginning of your replies, otherwise I won't get them."
            # You could also use a blocks[] array to send richer content
        )
        self._logger.warning(
            f"A new ticket has been filed at {response['url']}")

    def _post_update(self):
        notion_page_id = self._thread_info['notion_page']['id']
        thread_messages = self._thread_info['messages']
        data = {
            'children': [
                {
                    'object': 'block',
                    'type': 'heading_1',
                    'heading_1': {
                        'text': [{
                            'type': 'text',
                            'text': {
                                'content':
                                f'User Message {len(thread_messages) + 1}'
                            }
                        }]
                    }
                },
                {
                    'object': 'block',
                    'type': 'paragraph',
                    'paragraph': {
                        'text': [{
                            'type': 'text',
                            'text': {
                                # TODO(jcw): change to preserve the format.
                                'content': self._event['text']
                            }
                        }]
                    }
                }
            ]
        }
        message_url = get_web_client_singleton().chat_getPermalink(
            channel=self._event['channel'], message_ts=self._event['ts'])

        self._logger.error(f'message_url: {message_url}')

        data['children'].append({
            'object': 'block',
            'type': 'paragraph',
            'paragraph': {
                'text': [
                    {
                        'type': 'text',
                        'text': {
                            'content':
                            'slack link',
                            'link': {
                                'url': message_url['permalink'],
                            },
                        },
                    },
                ],
            },
        })

        # If there are attachments, we will also append them
        if 'files' in self._event:
            for file in self._event['files']:
                s3_info, s3_url = upload_slack_file_to_s3(file, self._logger)
                self._logger.error(f's3 info: {s3_url}')
                data['children'].append({
                    'object': 'block',
                    'type': 'image',
                    'image': {
                        'type': 'external',
                        'external': {
                            'url': s3_url,
                        }
                    }
                })

        get_notion_client_singleton().append_block_children(
            notion_page_id, data)
        self._thread_say(
            f"Thanks for adding the details, I have forwarded the message to the ticket. "
            "You could still @ me and add more details in this thread.")

        self._thread_info['messages'].append([self._event, self._params])

    def handle(self):
        self._logger.info(
            f'Okay, got your event: {self._event}. message: {self._params}')
        if self.state == 'NOT_STARTED':
            self._create_ticket()
            self.state = 'TICKET_CREATED'
        elif self.state == 'TICKET_CREATED':
            self._post_update()
            self._logger.info('Finished post an update')

        self._save_thread_info()


class BugHandler(TicketHandler):
    TICKET_TYPE = 'bug'


class FeatureHandler(TicketHandler):
    TICKET_TYPE = 'feature'
