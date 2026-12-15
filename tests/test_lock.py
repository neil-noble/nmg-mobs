import json
import re

import pytest

import lock


def test_round_trip_and_no_plaintext():
    inner = "<html><body>SMITH, Ann - Medical missing</body></html>"
    page = lock.locked_page(inner, "pw-123", "NMG Employee Mobilisation Compliance", "Enter it.", "k")
    assert "SMITH" not in page and "Medical missing" not in page
    payload = json.loads(re.search(r"const P=(\{.*?\}), K=", page).group(1))
    assert lock.decrypt(payload, "pw-123") == inner


def test_wrong_password_fails():
    payload = lock.encrypt("<p>x</p>", "right")
    with pytest.raises(Exception):
        lock.decrypt(payload, "wrong")


def test_empty_password_refused():
    with pytest.raises(ValueError):
        lock.encrypt("<p>x</p>", "")
