"""Sampling source adapters. Each owns its frame, its evidence extraction and its stability check.

Contract for every adapter:
1. ``frame(root)`` reads metadata only and raises on a scan failure; it never returns a smaller population.
2. ``collect(...)`` returns events with record positions 1..N in a deterministic order and stable locators.
3. ``collect(...)`` proves the evidence did not change while it was read, in the way its store allows.
4. Failures raise ``OSError``/``ValueError``; the sampler keeps the case in the denominator as unavailable.
"""

from collections import Counter
from contextlib import closing
from dataclasses import dataclass, field
import os
from pathlib import Path
import sqlite3

import cursor_store
import opencode_store
import pi_store
from session_analysis import codex_transcript_evidence
from session_browsing import connect, source_key
from session_providers import codex_file_record, codex_filename_id, read_codex_transcript
from session_replay import CLAUDE_CODE, Event, _parse, json_text, read_source
from vault_io import digest


@dataclass(frozen=True)
class Frame:
    identities: dict[str, list[str]]
    exclusions: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class SourceEvidence:
    native_id: str
    source_key: str
    revision: str
    events: list[Event]
    diagnostics: list[str]
    record_extent: int


def raise_scan_error(error):
    raise error


class _JsonlArchive:
    """One JSONL file per session; stability is proven by an unchanged file stat."""

    provider = ''

    def identify(self, root: Path, folder: Path, path: Path, relative: str) -> str | None:
        raise NotImplementedError

    def read(self, root: Path, path: Path, identity: str, max_bytes: int) -> SourceEvidence:
        raise NotImplementedError

    def frame(self, root: Path) -> Frame:
        """Freeze filenames only. A scan failure must not look like a small population."""
        root = root.resolve(strict=True)
        if not root.is_dir():
            raise ValueError(f'{self.provider} archive is not a directory')
        identities = {}
        for folder, directories, files in root.walk(on_error=raise_scan_error):
            directories[:] = [name for name in directories
                              if not (folder / name).is_symlink() and not (folder / name).is_junction()]
            for name in files:
                path = folder / name
                if path.suffix != '.jsonl' or path.is_symlink() or path.is_dir():
                    continue
                relative = path.relative_to(root).as_posix()
                identity = self.identify(root, folder, path, relative)
                if identity is not None:
                    identities.setdefault(identity, []).append(relative)
        return Frame({key: sorted(identities[key]) for key in sorted(identities)})

    def collect(self, root: Path, identity: str, paths: list[str], max_bytes: int) -> SourceEvidence:
        path = (root / paths[0]).resolve(strict=True)
        if not path.is_relative_to(root):
            raise ValueError('Selected path is outside the configured archive')
        before = path.stat()
        if before.st_size > max_bytes:
            raise ValueError('Source exceeds the replay byte limit')
        evidence = self.read(root, path, identity, max_bytes)
        after = path.stat()
        if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
            raise ValueError('Source changed during collection')
        return evidence


class ClaudeCodeAdapter(_JsonlArchive):
    provider = 'claude'

    def identify(self, root, folder, path, relative):
        # Claude's dashboard identity includes the source path, including native subagents.
        return None if folder == root else relative

    def read(self, root, path, identity, max_bytes):
        raw = read_source(path)
        events, diagnostics, records = _parse(raw, CLAUDE_CODE)
        native_id = path.stem
        return SourceEvidence(native_id, digest(json_text([self.provider, os.path.normcase(str(path)), native_id])),
                              digest(raw), events, diagnostics, records)


class CodexAdapter(_JsonlArchive):
    provider = 'codex'

    def identify(self, root, folder, path, relative):
        return codex_filename_id(path) if path.name.startswith('rollout-') else None

    def read(self, root, path, identity, max_bytes):
        record = codex_file_record(root, path)
        transcript = read_codex_transcript(record, max_bytes=max_bytes)
        revision, events, diagnostics, records = codex_transcript_evidence(transcript, identity)
        return SourceEvidence(record.session_id, record.source_key, revision, events, diagnostics, records)


class PiAdapter(_JsonlArchive):
    provider = 'pi'

    def identify(self, root, folder, path, relative):
        return relative

    def read(self, root, path, identity, max_bytes):
        raw = read_source(path)
        session = pi_store.parse(raw, pi_store.filename_id(path))
        return SourceEvidence(session.session_id, source_key(self.provider, path, session.session_id), digest(raw),
                              list(session.events), list(session.diagnostics), session.record_extent)


class CursorAdapter:
    """All conversations share one live SQLite store, so a file stat cannot prove stability.

    Each read happens inside one read transaction (``connect`` issues ``BEGIN``), and the revision is
    derived from content-addressed blob hashes (agent log) or the ordered bubble values (UI history).
    """

    provider = 'cursor'

    def frame(self, root: Path) -> Frame:
        path = Path(root).resolve(strict=True)
        if not path.is_file():
            raise ValueError('cursor store is not a database file')
        try:
            with closing(connect(path)) as db:
                headers = cursor_store.list_conversations(db)
        except sqlite3.Error as error:
            raise ValueError(f'cursor store unreadable: {error}') from error
        identities = {h.composer_id: [path.name] for h in headers if h.format in cursor_store.SAMPLED_FORMATS}
        excluded = Counter(h.format for h in headers)
        return Frame(dict(sorted(identities.items())),
                     {label: excluded[label] for label in cursor_store.EXCLUDED_FORMATS})

    def collect(self, root: Path, identity: str, paths: list[str], max_bytes: int) -> SourceEvidence:
        path = Path(root).resolve(strict=True)
        try:
            with closing(connect(path)) as db:
                conversation = cursor_store.read_conversation(db, identity, max_bytes=max_bytes)
        except sqlite3.Error as error:
            raise ValueError(f'cursor store unreadable: {error}') from error
        return SourceEvidence(identity, source_key(self.provider, path, identity), conversation.revision,
                              list(conversation.events), list(conversation.diagnostics), conversation.record_extent)



class OpencodeAdapter:
    """Every session shares one live SQLite store, so a file stat cannot prove stability.

    Each read happens inside one read transaction, and the revision is derived from the ordered
    transcript records that were read.
    """

    provider = 'opencode'

    def frame(self, root: Path) -> Frame:
        path = Path(root).resolve(strict=True)
        if not path.is_file():
            raise ValueError('opencode store is not a database file')
        try:
            with closing(connect(path)) as db:
                headers = opencode_store.list_sessions(db)
        except sqlite3.Error as error:
            raise ValueError(f'opencode store unreadable: {error}') from error
        identities = {h.session_id: [path.name] for h in headers if h.record_count}
        return Frame(dict(sorted(identities.items())), {opencode_store.EXCLUDED_EMPTY: len(headers) - len(identities)})

    def collect(self, root: Path, identity: str, paths: list[str], max_bytes: int) -> SourceEvidence:
        path = Path(root).resolve(strict=True)
        try:
            with closing(connect(path)) as db:
                session = opencode_store.read_session(db, identity, max_bytes=max_bytes)
        except sqlite3.Error as error:
            raise ValueError(f'opencode store unreadable: {error}') from error
        return SourceEvidence(identity, source_key(self.provider, path, identity), session.revision,
                              list(session.events), list(session.diagnostics), session.record_extent)


ADAPTERS = {adapter.provider: adapter
            for adapter in (ClaudeCodeAdapter(), CodexAdapter(), CursorAdapter(), OpencodeAdapter(), PiAdapter())}
