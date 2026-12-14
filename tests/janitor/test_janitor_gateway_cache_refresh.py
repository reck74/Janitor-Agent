"""The gateway's cached-agent message count re-baselines against the real store.

Since v1.0.4 ``GatewayRunner.persistence`` is the storage-interface handle of the
active profile, and ``_refresh_agent_cache_message_count`` must ``await`` its
``aio`` view directly. Wrapping it in ``asyncio.to_thread`` returns an un-awaited
coroutine; the method swallows the resulting error, the count never re-baselines,
and every turn rebuilds the agent (destroying prompt caching). The retired
``gateway-cache-refresh`` touchpoint shipped exactly that, and its sync-stub
test could not see it. This test drives the real store, not a stub.
"""

from __future__ import annotations

import asyncio
import threading
from types import SimpleNamespace


def test_refresh_reads_message_count_through_the_async_store(tmp_path):
    from gateway.run import GatewayRunner
    from persistence.conversation.messages import NewMessage
    from persistence.conversation.sessions import NewSession
    from persistence_assembly import open_persistence, profile_scope

    home = tmp_path / "home"
    home.mkdir()
    with open_persistence(profile_scope(home=home), eager=True) as store:
        store.sessions.create(NewSession(session_id="sid-1", source="telegram"))
        for role in ("user", "assistant", "user"):
            store.messages.append("sid-1", NewMessage(role=role, content="hi"))
        live = store.sessions.get("sid-1").message_count
        assert live == 3

        runner = object.__new__(GatewayRunner)
        # ``persistence`` borrows the session store's handle, as the live gateway does.
        runner.session_store = SimpleNamespace(persistence=store)
        runner._agent_cache_lock = threading.Lock()
        agent = object()
        runner._agent_cache = {"key": (agent, "sig", 1, "sid-1")}

        assert runner.persistence is store
        asyncio.run(runner._refresh_agent_cache_message_count("key", "sid-1"))

        assert runner._agent_cache["key"] == (agent, "sig", live, "sid-1")
