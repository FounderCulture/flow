"""Notion Client as interface to its public APIs.."""
import inspect
import json
import requests


def get_database_id_from_url(database_url):
    import re
    ids = re.findall(r'[A-Za-z\d]{32}', database_url)
    return ids[0]


class RestfulApiClient:
    API_BASE = None

    def __init__(self, headers):
        self._headers = headers

    def _get(self, end_point):
        response = requests.get(end_point, headers=self._headers)
        if response.status_code != 200:
            raise Exception(
                f'Error in GET request. Response {response.text}. Stack {inspect.stack()}'
            )
        return json.loads(response.content)

    def _post(self, end_point, data):
        response = requests.post(end_point,
                                 headers=self._headers,
                                 data=json.dumps(data))
        if response.status_code != 200:
            raise Exception(
                f'Error in POST request. Response {response.text}. Stack {inspect.stack()}'
            )

        return json.loads(response.content)

    def _patch(self, end_point, data):
        response = requests.patch(end_point,
                                  headers=self._headers,
                                  data=json.dumps(data))
        if response.status_code != 200:
            raise Exception(
                f'Error in PATCH request. Response {response.text}. Stack {inspect.stack()}'
            )

        return json.loads(response.content)


class NotionClient(RestfulApiClient):
    """Notion Client as interface to its public APIs."""
    API_BASE = 'https://api.notion.com/v1'

    def __init__(self, api_key):
        self._api_key = api_key
        headers = {
            'Authorization': f"Bearer {self._api_key}",
            'Content-Type': 'application/json',
            'Notion-Version': '2021-08-16'
        }
        super().__init__(headers=headers)

    def search(self, query):
        data = {
            'query': query,
            'sort': {
                'direction': 'ascending',
                'timestamp': 'last_edited_time'
            }
        }
        return self._post(f'{self.API_BASE}/search', data=data)

    def create_page(self, database_url_or_id, title, properties, children):
        if database_url_or_id.startswith('http'):
            database_url_or_id = get_database_id_from_url(database_url_or_id)

        data = {
            'parent': {
                'database_id': database_url_or_id
            },
            'properties': {
                'Name': {
                    'title': [{
                        'text': {
                            'content': title
                        }
                    }]
                }
            },
        }

        if children is not None:
            data['children'] = children

        if properties is not None:
            data['properties'].update(properties)

        return self._post(f'{self.API_BASE}/pages', data)

    def retrieve_page(self, page_id):
        return self._get(f'{self.API_BASE}/pages/{page_id}')

    def update_page(self, page_id, data):
        if isinstance(data, str) is False:
            data = json.dumps(data)
        response = requests.patch(f'{self.API_BASE}/pages/{page_id}',
                                  headers=self._headers,
                                  data=data)
        if response.status_code != 200:
            raise Exception(f'Error in update_page. Response {response.text}')
        return response

    def retrieve_block_children(self, block_id):
        return self._get(f'{self.API_BASE}/blocks/{block_id}/children')

    def append_block_children(self, block_id, data):
        return self._patch(f'{self.API_BASE}/blocks/{block_id}/children', data)

    def query_database(self, database_url_or_id, start_cursor=None, data=None):
        """Query Notion Database.

        Args:
            database_url_or_id: a string for the database URL or ID.
            start_cursor: an optional string for the start_cursor. If specified, only the pages after the cursor will
              be returned.
            data: a dictionary that will be converted to json string and be passed to the Notion API. If not specified,
              we will just specify data such that the results will be sorted by creation time.

        Returns:
            A dict that stores the notion API output.
        """
        if database_url_or_id.startswith('http'):
            database_url_or_id = get_database_id_from_url(database_url_or_id)

        data = data or {}

        if start_cursor is not None:
            data['start_cursor'] = start_cursor
        return self._post(
            f'{self.API_BASE}/databases/{database_url_or_id}/query', data)
