import random
from smartcontext.flow.slack.handler import BaseHandler
from smartcontext.flow.slack.singleton import get_checkin_questions_db_singleton, get_user_profile_db_singleton
from smartcontext.flow.util.checkin_util import load_checkin_questions
from smartcontext.flow.util.s3_util import upload_slack_file_to_s3
from tinydb import Query
import openai
import os


def _normalize_user(input):
    """Normalize user ID"""
    return ''.join(c for c in input.lower() if c.isalnum())


def update_user_checkin_question(user, checkin_question, checkin_answer):
    user_profile = get_user_profile_db_singleton()
    UserQuery = Query()
    db_update_result = user_profile.upsert(
        {
            'user_id': user,
            'checkin_question': checkin_question,
            'checkin_answer': checkin_answer,
        }, (UserQuery.user_id == user) &
           (UserQuery.checkin_question == checkin_question))
    return db_update_result


def get_user_checkin_info(user):
    user_profile = get_user_profile_db_singleton()
    UserQuery = Query()
    db_search_result = user_profile.search((UserQuery.user_id == user))
    return db_search_result


class CheckinHandler(BaseHandler):
    CMD = 'checkin'
    HELP_MESSAGE = """
        - `@Flow checkin` for normal questions.
        - `@Flow checkin quick` to see quick questions.
        - `@Flow checkin add <question>` to add a normal question
        - `@Flow checkin add_quick <question>` to add a quick question
        - `@Flow checkin remove <question or ID>` to remove a question from database.
        - `@Flow checkin replace <previous_question> -> <new_question>`
        - `@Flow checkin ls` to list all questions in the database. It will print many rows. Each row has the following
             format.
             `[19] {'question_type': 'normal', 'question': 'how do you pronounce "gif"?'}`
             The integer in the bracket is the ID. The remaining contents are the question type and question itself.
        - `@Flow checkin ls start,end` to list all questions whose IDs are in range of [start, end), where
            start, end are two integers.
        - `@Flow checkin reset` to drop all custom questions and use default checkin questions.
        - `@Flow checkin all_user` to list all users who have at least one check in question answered.
        - `@Flow checkin show <user>` to list all checkin questions and answer of one user.
        - `@Flow checkin remove_user <user>` to remove all information about one user.
        - `@Flow checkin help` to print this help message.
    """

    def _init_thread_info(self):
        super()._init_thread_info()
        self._thread_info.update({'state': 'CHANNEL'})

    def _reset_database(self):
        checkin_questions_db = get_checkin_questions_db_singleton()
        preset_checkin_questions = load_checkin_questions(
            '~/projects/smartcontext/flow/slack/checkin_questions.txt')
        preset_quick_checkin_questions = load_checkin_questions(
            '~/projects/smartcontext/flow/slack/quick_checkin_questions.txt')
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
        self._say(
            f'I have deleted all old questions and inserted [{len(db_results)}] questions from default lists.'
        )

    def update_checkin_questions(self):
        self._say(
            "Checkin questions updating... This will take around 10-20 seconds.")
        checkin_questions_db = get_checkin_questions_db_singleton()

        # Load new checkin questions from the files
        new_checkin_questions = load_checkin_questions(
            '~/projects/smartcontext/flow/slack/checkin_questions.txt')
        new_quick_checkin_questions = load_checkin_questions(
            '~/projects/smartcontext/flow/slack/quick_checkin_questions.txt')

        # Insert new checkin questions into the database
        for q in new_checkin_questions:
            question = q.lower()
            CheckinQuery = Query()
            db_results = checkin_questions_db.upsert(
                {
                    'question': question,
                    'question_type': 'normal',
                }, CheckinQuery.question == question)

        # Insert new quick checkin questions into the database
        for q in new_quick_checkin_questions:
            question = q.lower()
            CheckinQuery = Query()
            db_results = checkin_questions_db.upsert(
                {
                    'question': question,
                    'question_type': 'quick',
                }, CheckinQuery.question == question)

        self._say("Checkin questions have been updated!")

    def add_checkin_question(self, params, question_type):
        question = ' '.join(params)
        # .lower()
        checkin_questions_db = get_checkin_questions_db_singleton()
        CheckinQuery = Query()
        db_results = checkin_questions_db.upsert(
            {
                'question': question,
                'question_type': question_type,
            }, CheckinQuery.quesion == question)
        self._say(
            f'Checkin question `{question}` has been added! Doc ID: {db_results}'
        )

    def remove_checkin_question(self, params):
        question = ' '.join(params)
        checkin_questions_db = get_checkin_questions_db_singleton()
        CheckinQuery = Query()
        # Try to remove a specific doc ID.
        if len(params) > 1 and params[1].isdigit():
            db_results = checkin_questions_db.remove(doc_ids=[int(params[1])])
        else:
            db_results = checkin_questions_db.remove(
                CheckinQuery.question == question)
        if len(db_results) == 0:
            self._say(
                f'Cannot find exact match of the question `{question}` to remove'
            )
        else:
            self._say(
                f"Checkin question has been deleted! Removed doc IDs: {db_results}"
            )

    def replace_checkin_question(self, params, question_type):
        checkin_questions_db = get_checkin_questions_db_singleton()
        CheckinQuery = Query()

        if 'to_be' in params:
            old_question = ' '.join(params[0:params.index('to_be')]).strip()
            new_question = ' '.join(params[params.index('to_be')+1:]).strip()
        # elif '->' in params:
            # old_question = ' '.join(params[0:params.index('->')]).strip()
            # new_question = ' '.join(params[params.index('->')+1:]).strip()
        else:
            self._say(
                "Invalid input. Please specify the old and new questions using `to_be`.")
            return

        print("Old")
        print(old_question)
        print("New")
        print(new_question)

        if old_question.isdigit():
            db_results = checkin_questions_db.get(doc_id=int(old_question))
            if db_results is None:
                self._say(
                    f'Cannot find the question with doc ID {old_question}.')
                return
            question_type = db_results['question_type']
            old_question = db_results['question']

        db_results = checkin_questions_db.update(
            {'question': new_question, 'question_type': question_type},
            (CheckinQuery.question == old_question) & (CheckinQuery.question_type == question_type))

        if db_results == 0:
            self._say(
                f'Cannot find the {question_type} question `{old_question}` to replace')
        else:
            self._say(
                f"{question_type.capitalize()} check-in question `{old_question}` has been replaced with `{new_question}`.")

    def list_checkin_questions(self, params):
        checkin_questions_db = get_checkin_questions_db_singleton()

        db_result = checkin_questions_db.all()
        if len(params) > 0:
            param = params.pop(0)
            if param.isdigit():
                start = int(param)
                end = start + 1
                db_result = [d for d in db_result if start <= d.doc_id < end]
            elif ',' in param:
                tokens = param.split(',')
                start = int(tokens[0])
                end = int(tokens[1])
                db_result = [d for d in db_result if start <= d.doc_id < end]
            else:
                self._say(f'Unsupported parameter for `@Flow checkin ls')

        result = '\n'.join([f'[{q.doc_id}] {str(q)}' for q in db_result])
        self._say(f'Checkin questions\n {result}')
        print(f'Checkin questions\n {result}')

    def remove_user(self, params):
        user = _normalize_user(params.pop(0))
        user_profile = get_user_profile_db_singleton()
        UserQuery = Query()
        db_remove_result = user_profile.remove((UserQuery.user_id == user))
        self._say(
            f'The user {user} has been removed! DB update result {db_remove_result}.')
        return db_remove_result

    def show_user_checkin_info(self, params):
        user = _normalize_user(params.pop(0))
        user_checkin_info = get_user_checkin_info(user)
        message = ''
        for record in user_checkin_info:
            message += f"\n *Q: {record['checkin_question']}*\n \t A: {record['checkin_answer']}"
        self._say(f'Checkin info for user `{user}` is {message}')

    def answer_checkin_question(self, params):
        checkin_question = self._thread_info['checkin_question']
        # Update the checkin question database.
        user = _normalize_user(params.pop(0))
        checkin_answer = ' '.join(params)

        # If there are files in the event, we will also update it S3 and attach the URL
        if 'files' in self._event:
            for i, file in enumerate(self._event['files']):
                _, s3_url = upload_slack_file_to_s3(file, self._logger)
                checkin_answer += f' | <{s3_url}|[attachment {i}]>'

        # Access the database
        checkin_questions_db = get_checkin_questions_db_singleton()
        CheckinQuery = Query()
        db_results = checkin_questions_db.get(
            (CheckinQuery.question == checkin_question) & (
                CheckinQuery.question_type == self._thread_info['state'])
        )

        # Check if the user has already been recorded
        if db_results:
            self._logger.info(f'Database Results: {db_results}')
            recorded_users = db_results.get('recorded_users', '')
            if user not in recorded_users.split():
                recorded_users += f' {user}'
                # Remove the existing entry
                checkin_questions_db.remove(
                    (CheckinQuery.question == checkin_question) & (
                        CheckinQuery.question_type == self._thread_info['state'])
                )
                # Insert the updated entry
                checkin_questions_db.insert(
                    {'question': checkin_question,
                        'question_type': self._thread_info['state'], 'recorded_users': recorded_users}
                )
                self._logger.info(f'Updated Recorded Users: {recorded_users}')
            else:
                self._logger.info(f'User: {user} is already recorded')

        db_update_result = update_user_checkin_question(
            user, checkin_question, checkin_answer)
        self._logger.info(f'Updated db_update_result: {db_update_result}')
        self._thread_react('flow')
        self._thread_say(
            f'Thank you for answering the checkin questions! I have saved the following entry for `{user}`:\n'
            '========================\n'
            f'*Q: {checkin_question}*\n'
            f'A: {checkin_answer}\n'
            '======================\n'
            f'If you want to check all answers for `{user}`. Please type `@Flow checkin show {user}` '
            'as a channel message.')

    def show_all_user(self, params):
        user_profile = get_user_profile_db_singleton()
        users = set()
        for record in user_profile.all():
            users.add(record['user_id'])
        message = 'Users: \n'
        message += '\n'.join([f'- {u}' for u in users])
        self._say(message)

    def handle(self):
        print("Enter Handle")
        print(self._params)
        params = self._params
        if self.state == 'CHANNEL':
            if not self._params or params[0] == 'quick':
                if not params:
                    question_type = 'normal'
                else:
                    question_type = 'quick'
                self._start_checkin_thread(self._say, question_type)
            elif params[0] == 'topic':
                if len(params) < 2:
                    self._say(
                        'Please specify a topic word after `@Flow checkin topic`.')
                    return
                topic_name = f"{params[1:]}"
                self._generate_random_topic_thread(self._say, topic_name)
            else:
                sub_cmd = params.pop(0)
                if sub_cmd == 'help':
                    self._say(self.HELP_MESSAGE)
                elif sub_cmd == 'reset':
                    if not params or params[0] != 'confirm':
                        self._say('Please run `@Flow reset confirm` to confirm you want to reset data. '
                                  'The operation is not reversible.')
                        return
                    self._reset_database()
                elif sub_cmd == 'update':
                    self.update_checkin_questions()
                elif sub_cmd == 'add':
                    self.add_checkin_question(params, 'normal')
                elif sub_cmd == 'add_quick':
                    self.add_checkin_question(params, 'quick')
                elif sub_cmd == 'remove':
                    self.remove_checkin_question(params)
                elif sub_cmd == 'replace':
                    print("1")
                    print(params)
                    self.replace_checkin_question(params, 'normal')
                elif sub_cmd == 'replace_quick':
                    print("2")
                    print(params)
                    self.replace_checkin_question(params, 'quick')
                elif sub_cmd == 'ls':
                    self.list_checkin_questions(params)
                elif sub_cmd == 'show':
                    self.show_user_checkin_info(params)
                elif sub_cmd == 'remove_user':
                    self.remove_user(params)
                elif sub_cmd == 'all_user':
                    self.show_all_user(params)
                else:
                    self._say(
                        'Unsupported subcommand, we only support `@Flow help|reset|add|add_quick|remove|ls|show_user` in'
                        ' channel messages.'
                    )
        elif self.state == 'THREAD':
            if len(params) > 0 and params[0] == 'answer':
                params.pop(0)
                self.answer_checkin_question(params)
            else:
                self._thread_say(
                    'Unsupported subcommand, we only support `@Flow answer` in thread message. You could try other '
                    'commands as channel message.')

        self._save_thread_info()

    def _generate_random_topic_thread(self, say, topic_name):

        openai.api_key = os.environ["OPENAI_API_KEY"]

        picked_question = openai.ChatCompletion.create(
            model="gpt-4",
            messages=[{
                "role": "system",
                "content": "You are a helpful assistant."
            }, {
                "role":
                "user",
                "content":
                "Come up with a unique, thought-provoking, and new random checkin question for an office meeting that we can use in the beginning of the meeting. Only include the question and nothing else. The topic is:" +
                topic_name
            }])['choices'][0]['message']['content']

        topic_name_str = topic_name.replace(
            "[", "").replace("]", "").replace("'", "").replace(",", "")
        picked_question = picked_question.replace('"', '')

        self._event = say(
            f""":thread: *[Checkin Question]*\nHere's a check-in question based on '{topic_name_str}' to help you get into flow in your next meeting:\n
    ===================
    *{picked_question}*
    ===================
    _Keep the check-in to less than 10% of the overall meeting length!_""")

        # adds new topic question
        # checkin_questions_db = get_checkin_questions_db_singleton()
        # CheckinQuery = Query()
        # db_results = checkin_questions_db.upsert(
        #    {
        #        'question': picked_question,
        #        'question_type': 'normal',
        #    }, CheckinQuery.quesion == 'normal')

        # saves answer
        self._thread_info.update({
            'type': 'checkin',
            'channel': self._event['channel'],
            'thread_ts': self._event['ts'],
            'state': 'THREAD',
            'checkin_question': picked_question,
        })
        self._logger.warning(
            f'Updated the thread_info to be : {self._thread_info}')
        self._thread_say(
            "To answer this checkin questions, reply using `@Flow answer [username (without @)] [their answer]` below. :point_down: "
        )

    def _start_checkin_thread(self, say, question_type):
        CheckinQuery = Query()
        checkin_questions_db = get_checkin_questions_db_singleton()

        checkin_questions_result = checkin_questions_db.search(
            CheckinQuery.question_type == question_type)
        checkin_questions = []
        if checkin_questions_result:
            checkin_questions = [
                q['question'] for q in checkin_questions_result
            ]
        if len(checkin_questions) == 0:
            self._reset_database()
            self._start_checkin_thread(say, question_type)
            return

        preset_checkin_questions = []
        picked_question = random.choice(checkin_questions +
                                        preset_checkin_questions)
        self._event = say(
            f""":thread: *[Checkin Question]*\nHere's a {question_type} check-in question to help you get into flow in your next meeting:\n
    ===================
    *{picked_question}*
    ===================
    _Keep the check-in to less than 10% of the overall meeting length!_""")

        self._thread_info.update({
            'type': 'checkin',
            'channel': self._event['channel'],
            'thread_ts': self._event['ts'],
            'state': 'THREAD',
            'checkin_question': picked_question,
        })
        self._logger.warning(
            f'Updated the thread_info to be : {self._thread_info}')
        self._thread_say(
            "To answer this checkin questions, reply using `@Flow answer [username (without @)] [their answer]` below. :point_down: "
        )
