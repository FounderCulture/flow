from tinydb import Query

from smartcontext.flow.slack.singleton import get_notion_client_singleton, get_thread_db_singleton, \
    get_web_client_singleton
from smartcontext.flow.util.s3_util import _upload_slack_file_to_s3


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
    get_web_client_singleton().chat_postMessage(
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