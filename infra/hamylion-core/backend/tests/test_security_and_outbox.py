import pytest
from app import auth
from app.main import add_outbox
from app.models import Outbox

class FakeSession:
    def __init__(self):
        self.items=[]
    def add(self,item):
        self.items.append(item)

def test_websocket_token_round_trip(monkeypatch):
    monkeypatch.setattr(auth.settings,'WS_TOKEN_SECRET','unit-test-secret',raising=False)
    token=auth.issue_ws_token('project-a',ttl_seconds=60)
    assert auth.verify_ws_token(token,'project-a')
    assert not auth.verify_ws_token(token,'project-b')

def test_websocket_token_rejects_tampering(monkeypatch):
    monkeypatch.setattr(auth.settings,'WS_TOKEN_SECRET','unit-test-secret',raising=False)
    token=auth.issue_ws_token('project-a')
    tampered=token[:-1]+('0' if token[-1]!='0' else '1')
    assert not auth.verify_ws_token(tampered,'project-a')

def test_outbox_record_contains_routable_event():
    session=FakeSession()
    add_outbox(session,'evt_1','project-a','invoice.created',{'invoice_id':'inv_1'})
    assert len(session.items)==1
    row=session.items[0]
    assert isinstance(row,Outbox)
    assert row.event_id=='evt_1'
    assert row.payload=={
        'id':'evt_1',
        'project_id':'project-a',
        'type':'invoice.created',
        'payload':{'invoice_id':'inv_1'},
    }


import json

@pytest.mark.asyncio
async def test_pubsub_delivery_reaches_api_local_websocket_manager(monkeypatch):
    from app import main

    received = []

    async def capture(project_id, event):
        received.append((project_id, event))

    monkeypatch.setattr(main.manager, "broadcast", capture)

    class FakePubSub:
        async def listen(self):
            yield {"type": "subscribe", "data": 1}
            yield {
                "type": "message",
                "data": json.dumps({
                    "project_id": "project-a",
                    "event": {
                        "event_id": "evt_1",
                        "type": "demo.created",
                        "payload": {"value": 1},
                        "status": "delivering",
                    },
                }),
            }

    await main._consume_delivery_events(FakePubSub())

    assert received == [(
        "project-a",
        {
            "event_id": "evt_1",
            "type": "demo.created",
            "payload": {"value": 1},
            "status": "delivering",
        },
    )]


from types import SimpleNamespace
from sqlalchemy.dialects import postgresql
from app.main import ack_delivery


class FakeAckSession:
    def __init__(self, rowcount=1):
        self.rowcount = rowcount
        self.statement = None

    async def execute(self, statement):
        self.statement = statement
        return SimpleNamespace(rowcount=self.rowcount)


@pytest.mark.asyncio
async def test_websocket_ack_is_bound_to_project_status_and_attempt():
    session = FakeAckSession(rowcount=1)
    changed = await ack_delivery(session, "evt_1", "project-a", "attempt-current")

    assert changed == 1
    compiled = session.statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)
    assert "events.project_id" in sql
    assert "events.status" in sql
    assert "events.delivery_attempt_id" in sql
    assert "project-a" in compiled.params.values()
    assert "delivering" in compiled.params.values()
    assert "attempt-current" in compiled.params.values()


@pytest.mark.asyncio
async def test_stale_websocket_ack_does_not_change_event():
    session = FakeAckSession(rowcount=0)
    changed = await ack_delivery(session, "evt_1", "project-a", "attempt-old")
    assert changed == 0
