import argparse
import logging
from smartcontext.flow.slack.handler import BaseHandler


class OpenAiHandler(BaseHandler):
    CMD = 'openai'

    def handle(self):
        params = self._params
        # sub_cmd = params.pop(0)
        import os
        import openai
        openai.organization = os.getenv('OPENAI_ORG_ID')
        openai.api_key = os.getenv('OPENAI_API_KEY')

        parser = argparse.ArgumentParser(description='Process some integers.')
        parser.add_argument('--max_tokens',
                            type=int,
                            help='The maximum tokens to pass.',
                            default=200)
        parser.add_argument(
            '--temperature',
            type=float,
            help=
            'The temperature. 0 means almost deterministic and 1 means random. The default value is 0.0',
            default=0.0)
        parser.add_argument(
            '--model',
            type=str,
            help='The model type. The default value is text-davinci-002',
            default='text-davinci-002')
        parser.add_argument('--action',
                            type=str,
                            help='The action type. The default value is Tl;dr',
                            default='Tl;dr')
        if len(params) > 0 and 'help' == params[0]:
            self._thread_say(parser.format_help())
            return

        args, unknown = parser.parse_known_args(params)

        # Read all files attached by the message.
        content = ''
        if 'files' not in self._event or not self._event['files']:
            self._thread_say(
                f"I didn't find an attachment in this message. "
                "Please attach the content you want to process as an attachment. "
                "You could also type `@Flow openai help` to see the openai help mesasge"
            )
            return

        for file in self._event['files']:
            file_content = file['preview']
            print('file content is: ', file_content)
            content += file_content

        prompt = f'{content}\n{args.action}'

        logging.info(f"The prompt is: \n{prompt}")
        logging.info(f"The arguments is \n{args}")

        try:
            result = openai.Completion.create(model=args.model,
                                              prompt=prompt,
                                              max_tokens=args.max_tokens,
                                              temperature=args.temperature)
        except openai.error.InvalidRequestError as e:
            self._thread_say(f'Got error: {e}')
            return

        result_text = result['choices'][0]['text']
        logging.info(f'result: {result}')
        if not result_text:
            self._thread_say(
                f"Oops, I cannot generate any new things based on your prompt. Try again with a different one"
            )
        else:
            self._thread_say(f"{result_text}")
