"""Read records from an Apify dataset by ID - the integration input path.

Other Actors hand over only a dataset ID (via `payload.resource.defaultDatasetId` or an
explicit `datasetId` input), never credentials and never arbitrary URLs. This module fetches
that one bounded dataset: platform host only, alphanumeric ID, at most MAX_ROWS items.
"""
import json
import os
import re
import urllib.request
import urllib.error

DATASET_PAGE = 1000
MAX_ROWS = 1000
REQUEST_TIMEOUT = 30
MAX_PAGE_BYTES = 5 * 1024 * 1024


def dataset_id_from(data):
    """Explicit datasetId input wins; otherwise the implicit integration payload supplies it."""
    if not isinstance(data, dict):
        return None
    explicit = data.get('datasetId')
    if explicit is not None:
        if not isinstance(explicit, str):
            raise ValueError('datasetId must be a string')
        if not explicit:
            raise ValueError('Remove the empty datasetId or enter a valid dataset ID')
        return explicit
    payload = data.get('payload')
    if payload is None:
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get('resource', {}), dict):
        raise ValueError('payload.resource must be an object with a dataset ID')
    resource = payload.get('resource', {})
    implicit = resource.get('defaultDatasetId')
    if implicit is not None and not isinstance(implicit, str):
        raise ValueError('payload.resource.defaultDatasetId must be a string')
    return implicit


def fetch_page(base, dataset_id, offset, token):
    """One page of dataset items, with or without the run token."""
    url = f'{base}/v2/datasets/{dataset_id}/items?offset={offset}&limit={DATASET_PAGE}'
    headers = {'Authorization': f'Bearer {token}'} if token else {}
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
        body = response.read(MAX_PAGE_BYTES + 1)
        if len(body) > MAX_PAGE_BYTES:
            raise ValueError('Dataset page exceeded 5 MiB. Split the records before retrying.')
        page = json.loads(body)
    if not isinstance(page, list):
        raise ValueError('dataset response was not an item array')
    return page


def fetch_dataset_records(dataset_id):
    """Return up to MAX_ROWS items from one Apify dataset. Reads without credentials first
    (works for datasets shared as view-by-link); on 401/403 retries with the run token, then
    tells the operator exactly how to share the dataset."""
    if not re.fullmatch(r'[A-Za-z0-9]{10,32}', dataset_id or ''):
        raise ValueError('datasetId must be the alphanumeric ID of an Apify dataset')
    base = 'https://api.apify.com'
    token = os.environ.get('APIFY_TOKEN')
    try:
        first = fetch_page(base, dataset_id, 0, None)
        authed = False
    except urllib.error.HTTPError as exc:
        if exc.code not in (401, 403) or not token:
            raise ValueError(f'dataset unreadable: HTTP {exc.code}') from None
        try:
            first = fetch_page(base, dataset_id, 0, token)
            authed = True
        except urllib.error.HTTPError as retry:
            raise ValueError(
                f'dataset unreadable: HTTP {retry.code}. Share the dataset for anyone with the '
                'link (Settings -> generalAccess ANYONE_WITH_ID_CAN_READ), or run with storage '
                'permissions') from None
    items = []
    page = first
    while True:
        if len(page) > DATASET_PAGE or len(items) + len(page) > MAX_ROWS:
            raise ValueError(f'Dataset exceeds {MAX_ROWS} rows. Split the input. No rows delivered.')
        items.extend(page)
        if len(page) < DATASET_PAGE:
            return items
        # Read one more page at the exact boundary to detect truncation.
        page = fetch_page(base, dataset_id, len(items), token if authed else None)
