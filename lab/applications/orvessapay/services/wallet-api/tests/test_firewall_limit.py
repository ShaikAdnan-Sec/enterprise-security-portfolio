import json

import pytest
from pydantic import ValidationError

from app.main import Ticket, TicketMessage

FIREWALL_LIMIT = 8192
WIDEST = "\U0001F4B3"


def test_the_longest_ticket_fits_under_the_firewalls_limit_in_any_script():
    ticket = Ticket(subject=WIDEST * 120, message=WIDEST * 1900)
    assert len(json.dumps(ticket.model_dump(), ensure_ascii=False).encode()) < FIREWALL_LIMIT
    assert len(json.dumps(TicketMessage(message=WIDEST * 1900).model_dump(), ensure_ascii=False).encode()) < FIREWALL_LIMIT


@pytest.mark.parametrize("model,fields", [(Ticket, {"subject": "Top-up not received"}), (TicketMessage, {})])
def test_a_longer_message_is_refused_by_the_api_itself(model, fields):
    with pytest.raises(ValidationError):
        model(message="a" * 1901, **fields)
