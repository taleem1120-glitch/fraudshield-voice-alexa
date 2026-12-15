"""Persistent, host-local Twilio trial admission and replay accounting."""
from contextlib import contextmanager
import hmac
import os
import stat
import sqlite3
from time import time
from uuid import uuid4


class TrialBudget:
    def __init__(self, path, call_limit, auth_token, connections, lease_seconds):
        self.limit = call_limit
        self.key = auth_token.encode()
        self.connections = connections
        self.lease_seconds = lease_seconds
        if path != ":memory:":
            # The containing directory must be private to the service account.
            with open(path, "ab", opener=self.private_open):
                pass
        self.db = sqlite3.connect(path, isolation_level=None, timeout=0.1)
        try:
            with self.transaction():
                self.db.execute("CREATE TABLE IF NOT EXISTS calls (digest BLOB PRIMARY KEY)")
                self.db.execute("CREATE TABLE IF NOT EXISTS leases (id TEXT PRIMARY KEY, expires REAL)")
                self.db.execute(
                    "CREATE TABLE IF NOT EXISTS config (id INTEGER PRIMARY KEY CHECK(id=1), key_id BLOB NOT NULL, call_limit INTEGER NOT NULL)"
                )
                key_id = hmac.digest(self.key, b"fraudshield-trial-ledger", "sha256")
                self.db.execute("INSERT OR IGNORE INTO config VALUES (1, ?, ?)", (key_id, call_limit))
                stored_key, stored_limit = self.db.execute(
                    "SELECT key_id, call_limit FROM config WHERE id=1"
                ).fetchone()
                if not hmac.compare_digest(stored_key, key_id):
                    raise ValueError("Trial ledger credential mismatch")
                if call_limit != stored_limit:
                    raise ValueError("Trial ledger call limit mismatch")
        except BaseException:
            self.db.close()
            raise

    @staticmethod
    def private_open(path, flags):
        fd = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        status = os.fstat(fd)
        if not stat.S_ISREG(status.st_mode) or status.st_mode & 0o077:
            os.close(fd)
            raise ValueError("Trial ledger must be a private regular file")
        return fd

    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def count_calls(self):
        return self.db.execute("SELECT count(*) FROM calls").fetchone()[0]

    def reserve(self):
        lease = uuid4().hex
        now = time()
        with self.transaction():
            self.db.execute("DELETE FROM leases WHERE expires <= ?", (now,))
            active = self.db.execute("SELECT count(*) FROM leases").fetchone()[0]
            if self.count_calls() >= self.limit or active >= self.connections:
                return None
            self.db.execute("INSERT INTO leases VALUES (?, ?)", (lease, now + self.lease_seconds))
        return lease

    def admit(self, lease, call_sid):
        digest = hmac.digest(self.key, call_sid.lower().encode("ascii"), "sha256")
        with self.transaction():
            valid = self.db.execute(
                "SELECT 1 FROM leases WHERE id=? AND expires>?", (lease, time())
            ).fetchone()
            if not valid or self.count_calls() >= self.limit:
                raise ValueError("Development call rejected")
            inserted = self.db.execute("INSERT OR IGNORE INTO calls VALUES (?)", (digest,))
            if inserted.rowcount != 1:
                raise ValueError("Development call rejected")

    def release(self, lease):
        self.db.execute("DELETE FROM leases WHERE id=?", (lease,))
