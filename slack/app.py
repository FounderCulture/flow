import sys

import inspect
import os
import re

sys.path.insert(0, os.path.expanduser('~/projects/'))

from slack_bolt.adapter.socket_mode import SocketModeHandler

from smartcontext.flow.slack.singleton import get_app_singleton
from smartcontext.flow.slack.handler import CMD_HANDLERS
from smartcontext.flow.slack.thread_handler import _handle_thread, _is_thread_reply
from smartcontext.flow.slack.base import BaseHandler

app = get_app_singleton()


# This will match any message that contains 👋
@app.message(":wave:")
def say_hello(message, say):
    user = message['user']
    say(f"Hey there, <@{user}>!")


@app.command("/hello-socket-mode")
def hello_command(ack, body):
    user_id = body["user_id"]
    ack(f"Hi, <@{user_id}>!")


def _help_message():
    return f''' *Here’s how I can help you get into Flow today:*

*Connect more deeply with your team:*
===================    
- `@Flow checkin` I'll share a check-in question.

- `@Flow checkin quick` I'll share _quick_ check-in question _(great for shorter meetings)_.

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


@app.event("app_mention")
def flow_app_mention(say, event, logger):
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
            handler = CMD_HANDLERS[cmd]
            if inspect.isclass(handler) and issubclass(handler, BaseHandler):
                handler_object = handler(say, event, logger, params)
                handler_object.handle()
            else:
                handler(say, event, logger, params)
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


# Start your app
if __name__ == "__main__":
    SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"]).start()
