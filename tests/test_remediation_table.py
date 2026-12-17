"""A database built by create_all must contain every model's table.

`remediation_actions` was declared in a module the app only imported inside the request
handler, so create_all never saw it and opening an alert's detail panel returned a 500
on any fresh install or demo database.
"""
import pkgutil
import sys

from test_alert_cases import _make_alert, _register_and_login, _user_id
from test_alert_cases import client as client  # pytest fixture

import backend.main
import backend.models


def test_importing_the_app_registers_every_model_module():
    missing = [
        info.name
        for info in pkgutil.iter_modules(backend.models.__path__)
        if f"backend.models.{info.name}" not in sys.modules
    ]
    assert missing == []


def test_alert_remediations_are_available_on_a_fresh_database(client):
    headers = _register_and_login(client, "remediation@example.com")
    alert_id = _make_alert(_user_id(client, headers))

    response = client.get(f"/api/v1/alerts/{alert_id}/remediations", headers=headers)

    assert response.status_code == 200, response.text
    assert isinstance(response.json(), list)
