"""The Events page type filter needs the account's recorded types from the API."""
from test_events_export import _make_event, _register_and_login
from test_events_export import client as client  # pytest fixture


def test_types_are_distinct_ordered_and_owner_scoped(client):
    headers = _register_and_login(client, 'event-types@example.com')
    for event_type in ('dns', 'dns', 'auth', 'http'):
        _make_event(client, headers, event_type=event_type)
    other = _register_and_login(client, 'event-types-other@example.com')
    _make_event(client, other, event_type='other-account-only')

    body = client.get('/api/v1/events/types', headers=headers).json()

    assert body == {'types': ['auth', 'dns', 'http']}


def test_types_is_empty_for_an_account_without_events(client):
    headers = _register_and_login(client, 'event-types-empty@example.com')
    assert client.get('/api/v1/events/types', headers=headers).json() == {'types': []}


def test_types_requires_a_session(client):
    assert client.get('/api/v1/events/types').status_code == 401
