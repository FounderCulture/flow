import os


def load_checkin_questions(
        file_path='~/projects/smartcontext/flow/slack/checkin_questions.txt'):
    checkin_questions_file = os.path.expanduser(file_path)
    with open(checkin_questions_file, 'r') as fid:
        checkin_questions = [line.strip() for line in fid]

    # Please create a notion meeting template document.
    return checkin_questions