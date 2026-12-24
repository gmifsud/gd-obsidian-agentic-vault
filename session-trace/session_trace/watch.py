"""One opt-in incremental source scanner per running viewer."""
from contextlib import closing
from datetime import datetime, timezone
from threading import Event, Thread
import sqlite3

from . import discovery, store
from .normalize import label

INTERVAL = 60


class SessionWatch:
    def __init__(self, path, namespace, roots, git_roots=()):
        if not label(namespace) or not roots:
            raise ValueError("Provide a watch namespace and at least one source root")
        self.path = path
        self.namespace = namespace
        self.roots = [(p, root.resolve(strict=True)) for p, root in roots]
        self.git_roots = [root.resolve(strict=True) for root in git_roots]
        if any(not root.is_dir() or path.is_relative_to(root) for _,root in self.roots):
            raise ValueError("Use source directories separate from the index")
        self.previous = None
        self.status = {"state":"starting"}
        self.stop = Event()
        self.thread = Thread(target=self.run, name="session-trace-sync", daemon=True)

    def scan(self):
        files, _ = discovery.inventory(self.roots, self.path)
        stamps = {}
        for file in files:
            meta = file.stat()
            stamps[file] = (meta.st_size, meta.st_mtime_ns, meta.st_ino)
        count = 0
        if stamps != self.previous:
            changed = {f:files[f] for f in files
                       if self.previous is None or self.previous.get(f) != stamps[f]}
            if not self.path.is_file():
                raise OSError("Index unavailable")
            with closing(store.connect(self.path, True)) as db:
                result = store.sync(db, self.namespace, changed, {}, git_roots=self.git_roots)
                count = result["added"]
            self.previous = stamps
        self.status = dict(state="ready", checked=datetime.now(timezone.utc).isoformat())
        return count

    def run(self):
        while not self.stop.is_set():
            try:
                self.scan()
            except (OSError, sqlite3.Error, ValueError, RuntimeError, OverflowError):
                self.status = {"state":"retrying"}
            self.stop.wait(INTERVAL)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stop.set()
        self.thread.join()
