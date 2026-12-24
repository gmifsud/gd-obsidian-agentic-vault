"""Same-origin viewer with a read-only index and a separate review ledger."""
import json
import os
import re
import sqlite3
from contextlib import closing, nullcontext
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import actions, activity, automatic, brief, followups, history, investigate, links, query, store, story

HOST, PORT = "127.0.0.1", 8731
UI = Path(__file__).with_name("ui")
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/reviews.js": ("reviews.js", "text/javascript"),
          "/styles.css": ("styles.css", "text/css")}
PAGE = 60
MAX_REQUEST = 8192
GUIDE = "Using-Session-Trace.md"
FILTERS = ("provider", "repo", "branch", "kind", "role")
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'")


def check(db):
    if db.execute("PRAGMA user_version").fetchone()[0] != store.VERSION:
        raise ValueError("Run sync to update this index before serving")


def api(db, route, data):
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        raise ValueError
    if route == "/api/options":
        options = {}
        for name in ("provider", "repo", "branch"):
            table = "source" if name == "provider" else "session"
            options[name] = [row[0] for row in db.execute(
                f"SELECT DISTINCT {name} FROM {table} WHERE {name} IS NOT NULL ORDER BY {name}")]
        if activity.available(db):
            options["repo"] = [r[0] for r in db.execute("""SELECT DISTINCT a.repo FROM repo_session a
                JOIN session s ON s.key=a.session JOIN source f ON f.id=s.source
                WHERE f.state!='changed' ORDER BY a.repo""")]
        options["states"] = dict(db.execute("SELECT state,count(*) FROM source GROUP BY state"))
        options["pending"] = db.execute("SELECT count(*) FROM pending_links").fetchone()[0]
        return options
    if route == "/api/search":
        offset = int(data.get("offset", "0"))
        mode = data.get("mode", "phrase")
        term = data.get("q", "").strip()
        if not 0 <= offset <= 100000000 or len(term) > 512 or mode not in ("phrase", "literal", "workflow"):
            raise ValueError
        filters = {name: data[name] for name in FILTERS if data.get(name)}
        filters["involvement"] = data.get("involvement", "")
        filters["action"] = data.get("action", "")
        if data.get("day"):
            day = date.fromisoformat(data["day"])
            filters.update(since=f"{day}T00:00:00.000000+00:00",
                           until=f"{day + timedelta(days=1)}T00:00:00.000000+00:00")
        if mode == "workflow" and term:
            try:
                rows = investigate.workflow(db, term, limit=PAGE + 1, offset=offset, **filters)
            except ValueError as exc:
                return dict(rows=[], more=False, page=PAGE, validation=str(exc))
        else:
            rows = query.search(db, term, literal=mode == "literal", limit=PAGE + 1,
                                offset=offset, **filters)
        browse = not term and not any(k in filters for k in ("kind","role","since","until"))
        response = dict(rows=rows[:PAGE], more=len(rows) > PAGE, page=PAGE)
        activity.annotate(db, response, filters.get("repo"), browse)
        return actions.annotate(db, response, filters.get("repo"), filters["action"], browse)
    if route in ("/api/trace", "/api/related"):
        ref = data.get("ref", "")
        if not re.fullmatch("[a-f0-9]{64}", ref):
            raise ValueError
        if route == "/api/related":
            lineage, results = investigate.related(db, ref)
            return dict(lineage=lineage, results=results)
        rows = query.trace(db, ref, 8, 12)
        if not rows:
            return dict(rows=[], links=[])
        def adjacent(row, op):
            return bool(db.execute(f"""SELECT 1 FROM event WHERE session=?
                                     AND (byte,block) {op} (?,?) LIMIT 1""",
                                   (row["session"], row["byte"], row["block"])).fetchone())
        return dict(rows=rows, links=links.connections(db, rows[0]["session"]),
                    activity=activity.evidence(db, rows[0]["session"]),
                    actions=actions.evidence(db, rows[0]["session"]),
                    earlier=adjacent(rows[0], "<"), later=adjacent(rows[-1], ">"))
    raise ValueError


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, body=b"", mime="text/plain"):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def valid_host(self):
        return self.headers.get("Host") == f"{HOST}:{self.server.server_port}"

    def do_GET(self):
        if not self.valid_host() or self.path not in ASSETS:
            return self.send(404)
        name, mime = ASSETS[self.path]
        self.send(200, (UI / name).read_bytes(), mime)

    def do_POST(self):
        if (not self.valid_host() or self.headers.get("Origin") != "http://" + self.headers["Host"]
                or self.headers.get_content_type() != "application/json"):
            return self.send(403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_REQUEST:
                return self.send(413)
            data = json.loads(self.rfile.read(length))
            with closing(store.connect(self.server.database)) as db:
                db.execute("BEGIN")
                check(db)
                if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
                    raise ValueError
                roots = getattr(self.server.watch, "git_roots", ())
                if self.path == "/api/git-history":
                    row = history.fact(db, data, roots)
                    db.rollback()
                    response = history.inspect(row, roots)
                    if response and history.fact(db, data, roots) != row:
                        response = None
                elif self.path == "/api/guide":
                    path = self.server.database.with_name(GUIDE)
                    response = None
                    if (self.server.database.name == "index.sqlite3" and not path.is_symlink()
                            and path.is_file() and path.stat().st_size <= 65536):
                        response = path.read_text(encoding="utf-8-sig")
                elif self.path == "/api/story":
                    if not self.server.local_story:
                        return self.send(403)
                    version = brief.version(self.server.database)
                    if version != data.get("version"):
                        raise followups.Conflict
                    snapshot = brief.read(db, self.server.database, data.get("track",""))
                    if not snapshot:
                        raise ValueError
                elif self.path == "/api/brief":
                    version = brief.version(self.server.database)
                    response = brief.read(db, self.server.database, data.get("track",""),
                                          data.get("mode") == "automatic")
                    if response:
                        response["version"] = version
                        response["localStory"] = self.server.local_story
                elif self.path == "/api/brief-version":
                    response = {"version": brief.version(self.server.database),
                                "localStory": self.server.local_story}
                elif self.path == "/api/generate":
                    response = automatic.generate(db, self.server.database, data)
                elif self.path in ("/api/findings", "/api/review"):
                    response = followups.handle(db, self.server.database, data,
                                                self.path == "/api/review")
                else:
                    response = api(db, self.path, data)
                    if self.path == "/api/trace" and history.enabled(roots):
                        response["gitHistory"] = True
            if self.path == "/api/story":
                response = story.tell(snapshot)
                if version != brief.version(self.server.database):
                    raise followups.Conflict
            if self.path in ("/api/brief","/api/brief-version") and response:
                response["watch"] = self.server.watch.status if self.server.watch else None
            self.send(200, json.dumps(response).encode(), "application/json")
        except followups.Conflict:
            self.send(409)
        except (ValueError, OverflowError, RecursionError):
            self.send(400)
        except (sqlite3.Error, OSError):
            self.send(503)


def server(path, port=PORT):
    with closing(store.connect(path)) as db:
        check(db)
    http = ThreadingHTTPServer((HOST, port), Handler)
    http.database = path
    http.watch = None
    http.local_story = os.getenv("SESSION_TRACE_LOCAL_STORY") == "1"
    return http


def serve(path, watch=None):
    with server(path) as http, (watch or nullcontext()):
        http.watch = watch
        state = "automatic sync" if watch else "manual sync"
        print(f"Session Trace · http://{HOST}:{http.server_port}/ · {state}, local reviews", flush=True)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
