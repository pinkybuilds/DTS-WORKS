
import pytest
from fastapi import HTTPException
from types import SimpleNamespace

from backend.stripe import webhook


class FakeRequest:
    headers = {"Stripe-Signature": "test_signature"}

    async def body(self):
        return b'{"test": "payload"}'


class FakeQuery:
    def __init__(self, table_name, database):
        self.table_name = table_name
        self.database = database
        self.update_values = None

    def select(self, *args, **kwargs):
        return self

    def eq(self, *args, **kwargs):
        return self

    def limit(self, *args, **kwargs):
        return self

    def update(self, values):
        self.update_values = values
        self.database.updates.append(values)
        return self

    def execute(self):
        if self.table_name == "subscriptions":
            return SimpleNamespace(data=[])

        if self.table_name == "billing_events":
            if self.database.fail_completion and (
                self.update_values or {}
            ).get("processing_status") == "completed":
                return SimpleNamespace(data=[])

            return SimpleNamespace(data=[{"id": "billing_event_1"}])

        raise AssertionError(f"Unexpected table: {self.table_name}")


class FakeSupabase:
    def __init__(self, duplicate=False, sync_error=None, fail_completion=False):
        self.duplicate = duplicate
        self.sync_error = sync_error
        self.fail_completion = fail_completion
        self.rpc_calls = []
        self.updates = []

    def rpc(self, function_name, params):
        self.rpc_calls.append((function_name, params))

        if function_name == "claim_billing_event":
            result = None if self.duplicate else "processing_token_123"
            return SimpleNamespace(
                execute=lambda: SimpleNamespace(data=result)
            )

        if function_name == "sync_stripe_subscription":
            if self.sync_error:
                raise self.sync_error

            return SimpleNamespace(
                execute=lambda: SimpleNamespace(
                    data=[
                        {
                            "subscription_id": "db_subscription_123",
                            "organisation_id": "org_test_123",
                            "applied": True,
                        }
                    ]
                )
            )

        raise AssertionError(f"Unexpected RPC: {function_name}")

    def table(self, table_name):
        return FakeQuery(table_name, self)


def make_event(event_type="customer.subscription.updated"):
    return {
        "id": "evt_test_123",
        "type": event_type,
        "created": 1795000000,
        "data": {
            "object": {
                "id": "sub_test_123",
            }
        },
    }


def make_subscription():
    return {
        "id": "sub_test_123",
        "customer": "cus_test_123",
        "status": "active",
        "metadata": {
            "dts_organisation_id": "org_test_123",
            "dts_plan": "starter",
        },
        "items": {
            "data": [
                {
                    "price": {
                        "id": "price_starter_test",
                        "currency": "gbp",
                    }
                }
            ]
        },
        "current_period_start": 1795000000,
        "current_period_end": 1797592000,
        "cancel_at_period_end": False,
    }


def configure_webhook(monkeypatch, database, event=None):
    event = event or make_event()

    monkeypatch.setattr(
        webhook,
        "STRIPE_WEBHOOK_SECRET",
        "whsec_test",
    )

    monkeypatch.setattr(
        webhook,
        "PLAN_BY_PRICE_ID",
        {"price_starter_test": "starter"},
    )

    monkeypatch.setattr(
        webhook,
        "supabase",
        database,
    )

    monkeypatch.setattr(
        webhook.stripe.Webhook,
        "construct_event",
        staticmethod(lambda payload, signature, secret: event),
    )

    retrieved = []

    def retrieve(subscription_id):
        retrieved.append(subscription_id)
        return make_subscription()

    fake_stripe_client = SimpleNamespace(
        v1=SimpleNamespace(
            subscriptions=SimpleNamespace(retrieve=retrieve)
        )
    )

    monkeypatch.setattr(
        webhook,
        "stripe_client",
        fake_stripe_client,
    )

    return retrieved


@pytest.mark.asyncio
async def test_valid_subscription_event_is_processed(monkeypatch):
    database = FakeSupabase()
    retrieved = configure_webhook(monkeypatch, database)

    result = await webhook.stripe_webhook(FakeRequest())

    assert result["received"] is True
    assert result["duplicate"] is False
    assert result["stripe_event_id"] == "evt_test_123"

    assert retrieved == ["sub_test_123"]

    rpc_names = [name for name, params in database.rpc_calls]

    assert rpc_names == [
        "claim_billing_event",
        "sync_stripe_subscription",
    ]

    completion_updates = [
        update
        for update in database.updates
        if update.get("processing_status") == "completed"
    ]

    assert len(completion_updates) == 1
    assert completion_updates[0]["subscription_id"] == "db_subscription_123"


@pytest.mark.asyncio
async def test_duplicate_event_is_not_processed_twice(monkeypatch):
    database = FakeSupabase(duplicate=True)
    configure_webhook(monkeypatch, database)

    result = await webhook.stripe_webhook(FakeRequest())

    assert result["received"] is True
    assert result["duplicate"] is True

    rpc_names = [name for name, params in database.rpc_calls]

    assert rpc_names == ["claim_billing_event"]

    assert database.updates == []


@pytest.mark.asyncio
async def test_unsupported_event_is_ignored(monkeypatch):
    database = FakeSupabase()
    retrieved = configure_webhook(
        monkeypatch,
        database,
        make_event("customer.created"),
    )

    result = await webhook.stripe_webhook(FakeRequest())

    assert result["received"] is True
    assert result["ignored"] is True
    assert result["event_type"] == "customer.created"

    assert retrieved == []
    assert database.rpc_calls == []
    assert database.updates == []


@pytest.mark.asyncio
async def test_missing_signature_is_rejected(monkeypatch):
    database = FakeSupabase()
    configure_webhook(monkeypatch, database)

    request = FakeRequest()
    request.headers = {}

    with pytest.raises(HTTPException) as exc:
        await webhook.stripe_webhook(request)

    assert exc.value.status_code == 400
    assert exc.value.detail == "Missing Stripe-Signature header."

    assert database.rpc_calls == []


@pytest.mark.asyncio
async def test_invalid_payload_is_rejected(monkeypatch):
    database = FakeSupabase()
    configure_webhook(monkeypatch, database)

    def invalid_payload(payload, signature, secret):
        raise ValueError("Invalid payload")

    monkeypatch.setattr(
        webhook.stripe.Webhook,
        "construct_event",
        staticmethod(invalid_payload),
    )

    with pytest.raises(HTTPException) as exc:
        await webhook.stripe_webhook(FakeRequest())

    assert exc.value.status_code == 400
    assert exc.value.detail == "Invalid Stripe webhook payload."

    assert database.rpc_calls == []


@pytest.mark.asyncio
async def test_missing_webhook_secret_is_rejected(monkeypatch):
    database = FakeSupabase()
    configure_webhook(monkeypatch, database)

    monkeypatch.setattr(webhook, "STRIPE_WEBHOOK_SECRET", None)

    with pytest.raises(HTTPException) as exc:
        await webhook.stripe_webhook(FakeRequest())

    assert exc.value.status_code == 500
    assert database.rpc_calls == []


@pytest.mark.asyncio
async def test_sync_failure_marks_billing_event_failed(monkeypatch):
    database = FakeSupabase(
        sync_error=RuntimeError("Simulated database failure")
    )
    configure_webhook(monkeypatch, database)

    with pytest.raises(HTTPException) as exc:
        await webhook.stripe_webhook(FakeRequest())

    assert exc.value.status_code == 500

    rpc_names = [name for name, params in database.rpc_calls]

    assert rpc_names == [
        "claim_billing_event",
        "sync_stripe_subscription",
    ]

    failed_updates = [
        update
        for update in database.updates
        if update.get("processing_status") == "failed"
    ]

    assert len(failed_updates) == 1
    assert "Simulated database failure" in failed_updates[0]["error_message"]


@pytest.mark.asyncio
async def test_event_without_valid_timestamp_is_rejected(monkeypatch):
    database = FakeSupabase()
    event = make_event()
    event["created"] = True

    configure_webhook(monkeypatch, database, event)

    with pytest.raises(HTTPException) as exc:
        await webhook.stripe_webhook(FakeRequest())

    assert exc.value.status_code == 400
    assert exc.value.detail == (
        "Stripe event is missing a valid creation timestamp."
    )

    assert database.rpc_calls == []
