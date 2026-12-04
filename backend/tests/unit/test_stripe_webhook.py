
from types import SimpleNamespace

import pytest

from backend.stripe import webhook


class FakeQuery:
    def __init__(self, data=None):
        self.data = data if data is not None else []

    def select(self, *args, **kwargs):
        return self

    def eq(self, *args, **kwargs):
        return self

    def limit(self, *args, **kwargs):
        return self

    def execute(self):
        return SimpleNamespace(data=self.data)


class FakeSupabase:
    def __init__(self, existing_subscription=None, rpc_data=None):
        self.existing_subscription = existing_subscription
        self.rpc_data = rpc_data or []
        self.rpc_calls = []

    def table(self, name):
        assert name == "subscriptions"

        data = (
            [self.existing_subscription]
            if self.existing_subscription
            else []
        )

        return FakeQuery(data)

    def rpc(self, name, params):
        self.rpc_calls.append((name, params))

        return FakeQuery(self.rpc_data)


@pytest.fixture
def valid_subscription():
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
        "current_period_end": 1795604800,
        "cancel_at_period_end": False,
    }


@pytest.fixture
def configured_prices(monkeypatch):
    monkeypatch.setattr(
        webhook,
        "PLAN_BY_PRICE_ID",
        {
            "price_starter_test": "starter",
            "price_professional_test": "professional",
            "price_business_test": "business",
        },
    )


def test_invoice_subscription_id_from_modern_parent():
    invoice = {
        "parent": {
            "subscription_details": {
                "subscription": "sub_modern_123"
            }
        }
    }

    assert (
        webhook.get_invoice_subscription_id(invoice)
        == "sub_modern_123"
    )


def test_invoice_subscription_id_from_legacy_field():
    invoice = {
        "subscription": "sub_legacy_123"
    }

    assert (
        webhook.get_invoice_subscription_id(invoice)
        == "sub_legacy_123"
    )


def test_invoice_subscription_id_from_object_reference():
    invoice = {
        "parent": {
            "subscription_details": {
                "subscription": {
                    "id": "sub_object_123"
                }
            }
        }
    }

    assert (
        webhook.get_invoice_subscription_id(invoice)
        == "sub_object_123"
    )


def test_invoice_without_subscription_returns_none():
    assert webhook.get_invoice_subscription_id({}) is None


def test_valid_subscription_resolves_plan(
    valid_subscription,
    configured_prices,
):
    assert (
        webhook.get_plan_from_subscription(valid_subscription)
        == "starter"
    )


def test_subscription_with_multiple_items_is_rejected(
    valid_subscription,
    configured_prices,
):
    valid_subscription["items"]["data"].append(
        valid_subscription["items"]["data"][0]
    )

    with pytest.raises(ValueError, match="exactly one"):
        webhook.get_plan_from_subscription(valid_subscription)


def test_subscription_without_price_id_is_rejected(
    valid_subscription,
    configured_prices,
):
    valid_subscription["items"]["data"][0]["price"] = {}

    with pytest.raises(ValueError, match="price ID"):
        webhook.get_plan_from_subscription(valid_subscription)


def test_unknown_price_is_rejected(
    valid_subscription,
    configured_prices,
):
    valid_subscription["items"]["data"][0]["price"]["id"] = (
        "price_unknown"
    )

    with pytest.raises(ValueError, match="unknown price"):
        webhook.get_plan_from_subscription(valid_subscription)


def test_mismatched_plan_metadata_is_rejected(
    valid_subscription,
    configured_prices,
):
    valid_subscription["metadata"]["dts_plan"] = "business"

    with pytest.raises(ValueError, match="does not match"):
        webhook.get_plan_from_subscription(valid_subscription)


@pytest.mark.parametrize(
    "invalid_timestamp",
    [
        0,
        -1,
        True,
        False,
        None,
        "1795000000",
        1.5,
    ],
)
def test_sync_rejects_invalid_event_timestamp(
    valid_subscription,
    configured_prices,
    monkeypatch,
    invalid_timestamp,
):
    fake_supabase = FakeSupabase()

    monkeypatch.setattr(webhook, "supabase", fake_supabase)

    with pytest.raises(ValueError, match="timestamp"):
        webhook.sync_subscription(
            valid_subscription,
            invalid_timestamp,
            "customer.subscription.updated",
        )

    assert fake_supabase.rpc_calls == []


def test_sync_rejects_missing_subscription_id(
    valid_subscription,
    configured_prices,
    monkeypatch,
):
    fake_supabase = FakeSupabase()
    monkeypatch.setattr(webhook, "supabase", fake_supabase)

    valid_subscription.pop("id")

    with pytest.raises(ValueError, match="missing its ID"):
        webhook.sync_subscription(
            valid_subscription,
            1795000000,
            "customer.subscription.updated",
        )

    assert fake_supabase.rpc_calls == []


def test_sync_rejects_missing_organisation_metadata(
    valid_subscription,
    configured_prices,
    monkeypatch,
):
    fake_supabase = FakeSupabase()
    monkeypatch.setattr(webhook, "supabase", fake_supabase)

    valid_subscription["metadata"].pop("dts_organisation_id")

    with pytest.raises(ValueError, match="dts_organisation_id"):
        webhook.sync_subscription(
            valid_subscription,
            1795000000,
            "customer.subscription.updated",
        )

    assert fake_supabase.rpc_calls == []


def test_sync_rejects_unsupported_subscription_status(
    valid_subscription,
    configured_prices,
    monkeypatch,
):
    fake_supabase = FakeSupabase()
    monkeypatch.setattr(webhook, "supabase", fake_supabase)

    valid_subscription["status"] = "unknown_status"

    with pytest.raises(ValueError, match="unsupported status"):
        webhook.sync_subscription(
            valid_subscription,
            1795000000,
            "customer.subscription.updated",
        )

    assert fake_supabase.rpc_calls == []


def test_sync_rejects_subscription_owned_by_another_organisation(
    valid_subscription,
    configured_prices,
    monkeypatch,
):
    fake_supabase = FakeSupabase(
        existing_subscription={
            "id": "db_sub_123",
            "organisation_id": "another_organisation",
        }
    )

    monkeypatch.setattr(webhook, "supabase", fake_supabase)

    with pytest.raises(ValueError, match="does not match"):
        webhook.sync_subscription(
            valid_subscription,
            1795000000,
            "customer.subscription.updated",
        )

    assert fake_supabase.rpc_calls == []


def test_sync_calls_database_rpc_with_expected_arguments(
    valid_subscription,
    configured_prices,
    monkeypatch,
):
    fake_supabase = FakeSupabase(
        rpc_data=[
            {
                "subscription_id": "db_sub_123",
                "organisation_id": "org_test_123",
                "applied": True,
            }
        ]
    )

    monkeypatch.setattr(webhook, "supabase", fake_supabase)

    subscription_id, organisation_id = webhook.sync_subscription(
        valid_subscription,
        1795000000,
        "invoice.payment_failed",
        "in_test_123",
    )

    assert subscription_id == "db_sub_123"
    assert organisation_id == "org_test_123"

    assert len(fake_supabase.rpc_calls) == 1

    rpc_name, params = fake_supabase.rpc_calls[0]

    assert rpc_name == "sync_stripe_subscription"

    assert params["p_event_created"] == 1795000000
    assert params["p_event_type"] == "invoice.payment_failed"
    assert params["p_invoice_id"] == "in_test_123"

    subscription_data = params["p_subscription_data"]

    assert subscription_data["organisation_id"] == "org_test_123"
    assert subscription_data["stripe_subscription_id"] == "sub_test_123"
    assert subscription_data["plan"] == "starter"
    assert subscription_data["status"] == "active"


def test_sync_maps_stripe_canceled_status_to_cancelled(
    valid_subscription,
    configured_prices,
    monkeypatch,
):
    fake_supabase = FakeSupabase(
        rpc_data=[
            {
                "subscription_id": "db_sub_123",
                "organisation_id": "org_test_123",
                "applied": True,
            }
        ]
    )

    monkeypatch.setattr(webhook, "supabase", fake_supabase)

    valid_subscription["status"] = "canceled"

    webhook.sync_subscription(
        valid_subscription,
        1795000000,
        "customer.subscription.deleted",
    )

    _, params = fake_supabase.rpc_calls[0]

    assert params["p_subscription_data"]["status"] == "cancelled"


def test_sync_rejects_empty_database_rpc_result(
    valid_subscription,
    configured_prices,
    monkeypatch,
):
    fake_supabase = FakeSupabase(rpc_data=[])

    monkeypatch.setattr(webhook, "supabase", fake_supabase)

    with pytest.raises(RuntimeError, match="could not be synchronised"):
        webhook.sync_subscription(
            valid_subscription,
            1795000000,
            "customer.subscription.updated",
        )


def test_sync_rejects_database_organisation_mismatch(
    valid_subscription,
    configured_prices,
    monkeypatch,
):
    fake_supabase = FakeSupabase(
        rpc_data=[
            {
                "subscription_id": "db_sub_123",
                "organisation_id": "wrong_organisation",
                "applied": True,
            }
        ]
    )

    monkeypatch.setattr(webhook, "supabase", fake_supabase)

    with pytest.raises(ValueError, match="does not match"):
        webhook.sync_subscription(
            valid_subscription,
            1795000000,
            "customer.subscription.updated",
        )
