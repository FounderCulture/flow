import boto3
import logging
import os
import re
import requests
from datetime import date, datetime
from pathlib import Path

# Use the package we installed
import random
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler
from slack_sdk import WebClient

from tinydb import TinyDB, Query

import sys

sys.path.insert(0, os.path.expanduser('~/projects/'))

from smartcontext.flow.notion.client import NotionClient, get_database_id_from_url

FLOW_BUG_FEATURE_DB_ID = 'd0641a3ba3fe4743839782d87df84899'

app = App(token=os.environ["SLACK_BOT_TOKEN"])
client = WebClient(token=os.environ.get("SLACK_BOT_TOKEN"))

_SINGLETONS = {}


def get_app_id():
    return os.environ['SLACK_BOT_TOKEN'] + '|' + os.environ['SLACK_APP_TOKEN']


def get_app_config_dir():
    base = os.path.expanduser('~/projects/smartcontext/app_config/')
    app_config_dir = os.path.join(base, get_app_id())
    Path(app_config_dir).mkdir(parents=True, exist_ok=True)
    return app_config_dir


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


# This will match any message that contains 👋
@app.message(":wave:")
def say_hello(message, say):
    user = message['user']
    say(f"Hey there, <@{user}>!")


@app.command("/hello-socket-mode")
def hello_command(ack, body):
    user_id = body["user_id"]
    ack(f"Hi, <@{user_id}>!")


def _load_checkin_questions(
        file_path='~/projects/smartcontext/flow/slack/checkin_questions.txt'):
    checkin_questions_file = os.path.expanduser(file_path)
    with open(checkin_questions_file, 'r') as fid:
        checkin_questions = [line.strip() for line in fid]

    # Please create a notion meeting template document.
    return checkin_questions


def _help_message():
    return f''' *Here’s how I can help you get into Flow today:*

*Connect more deeply with your team:*
===================    
- `@Flow checkin` I'll share a check-in question.

- `@Flow quick-checkin` I'll share _quick_ check-in question _(great for shorter meetings)_.

*Help you get ready for meetings:*
===================
- `@Flow meeting [URL]` Do this _just once_ to define the Notion database page where you want me to create new meeting notes for you. 

- Then just type `@Flow meeting` to have me create a new Notion meeting note each time you need one.

*Get support:*
===================    
- `@Flow bug [short descriptive title]` Let me know if you find a bug and I’ll notify the team.

- `@Flow feature [short descriptive title]` Want me to make me even better? Share a feature request with me and I’ll pass it over to the team.

- `@Flow help` I’ll share this help message with you again.

- _If you need any more help, or have ideas, text DROdio @ +1.202.250.3846_
'''


def get_part_of_day(h):
    return ("morning" if 5 <= h <= 11 else "afternoon"
            if 12 <= h <= 17 else "evening" if 18 <= h <= 22 else "night")


def _handle_meeting(say, event, logger, params):
    today = date.today()
    date_str = today.strftime("%B-%d-%Y Sync")
    time_range_str = get_part_of_day(datetime.now().hour)
    title = f'{date_str} {time_range_str} Sync'

    notion_meta = get_notion_meta_db_singleton()
    NotionQuery = Query()
    notion_db_id = notion_meta.search(NotionQuery.type == 'db_id')
    if not notion_db_id:
        say('I have not found any Notion DB. Do you want to configure one?'
            'If so, please use `database <url>` to update database url.')
        return
    else:
        notion_db_id = notion_db_id[0]['id']

    try:

        response = get_notion_client_singleton().create_page(notion_db_id,
                                                             title=title,
                                                             properties=None,
                                                             children=None)
        notion_url = response['url']
        checkin_questions = _load_checkin_questions()
        picked_question = random.choice(checkin_questions)
        say(f""":butterfly: Hi there! Let's get you into flow for your upcoming meeting:
===================
- Horray! I created this Notion meeting note for you: {notion_url}
- You can start your meeting with this check-in question: *{picked_question}*
===================
_If you need any more help, or have ideas, text DROdio @ +1.202.250.3846_
        """)
    except Exception as e:
        logger.error(f'Found an error when creating Notion page: {e}')
        say(f'Hi, we cannot create notion page. Mostly likely you have not shared your meeting databse with the notion'
            ' app yet. You could follow instruction here: '
            'https://www.notion.so/How-to-set-up-the-FlowBot-to-a-new-slack-workspace-3b1e9565c20c4bccaca4a5d7c87edada#02f43f6c54c545a597d6cd1c3f13a693'
            )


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
        client.chat_postMessage(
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
        'id': event['event_ts'],
        'channel': event['channel'],
        'title': title,
        'messages': [],
        'notion_page': response
    }
    logger.error(f'Thread info: {thread_info}')
    thread_db.insert(thread_info)

    client.chat_postMessage(
        channel=event['channel'],
        thread_ts=event['event_ts'],
        text=
        "Thanks the heads up! I've notified the Flow team.\n"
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
                "`@Flow checkin quick` to see quick questions and `@Flow checkin` for normal questions.")
            return

    checkin_questions = _load_checkin_questions(question_file_path)
    picked_question = random.choice(checkin_questions)
    say(f"Well hello there! Here's a {question_type} check-in question to help you get into flow in your next meeting:"
        f"\n===================\n*{picked_question}*\n===================\n_Keep the check-in to less than "
        "10% of the overall meeting length!_")


def _handle_database(say, event, logger, params):
    notion_db_id = get_database_id_from_url(params[0])
    notion_meta = get_notion_meta_db_singleton()
    NotionQuery = Query()
    db_update_result = notion_meta.upsert({
        'type': 'db_id',
        'id': notion_db_id
    }, NotionQuery.type == 'db_id')
    logger.error(f'DB update results: {db_update_result}')
    say(f'Woot! I have successfully updated the Meeting Database page ID to be {notion_db_id}'
        )


CMD_HANDLERS = {
    'checkin': _handle_checkin,
    'meeting': _handle_meeting,
    'bug': _handle_bug,
    'feature': _handle_feature,
    'database': _handle_database,
}

import logging
import boto3
from botocore.exceptions import ClientError


def create_presigned_url(bucket_name, object_name, expiration=3600):
    """Generate a presigned URL to share an S3 object

    :param bucket_name: string
    :param object_name: string
    :param expiration: Time in seconds for the presigned URL to remain valid
    :return: Presigned URL as string. If error, returns None.
    """

    # Generate a presigned URL for the S3 object
    s3_client = boto3.client('s3')
    try:
        response = s3_client.generate_presigned_url('get_object',
                                                    Params={
                                                        'Bucket': bucket_name,
                                                        'Key': object_name
                                                    },
                                                    ExpiresIn=expiration)
    except ClientError as e:
        logging.error(e)
        return None

    # The response contains the presigned URL
    return response


def _upload_slack_file_to_s3(file, logger, bucket='flowbot'):
    import requests
    responses = requests.get(
        file['url_private_download'],
        headers={'Authorization': 'Bearer %s' % os.environ['SLACK_BOT_TOKEN']})
    object_key = str(hash(file['id'])) + '.png'
    object_name_to_upload = os.path.join('/tmp/', object_key)
    with open(object_name_to_upload, "wb") as f:
        f.write(responses.content)

    s3_client = boto3.client('s3')
    presigned_url_response = s3_client.generate_presigned_post(Bucket=bucket,
                                                               Key=object_key,
                                                               ExpiresIn=3600)

    # Upload file to S3 using presigned URL
    files = {'file': open(object_name_to_upload, 'rb')}
    r = requests.post(presigned_url_response['url'],
                      data=presigned_url_response['fields'],
                      files=files)
    logger.warning(
        f"Upload slack file to {presigned_url_response}. Response: {r}")

    location = s3_client.get_bucket_location(
        Bucket=bucket)['LocationConstraint']
    url = "https://s3-%s.amazonaws.com/%s/%s" % (location, bucket, object_key)
    return presigned_url_response, url


def _process_thread_info(say, event, logger, params, thread_info):
    notion_page_id = thread_info['notion_page']['id']
    thread_messages = thread_info['messages']
    data = {
        'children': [{
            'object': 'block',
            'type': 'heading_1',
            'heading_1': {
                'text': [{
                    'type': 'text',
                    'text': {
                        'content': f'User Message {len(thread_messages) + 1}'
                    }
                }]
            }
        }, {
            'object': 'block',
            'type': 'paragraph',
            'paragraph': {
                'text': [{
                    'type': 'text',
                    'text': {
                        'content': ' '.join(params)
                    }
                }]
            }
        }]
    }

    # If there are attachments, we will also append them
    if 'files' in event:
        for file in event['files']:
            s3_info, s3_url = _upload_slack_file_to_s3(file, logger)
            logger.error(f's3 info: {s3_url}')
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

    get_notion_client_singleton().append_block_children(notion_page_id, data)
    client.chat_postMessage(
        channel=thread_info['channel'],
        thread_ts=thread_info['id'],
        text=
        "Thanks for adding the details, I have forwarded the message to the ticket. "
        "You could still @ me and add more details in this thread.")

    thread_info['messages'].append([event, params])
    return thread_info


def _handle_thread(say, event, logger, params):
    logger.warning(f'Handle thread event: {event}. params: {params}')
    thread_db = get_thread_db_singleton()
    ThreadQuery = Query()
    thread_info = thread_db.search((ThreadQuery.id == event['thread_ts'])
                                   & (ThreadQuery.channel == event['channel']))
    if not thread_info:
        logger.error(f'Cannot find thread in the thread DB for event {event}')
        say('I cannot understand you. Would you mind start a new thread and @ mention me again?'
            )
        return
    else:
        thread_info = thread_info[0]

    thread_info = _process_thread_info(say, event, logger, params, thread_info)
    db_update_result = thread_db.upsert(
        thread_info, (ThreadQuery.id == event['thread_ts'])
        & (ThreadQuery.channel == event['channel']))
    logger.error(f'Thread DB update results: {db_update_result}')


def _is_thread_reply(event):
    return 'thread_ts' in event


@app.event("app_mention")
def event_test(say, event, logger):
    message_text = event['text']
    message_text = re.sub(r'<@U[A-Za-z0-9]+>', '', message_text)
    message_text = message_text.lower().strip()
    if message_text == '' or message_text == 'help':
        say(_help_message())
        return
    message_tokens = message_text.split()

    # If it is in a thread, it must be the context of bug or feature request.
    if _is_thread_reply(event):
        _handle_thread(say, event, logger, message_tokens)
    else:
        cmd = message_tokens[0]
        params = message_tokens[1:] if len(message_tokens) > 1 else None
        if cmd in CMD_HANDLERS:
            CMD_HANDLERS[cmd](say, event, logger, params)
        else:
            say('Sorry, I cannot understand you. Here is my help message.')
            say(_help_message())


@app.event("app_home_opened")
def update_home_tab(client, event, logger):
    try:
        logger.error(f'event: {event}')
        # views.publish is the method that your app uses to push a view to the Home tab
        client.views_publish(
            # the user that opened your app's app home
            user_id=event["user"],
            # the view object that appears in the app home
            view={
                "type":
                "home",
                "callback_id":
                "home_view",

                # body of the view
                "blocks": [{
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": "*Welcome to your _App's Home_* :tada:"
                    }
                }, {
                    "type": "divider"
                }, {
                    "type": "section",
                    "text": {
                        "type":
                        "mrkdwn",
                        "text":
                        "This button won't do much for now but you can set up a listener for it using the `actions()` method and passing its unique `action_id`. See an example in the `examples` folder within your Bolt app."
                    }
                }, {
                    "type":
                    "actions",
                    "elements": [{
                        "type": "button",
                        "text": {
                            "type": "plain_text",
                            "text": "Click me!"
                        }
                    }]
                }]
            })

    except Exception as e:
        logger.error(f"Error publishing home tab: {e}")


# Add functionality here
# @app.event("app_home_opened") etc

# Start your app
if __name__ == "__main__":
    SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"]).start()
