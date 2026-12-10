import pytest
from conftest import ACCOUNT_A, ACCOUNT_B, oauth_for, sign_in

from smartswap import overview, switch, usage_cache
from smartswap.store import AccountStore
from smartswap.usage import RateLimited, Usage, Window


@pytest.fixture
def clock(monkeypatch):
    now = {"t": 1_000_000.0}
    monkeypatch.setattr(usage_cache, "now", lambda: now["t"])
    return now


@pytest.fixture
def two(kc):
    sign_in(kc, ACCOUNT_B, oauth_for("b"))
    switch.save_current(kc)
    sign_in(kc, ACCOUNT_A, oauth_for("a"))
    switch.save_current(kc)
    return kc


class Endpoint:
    """Counts reads per account; can be told to refuse."""

    def __init__(self):
        self.reads = []
        self.refuse = False
        self.percent = 10.0

    def __call__(self, oauth):
        self.reads.append(oauth["accessToken"].rsplit("-", 1)[-1])
        if self.refuse:
            raise RateLimited("too often")
        return Usage([Window("5-hour", self.percent, None)])


def test_due_pacing():
    entry = usage_cache.Entry(usage=Usage([]), read_at=1000.0)
    assert not usage_cache.due(entry, True, 60, 1030)
    assert usage_cache.due(entry, True, 60, 1056)
    assert not usage_cache.due(entry, False, 60, 1200)  # other accounts: every 5 minutes
    assert usage_cache.due(entry, False, 60, 1300)
    assert usage_cache.due(entry, False, 60, 1001, force=True)
    waiting = usage_cache.Entry(usage=Usage([]), read_at=1000.0, wait_until=2000.0)
    assert not usage_cache.due(waiting, True, 60, 1500, force=True)


def test_views_share_reads(two, clock):
    endpoint = Endpoint()
    accounts = AccountStore.load().accounts
    overview.collect(two, accounts, endpoint)
    overview.collect(two, accounts, endpoint)  # a second view right after
    assert sorted(endpoint.reads) == ["a", "b"]
    clock["t"] += 60
    overview.collect(two, accounts, endpoint)
    assert sorted(endpoint.reads) == ["a", "a", "b"]  # only the active account is due
    clock["t"] += 300
    overview.collect(two, accounts, endpoint)
    assert sorted(endpoint.reads) == ["a", "a", "a", "b", "b"]


def test_a_refusal_keeps_the_last_figures_and_waits_longer_each_time(two, clock):
    endpoint = Endpoint()
    accounts = AccountStore.load().accounts
    overview.collect(two, accounts, endpoint)
    endpoint.refuse = True
    clock["t"] += 60
    active = next(i for i in overview.collect(two, accounts, endpoint) if i.active)
    assert active.usage.windows[0].percent == 10.0 and active.waiting and active.error is None
    uuid = active.account.uuid
    assert usage_cache.get(uuid).wait_until == clock["t"] + 120
    reads_of_active = endpoint.reads.count("a")
    clock["t"] += 60
    overview.collect(two, accounts, endpoint, force=True)  # Update, clicked, still waits for this one
    assert endpoint.reads.count("a") == reads_of_active
    clock["t"] += 61
    overview.collect(two, accounts, endpoint)
    assert usage_cache.get(uuid).wait_until == clock["t"] + 240
    for _ in range(5):
        clock["t"] = usage_cache.get(uuid).wait_until + 1
        overview.collect(two, accounts, endpoint)
    assert usage_cache.get(uuid).wait_until - clock["t"] == usage_cache.LONGEST_WAIT_SECONDS
    endpoint.refuse, endpoint.percent = False, 33.0
    clock["t"] = usage_cache.get(uuid).wait_until + 1
    active = next(i for i in overview.collect(two, accounts, endpoint) if i.active)
    assert active.usage.windows[0].percent == 33.0 and not active.waiting
    assert usage_cache.get(uuid).refusals == 0


def test_a_refusal_with_no_figures_says_when_it_tries_again(two, clock):
    endpoint = Endpoint()
    endpoint.refuse = True
    items = overview.collect(two, AccountStore.load().accounts, endpoint)
    assert all(i.usage is None and "Trying again in" in i.error for i in items)
