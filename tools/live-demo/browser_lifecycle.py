"""Track individual browser documents without taking ownership of other processes."""
import threading
import time


class BrowserSessions:
    def __init__(self, closed, timeout=120, grace=5, clock=time.monotonic):
        self.closed, self.timeout, self.grace, self.clock = closed, timeout, grace, clock
        self.lock = threading.Lock()
        self.clients, self.departed = {}, {}
        self.seen, self.empty_since = False, None

    @property
    def settings(self):
        return {'version': 1, 'timeout_seconds': self.timeout,
                'close_grace_seconds': self.grace, 'heartbeat_interval_seconds': min(5, self.timeout / 3)}

    @staticmethod
    def validate(client_id):
        if not isinstance(client_id, str) or not 1 <= len(client_id) <= 128 or not all(
                c.isascii() and (c.isalnum() or c in '-_') for c in client_id):
            raise ValueError('Invalid browser client_id')

    def prune(self, now):
        self.clients = {k: v for k, v in self.clients.items() if now - v < self.timeout}
        self.departed = {k: v for k, v in self.departed.items() if now - v < self.timeout}
        if self.seen and not self.clients and self.empty_since is None:
            self.empty_since = now

    def heartbeat(self, client_id):
        self.validate(client_id)
        with self.lock:
            now = self.clock()
            self.prune(now)
            if self.closed.is_set() or client_id in self.departed:
                return False
            self.clients[client_id] = now
            self.seen, self.empty_since = True, None
            return True

    def leave(self, client_id):
        self.validate(client_id)
        with self.lock:
            now = self.clock()
            self.departed[client_id] = now
            self.clients.pop(client_id, None)
            self.seen = True
            self.prune(now)

    def close_if_idle(self):
        with self.lock:
            now = self.clock()
            self.prune(now)
            if self.empty_since is None or now - self.empty_since < self.grace or self.closed.is_set():
                return False
            self.closed.set()
            return True
