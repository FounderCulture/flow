from smartcontext.flow.slack.handler import BaseHandler
from smartcontext.flow.util.app_util import get_help_message


class HelpHandler(BaseHandler):
    def handle(self):
        self._say(get_help_message())


