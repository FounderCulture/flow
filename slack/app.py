import os
import re
from datetime import date, datetime

# Use the package we installed
import random
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

from tinydb import TinyDB, Query

import sys

sys.path.insert(0, os.path.expanduser('~/projects/'))

from smartcontext.flow.notion.client import NotionClient, get_database_id_from_url

app = App(token=os.environ["SLACK_BOT_TOKEN"])

_SINGLETONS = {}


def get_app_id():
    return os.environ['SLACK_BOT_TOKEN'] + '|' + os.environ['SLACK_APP_TOKEN']


def get_app_config_dir():
    base = os.path.expanduser('~/projects/smartcontext/app_config/')
    app_config_dir = os.path.join(base, get_app_id())
    from pathlib import Path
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


def get_notion_meta_singleton():
    return _get_singleton(
        'NOTION_META_DB',
        lambda: TinyDB(os.path.join(get_app_config_dir(), 'notion_meta.json')))


# This will match any message that contains 👋
@app.message(":wave:")
def say_hello(message, say):
    user = message['user']
    say(f"Hey there, <@{user}>!")


@app.command("/hello-socket-mode")
def hello_command(ack, body):
    user_id = body["user_id"]
    ack(f"Hi, <@{user_id}>!")


def _load_checkin_questions():
    checkin_questions_file = os.path.expanduser(
        '~/projects/smartcontext/flow/slack/checkin_questions.txt')
    with open(checkin_questions_file, 'r') as fid:
        checkin_questions = [line.strip() for line in fid]

    # Please create a notion meeting template document.
    return checkin_questions


def _help_message():
    return f'''I understand the following commands:
===================    
`@Flow checkin` I'll share a random check-in question.

`@Flow meeting` I'll create a new meeting note in Notion

`@Flow database <URL>` I'll update the meeting note database URL.
  
`@Flow help` I'll share this help message with you again!
===================
_If you need any more help, or have ideas, text DROdio @ +1.202.250.3846_
'''


def get_part_of_day(h):
    return ("morning" if 5 <= h <= 11 else "afternoon"
            if 12 <= h <= 17 else "evening" if 18 <= h <= 22 else "night")


def _handle_meeting(say, event, logger, params):
    today = date.today()
    date_str = today.strftime("%B-%d-%Y Sync")
    time_range_str = get_part_of_day(datetime.now().hour)
    title = f'{date_str} {time_range_str} Sync'

    notion_meta = get_notion_meta_singleton()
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
        say(f"""Hi there! Let's get you into flow for your upcoming meeting:
            ===================
            - Horray! I have created a Notion meeting note for you: {notion_url}
            - Please start your meeting with this check-in question: {picked_question}
            ===================
            _If you need any more help, or have ideas, text DROdio @ +1.202.250.3846_
        """)
    except Exception as e:
        logger.error(f'Found an error when creating Notion page: {e}')
        say(f'Hi, we cannot create notion page. Mostly likely you have not shared your meeting databse with the notion'
            ' app yet. You could follow instruction here: '
            'https://www.notion.so/How-to-set-up-the-FlowBot-to-a-new-slack-workspace-3b1e9565c20c4bccaca4a5d7c87edada#02f43f6c54c545a597d6cd1c3f13a693'
            )


@app.event("app_mention")
def event_test(say, event, logger):
    message_text = event['text']
    message_text = re.sub(r'<@U[A-Za-z0-9]+>', '', message_text)
    message_text = message_text.lower().strip()
    if message_text == '' or message_text == 'help':
        say(_help_message())
        return
    message_tokens = message_text.split()
    cmd = message_tokens[0]
    params = message_tokens[1:] if len(message_tokens) > 1 else None

    if cmd == 'checkin':
        checkin_questions = _load_checkin_questions()
        picked_question = random.choice(checkin_questions)
        say(f"Well hello there! Here's a check-in question to help you get into flow in your next meeting:\n===================\n{picked_question}\n===================\n_Keep the check-in to less than 10% of the overall meeting length!_")
    elif cmd == 'meeting':
        _handle_meeting(say, event, logger, params)
    elif cmd == 'database':
        notion_db_id = get_database_id_from_url(params[0])
        notion_meta = get_notion_meta_singleton()
        NotionQuery = Query()
        db_update_result = notion_meta.upsert(
            {
                'type': 'db_id',
                'id': notion_db_id
            }, NotionQuery.type == 'db_id')
        logger.error(f'DB update results: {db_update_result}')
        say(f'Woot! I have successfully updated the database ID to be {notion_db_id}'
            )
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
