"""Run browser work in a separate thread.

Playwright's sync API runs an event loop in its thread, and Django refuses ORM
calls from a thread with a running event loop. Keeping all browser work in its
own thread lets the worker save results to the database as they arrive.
"""

from __future__ import annotations

import queue
import threading
from collections.abc import Callable, Iterator
from typing import Any

_DONE = object()


def call_in_thread(func: Callable[[], Any]) -> Any:
    """Run *func* in a fresh thread and return its result (re-raising its error)."""
    box: dict[str, Any] = {}

    def target() -> None:
        try:
            box["result"] = func()
        except BaseException as exc:  # re-raised in the caller
            box["error"] = exc

    thread = threading.Thread(target=target, name="anvil-browser", daemon=True)
    thread.start()
    thread.join()
    if "error" in box:
        raise box["error"]
    return box.get("result")


def stream_from_thread(producer: Callable[[Callable[[Any], None]], None]) -> Iterator[Any]:
    """Run *producer(emit)* in a thread and yield every value it emits, as it emits it."""
    channel: queue.Queue = queue.Queue()
    errors: list[BaseException] = []

    def target() -> None:
        try:
            producer(channel.put)
        except BaseException as exc:
            errors.append(exc)
        finally:
            channel.put(_DONE)

    thread = threading.Thread(target=target, name="anvil-browser", daemon=True)
    thread.start()
    while True:
        item = channel.get()
        if item is _DONE:
            break
        yield item
    thread.join()
    if errors:
        raise errors[0]
