"""The shared poll of the change events, with a stand-in for the store and without a web app."""

from __future__ import annotations

import asyncio
import logging
import threading
import time

import pytest

pytest.importorskip("fastapi")

from waypoint.adapters.web._sse import ChangeEvents
from waypoint.domain.decisions import DecisionError, Request

from tests.tools.waypoint.adapters.web.conftest import (
    WAIT_SECONDS,
    in_event_loop,
    runs_on_event_loop,
    until,
    until_no_other_task,
)

POLL = 0.02
# A timer of an event loop can fire some milliseconds early.
EARLY = 0.9
# What a slow machine may add to the whole of some intervals. It is less than these intervals themselves for
# the longest poll, so that a poll at half the speed is too late.
SLACK = 0.5


class UnknownFault(Exception):
    """An error that no code outside this module knows."""


def make_request(name, revision=1, title="Colour"):
    return Request(
        id=name,
        terminal=None,
        title=title,
        messages=["Which one?"],
        created=1,
        revision=revision,
        state="pending",
        reply=None,
        project=None,
        answered=None,
    )


class FakeStore:
    """A pending list that counts its reads, and that can change, fail or block."""

    def __init__(self, *pending):
        self.pending = list(pending)
        self.error = None
        self.starts = []
        self.on_loop = []
        self.gate = None

    @property
    def reads(self):
        return len(self.starts)

    def block(self):
        """Block each read that starts from now on, until the test sets the event."""
        self.gate = threading.Event()
        return self.gate

    def read(self):
        """Give the state at the start of the read, also when the read is blocked for a while."""
        pending, error, gate = list(self.pending), self.error, self.gate
        self.on_loop.append(runs_on_event_loop())
        self.starts.append(time.monotonic())
        if gate is not None:
            gate.wait(WAIT_SECONDS)
        if error is not None:
            raise error
        return pending

    async def next_polls(self):
        """Wait until the poll has read and compared the present state."""
        count = self.reads + 3
        await until(lambda: self.reads >= count)


class Visitor:
    """A client in a task of its own, so that a test can cancel its join."""

    def __init__(self, changes):
        self.client = None
        self._leave = asyncio.Event()
        self.task = asyncio.create_task(self._visit(changes))

    async def _visit(self, changes):
        async with changes.client() as self.client:
            await self._leave.wait()

    async def joined(self):
        await until(lambda: self.client is not None)
        return self.client

    async def leave(self):
        self._leave.set()
        await asyncio.wait_for(self.task, WAIT_SECONDS)

    async def cancel(self):
        self.task.cancel()
        await asyncio.wait([self.task], timeout=WAIT_SECONDS)
        assert self.task.cancelled()


async def take(client):
    """Wait for topics, and take them as a stream does."""
    await asyncio.wait_for(client.wake.wait(), WAIT_SECONDS)
    client.wake.clear()
    topics = set(client.topics)
    client.topics.clear()
    return topics


def is_quiet(client):
    return client.topics == set() and not client.wake.is_set()


def fault_records(caplog):
    return [record for record in caplog.records if record.name == "waypoint.adapters.web._sse"]


class TestNotify:
    @in_event_loop
    async def test_each_client_gets_all_topics_once(self):
        changes = ChangeEvents(FakeStore().read, 60)
        async with changes.client() as first, changes.client() as second:
            assert is_quiet(first)
            assert is_quiet(second)

            # An iterator gives its topics only once.
            changes.notify(iter(["inbox", "agents"]))

            assert await take(first) == {"inbox", "agents"}
            assert await take(second) == {"inbox", "agents"}
            assert is_quiet(first)

    @in_event_loop
    async def test_topics_are_joined_until_their_client_takes_them(self):
        changes = ChangeEvents(FakeStore().read, 60)
        async with changes.client() as quick, changes.client() as slow:
            changes.notify(["inbox"])
            assert await take(quick) == {"inbox"}
            changes.notify(["agents"])
            changes.notify(["agents"])

            assert await take(quick) == {"agents"}
            assert await take(slow) == {"inbox", "agents"}

    @in_event_loop
    async def test_client_that_left_gets_nothing(self):
        changes = ChangeEvents(FakeStore().read, 60)
        async with changes.client() as staying:
            async with changes.client() as leaving:
                pass
            changes.notify(["inbox"])

            assert await take(staying) == {"inbox"}
            assert is_quiet(leaving)
        changes.notify(["inbox"])
        assert is_quiet(staying)


class TestPollDifference:
    @pytest.mark.parametrize(
        "pending",
        [
            pytest.param([], id="all gone"),
            pytest.param([make_request("a")], id="last gone"),
            pytest.param([make_request("b")], id="first gone"),
            pytest.param([make_request("a"), make_request("b"), make_request("c")], id="one more"),
            pytest.param([make_request("a"), make_request("bb")], id="other id"),
            pytest.param([make_request("a", 2), make_request("b")], id="new revision of the first"),
            pytest.param([make_request("a"), make_request("b", 2)], id="new revision of the last"),
        ],
    )
    @in_event_loop
    async def test_difference_sends_inbox_once(self, pending):
        store = FakeStore(make_request("a"), make_request("b"))
        async with ChangeEvents(store.read, POLL).client() as client:
            await store.next_polls()
            assert is_quiet(client)

            store.pending = pending

            assert await take(client) == {"inbox"}
            await store.next_polls()
            assert is_quiet(client)

    @in_event_loop
    async def test_first_request_of_an_empty_store_sends_inbox(self):
        store = FakeStore()
        async with ChangeEvents(store.read, POLL).client() as client:
            await store.next_polls()
            assert is_quiet(client)

            store.pending = [make_request("a")]

            assert await take(client) == {"inbox"}

    @in_event_loop
    async def test_other_order_or_title_is_no_difference(self):
        store = FakeStore(make_request("a"), make_request("b", 2))
        async with ChangeEvents(store.read, POLL).client() as client:
            store.pending = [make_request("b", 2, title="Size"), make_request("a")]
            await store.next_polls()
            assert is_quiet(client)

            # The same ids and the same revisions, but in other pairs.
            store.pending = [make_request("a", 2), make_request("b")]
            assert await take(client) == {"inbox"}

    @in_event_loop
    async def test_each_later_revision_of_the_same_request_sends_inbox(self):
        store = FakeStore(make_request("a"), make_request("b", 2))
        async with ChangeEvents(store.read, POLL).client() as client:
            for revision in (3, 4, 5, 12):
                store.pending = [make_request("a"), make_request("b", revision)]
                assert await take(client) == {"inbox"}
                await store.next_polls()
                assert is_quiet(client)


class TestPollLife:
    @pytest.mark.parametrize("poll_seconds", [0.05, 0.2])
    @in_event_loop
    async def test_two_clients_cause_one_read_each_interval(self, poll_seconds):
        store = FakeStore()
        changes = ChangeEvents(store.read, poll_seconds)
        async with changes.client():
            await asyncio.sleep(poll_seconds / 2)
            async with changes.client():
                await until(lambda: store.reads >= 5)

        # A read for each client, or at each join, would come sooner after the one before it.
        assert min(end - begin for begin, end in zip(store.starts, store.starts[1:])) >= poll_seconds * EARLY
        assert store.starts[4] - store.starts[0] < 4 * poll_seconds + SLACK
        assert not any(store.on_loop)

    @in_event_loop
    async def test_poll_stops_after_the_last_client_leaves_and_starts_again(self):
        store = FakeStore(make_request("a"))
        changes = ChangeEvents(store.read, POLL)
        first, second = Visitor(changes), Visitor(changes)
        await first.joined()
        await second.joined()

        await first.leave()
        await store.next_polls()
        await second.leave()
        await until_no_other_task()
        reads = store.reads
        await asyncio.sleep(5 * POLL)
        assert store.reads == reads

        # The change without a client is part of the start value of the next one.
        store.pending = [make_request("b")]
        async with changes.client() as client:
            await store.next_polls()
            assert is_quiet(client)
            store.pending = [make_request("c")]
            assert await take(client) == {"inbox"}
        await until_no_other_task()

    @in_event_loop
    async def test_client_that_fails_is_gone(self):
        changes = ChangeEvents(FakeStore().read, POLL)

        with pytest.raises(OSError, match="connection lost"):
            async with changes.client():
                raise OSError("connection lost")

        await until_no_other_task()


class TestBlockedRead:
    @in_event_loop
    async def test_waiting_client_gets_its_poll_when_the_first_join_is_cancelled(self):
        store = FakeStore(make_request("a"))
        changes = ChangeEvents(store.read, POLL)
        gate = store.block()
        first = Visitor(changes)
        await until(lambda: store.reads == 1)
        waiting = Visitor(changes)
        await asyncio.sleep(0)
        store.gate = None

        await first.cancel()
        # The read of the first client is still blocked.
        client = await waiting.joined()
        assert first.client is None
        gate.set()
        await store.next_polls()
        assert is_quiet(client)
        store.pending = [make_request("b")]
        assert await take(client) == {"inbox"}

        # A first client that is still counted would keep the poll alive.
        await waiting.leave()
        await until_no_other_task()

    @in_event_loop
    async def test_client_that_is_cancelled_while_it_waits_is_gone(self):
        store = FakeStore()
        changes = ChangeEvents(store.read, POLL)
        gate = store.block()
        first = Visitor(changes)
        await until(lambda: store.reads == 1)
        waiting = Visitor(changes)
        await asyncio.sleep(0)

        await waiting.cancel()
        store.gate = None
        gate.set()
        client = await first.joined()
        store.pending = [make_request("a")]
        assert await take(client) == {"inbox"}

        await first.leave()
        await until_no_other_task()

    @in_event_loop
    async def test_only_client_that_is_cancelled_in_its_first_read_leaves_no_poll(self):
        store = FakeStore()
        gate = store.block()
        visitor = Visitor(ChangeEvents(store.read, POLL))
        await until(lambda: store.reads == 1)

        await visitor.cancel()
        gate.set()

        await until_no_other_task()
        await asyncio.sleep(5 * POLL)
        assert store.reads == 1

    @in_event_loop
    async def test_result_of_a_read_that_outlived_its_clients_is_dropped(self):
        store = FakeStore(make_request("old"))
        changes = ChangeEvents(store.read, POLL)
        last = Visitor(changes)
        await last.joined()
        gate = store.block()
        reads = store.reads
        await until(lambda: store.reads > reads)

        await last.leave()
        store.gate, store.pending = None, [make_request("new")]
        async with changes.client() as client:
            gate.set()
            await store.next_polls()
            assert is_quiet(client)
            store.pending = [make_request("newer")]
            assert await take(client) == {"inbox"}
        await until_no_other_task()


class TestFailingStore:
    @pytest.mark.parametrize(
        "error",
        [
            DecisionError("The store is damaged."),
            RuntimeError("not expected"),
            KeyError("revision"),
            OSError("disk"),
            ValueError("no number"),
            UnknownFault("new"),
        ],
        ids=repr,
    )
    @in_event_loop
    async def test_failure_and_recovery_each_send_inbox(self, caplog, error):
        store = FakeStore(make_request("a"))
        async with ChangeEvents(store.read, POLL).client() as client:
            for faults in (1, 2):
                store.error = error
                assert await take(client) == {"inbox"}
                await store.next_polls()
                assert is_quiet(client)
                records = fault_records(caplog)
                assert [(record.levelno, record.exc_info[1]) for record in records] == [(logging.ERROR, error)] * faults

                # The list is the same as before the failure.
                store.error = None
                assert await take(client) == {"inbox"}
                await store.next_polls()
                assert is_quiet(client)

        assert len(fault_records(caplog)) == 2

    @in_event_loop
    async def test_other_error_in_a_lasting_fault_is_no_new_record(self, caplog):
        store = FakeStore()
        async with ChangeEvents(store.read, POLL).client() as client:
            store.error = DecisionError("The store is damaged.")
            assert await take(client) == {"inbox"}
            store.error = RuntimeError("not expected")
            await store.next_polls()

            assert is_quiet(client)
        assert len(fault_records(caplog)) == 1

    @pytest.mark.parametrize("pending", [[], [make_request("a")]], ids=["empty", "one request"])
    @in_event_loop
    async def test_client_can_join_while_the_store_fails(self, caplog, pending):
        store = FakeStore(*pending)
        store.error = RuntimeError("not expected")
        async with ChangeEvents(store.read, POLL).client() as client:
            await store.next_polls()
            assert is_quiet(client)
            assert [(record.levelno, record.exc_info[1]) for record in fault_records(caplog)] == [
                (logging.ERROR, store.error)
            ]

            store.error = None

            assert await take(client) == {"inbox"}
        assert len(fault_records(caplog)) == 1
