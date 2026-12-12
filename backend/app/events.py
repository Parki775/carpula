"""In-process event queue.

Same event names as the architecture (trip.posted, price.ready, seat.requested,
rider.accepted). Handlers run on a worker thread so a request never waits on them.
Swapping this for RabbitMQ later only changes publish() and the worker.
"""

import logging
import queue
import threading
from collections import defaultdict
from collections.abc import Callable

log = logging.getLogger("carpula.events")

Handler = Callable[[dict], None]


class EventBus:
    def __init__(self, inline: bool = False) -> None:
        self.inline = inline
        self._handlers: dict[str, list[Handler]] = defaultdict(list)
        self._queue: queue.Queue[tuple[str, dict] | None] = queue.Queue()
        self._worker: threading.Thread | None = None

    def subscribe(self, name: str) -> Callable[[Handler], Handler]:
        def register(fn: Handler) -> Handler:
            self._handlers[name].append(fn)
            return fn

        return register

    def publish(self, name: str, payload: dict) -> None:
        """Call only after the database change it describes is committed."""
        log.info("event %s %s", name, payload)
        if self.inline:
            self._dispatch(name, payload)
        else:
            self._queue.put((name, payload))

    def start(self) -> None:
        if self.inline or self._worker:
            return
        self._worker = threading.Thread(target=self._run, name="carpula-events", daemon=True)
        self._worker.start()

    def stop(self) -> None:
        if self._worker:
            self._queue.put(None)
            self._worker.join(timeout=10)
            self._worker = None

    def _run(self) -> None:
        while (item := self._queue.get()) is not None:
            self._dispatch(*item)

    def _dispatch(self, name: str, payload: dict) -> None:
        for handler in self._handlers[name]:
            try:
                handler(payload)
            except Exception:
                log.exception("handler %s failed for %s", handler.__name__, name)


bus = EventBus()
