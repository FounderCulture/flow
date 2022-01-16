import os
import re
from datetime import date, datetime

# Use the package we installed
import random
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

import sys

sys.path.insert(0, os.path.expanduser('~/projects/'))

from smartcontext.flow.notion.client import NotionClient

# Initializes your app with your bot token and signing secret
# app = App(
#     token=os.environ.get("SLACK_BOT_TOKEN"),
#     signing_secret=os.environ.get("SLACK_SIGNING_SECRET")
# )

# Install the Slack app and get xoxb- token in advance

app = App(token=os.environ["SLACK_BOT_TOKEN"])

notion_client = NotionClient(api_key=os.environ['NOTION_API_KEY'])


# This will match any message that contains 👋
@app.message(":wave:")
def say_hello(message, say):
    user = message['user']
    say(f"Hi there, <@{user}>!")


@app.command("/hello-socket-mode")
def hello_command(ack, body):
    user_id = body["user_id"]
    ack(f"Hi, <@{user_id}>!")


def _load_checkin_questions():
    checkin_questions_file = os.path.expanduser('~/projects/smartcontext/flow/slack/checkin_questions.txt')
    with open(checkin_questions_file, 'r') as fid:
        checkin_questions = [line for line in fid]

    # Please create a notion meeting template document.
    return checkin_questions


def _help_message():
    return f'''I could only understand following commands:
  - help: print this help message.
  - checkin: give you a checkin question.
  - meeting: create a meeting note in notion
'''


def get_part_of_day(h):
    return (
        "morning"
        if 5 <= h <= 11
        else "afternoon"
        if 12 <= h <= 17
        else "evening"
        if 18 <= h <= 22
        else "night"
    )


@app.event("app_mention")
def event_test(say, event, logger):
    message_text = event['text']
    message_text = re.sub(r'<@U[A-Za-z0-9]+>', '', message_text)
    message_text = message_text.strip()
    if message_text == '' or message_text == 'help':
        say(_help_message())
        return

    if message_text == 'checkin':
        checkin_questions = _load_checkin_questions()
        picked_question = random.choice(checkin_questions)
        say(f"Hi there! Check in question is: \n    {picked_question}")
    elif message_text == 'meeting':
        today = date.today()
        date_str = today.strftime("%B-%d-%Y Sync")
        time_range_str = get_part_of_day(datetime.now().hour)
        title = f'{date_str} {time_range_str} Sync'
        response = notion_client.create_page(os.environ['NOTION_DB_ID'], title=title, properties=None, children=None)
        notion_url = response['url']
        checkin_questions = _load_checkin_questions()
        picked_question = random.choice(checkin_questions)
        say(f"""Hi there! Here are some instructions for your meetings:
    - I have created a notion meeting note for you: {notion_url}
    - Please start your meeting with this checkin question: {picked_question}
""")
    else:
        say('Sorry that I cannot understand you. Here is my help message.')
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
                "type": "home",
                "callback_id": "home_view",

                # body of the view
                "blocks": [
                    {
                        "type": "section",
                        "text": {
                            "type": "mrkdwn",
                            "text": "*Welcome to your _App's Home_* :tada:"
                        }
                    },
                    {
                        "type": "divider"
                    },
                    {
                        "type": "section",
                        "text": {
                            "type": "mrkdwn",
                            "text": "This button won't do much for now but you can set up a listener for it using the `actions()` method and passing its unique `action_id`. See an example in the `examples` folder within your Bolt app."
                        }
                    },
                    {
                        "type": "actions",
                        "elements": [
                            {
                                "type": "button",
                                "text": {
                                    "type": "plain_text",
                                    "text": "Click me!"
                                }
                            }
                        ]
                    }
                ]
            }
        )

    except Exception as e:
        logger.error(f"Error publishing home tab: {e}")


# Add functionality here
# @app.event("app_home_opened") etc


# Start your app
if __name__ == "__main__":
    SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"]).start()
