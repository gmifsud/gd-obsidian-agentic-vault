"""Tests for cataloguing Obsidian Copilot and multi-harness conversations."""

import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from session_catalogue import catalogue_copilot_conversations, catalogue_records  # noqa: E402
from session_providers import SessionRecord  # noqa: E402
from vault_layout import CONFIG_FILENAME, VaultLayout  # noqa: E402

CONVERSATION = """---
epoch: 1784789741044
modelKey: kimi-k2.7-code|github-copilot
topic: "Render Obsidian URL"
tags:
  - copilot-conversation
---

**user**: How do I open this URI?

**ai**: Use the Obsidian URI scheme.
"""

SKILL = """---
name: json-canvas
---

# A plugin skill, not a conversation
"""


def _vault(tmp_path: Path) -> VaultLayout:
    root = tmp_path / "vault"
    for directory in ("00_MOCs", "35_Sessions", "copilot/copilot-conversations", "copilot/skills/json-canvas"):
        (root / directory).mkdir(parents=True)
    (root / "00_MOCs" / "Sessions_MOC.md").write_text(
        "# Sessions\n\n## Static Agent Index\n", encoding="utf-8"
    )
    (root / "copilot" / "skills" / "json-canvas" / "SKILL.md").write_text(SKILL, encoding="utf-8")
    layout = {
        "directories": {
            "00_MOCs": {"zone": "right", "agent_writable": True, "moc": None},
            "35_Sessions": {"zone": "right", "agent_writable": True, "moc": "Sessions_MOC.md"},
        },
        "unmanaged": ["copilot"],
        "system_files": {"required": {"SOUL.md": {"agent_writable": False}}, "optional": {}},
    }
    (root / "SOUL.md").write_text("x", encoding="utf-8")
    (root / CONFIG_FILENAME).write_text(yaml.safe_dump({"layout": layout}), encoding="utf-8")
    return VaultLayout.load(root)


def _write_conversation(root: Path, name: str = "chat.md", text: str = CONVERSATION) -> None:
    (root / "copilot" / "copilot-conversations" / name).write_text(text, encoding="utf-8")


def test_writes_a_short_note_and_leaves_the_transcript_in_place(tmp_path):
    layout = _vault(tmp_path)
    _write_conversation(layout.root)

    result = catalogue_copilot_conversations(layout)

    assert len(result.written) == 1
    note = result.written[0].read_text(encoding="utf-8")
    assert "type: harness-session" in note
    assert "source: copilot/copilot-conversations/chat.md" in note
    assert "How do I open this URI?" not in note
    assert (layout.root / "copilot" / "copilot-conversations" / "chat.md").read_text(encoding="utf-8") == CONVERSATION
    assert "[[Copilot - Render Obsidian URL]]" in (layout.root / "00_MOCs" / "Sessions_MOC.md").read_text(encoding="utf-8")
    assert not list((layout.root / "copilot" / "skills").rglob("Copilot*"))


def test_a_second_run_skips_the_conversation(tmp_path):
    layout = _vault(tmp_path)
    _write_conversation(layout.root)
    catalogue_copilot_conversations(layout)

    again = catalogue_copilot_conversations(layout)

    assert again.written == []
    assert again.skipped == ["copilot/copilot-conversations/chat.md"]


def test_a_skill_note_is_not_catalogued(tmp_path):
    layout = _vault(tmp_path)

    result = catalogue_copilot_conversations(layout)

    assert result.written == []
    assert list((layout.root / "35_Sessions").glob("*.md")) == []


def test_refresh_refuses_alias_edits_that_would_change_human_fields():
    import pytest
    from session_catalogue import update_catalogue_fields
    for front in ('custom: &owner old\nsource_revision: *owner\n',
                  'source_revision: &owner old\ncustom: *owner\n'):
        with pytest.raises(ValueError, match='Anchored/aliased'):
            update_catalogue_fields('---\n' + front + '---\nHuman body\n', {'source_revision': 'new'})


def test_invalid_frontmatter_is_reported_and_skipped(tmp_path):
    layout = _vault(tmp_path)
    _write_conversation(layout.root, "broken.md", "---\ntopic: *Summary:** broken\n---\n")

    result = catalogue_copilot_conversations(layout)

    assert result.written == []
    assert result.problems
    assert "broken.md" in result.problems[0]


def test_catalogue_records_writes_multi_provider_notes_and_deduplicates_by_session_id(tmp_path):
    layout = _vault(tmp_path)
    records = [
        SessionRecord(
            provider="claude",
            session_id="abc-111",
            project="gd-obsidian-agentic-vault",
            topic="Refactor Vault Layout",
            model="claude-sonnet-4",
            started_at="2026-11-14T10:00:00Z",
            last_modified="2026-11-14T10:30:00Z",
            message_count=12,
            size_bytes=4096,
            source_path="C:/Users/test/.claude/projects/abc-111.jsonl",
        )
    ]

    first = catalogue_records(layout, records)
    assert len(first.written) == 1
    assert first.written[0].name == "Claude - Refactor Vault Layout.md"
    text = first.written[0].read_text(encoding="utf-8")
    assert "harness: claude" in text
    assert "session_id: abc-111" in text
    assert "distilled: false" in text
    assert "[[Claude - Refactor Vault Layout]]" in (layout.root / "00_MOCs" / "Sessions_MOC.md").read_text(encoding="utf-8")

    second = catalogue_records(layout, records)
    assert second.written == []
    assert len(second.skipped) == 1


def _record(**fields):
    base = dict(provider="opencode", session_id="ses-1", project="D:/synthetic", topic="Ledger check", model="synthetic-model",
                started_at="2026-12-01T10:00:00Z", last_modified="2026-12-01T10:30:00Z", message_count=5, size_bytes=0,
                source_path="C:/stores/opencode.db", source_scope="c:\\stores\\opencode.db")
    return SessionRecord(**{**base, **fields})


def test_note_records_model_provider_tokens_and_cost(tmp_path):
    layout = _vault(tmp_path)
    record = _record(model_provider="anthropic, kilo", tokens_input=100, tokens_output=20, tokens_cache_read=300,
                     tokens_cache_write=0, cost_usd=1.25)
    note, = catalogue_records(layout, [record]).written
    text = note.read_text(encoding="utf-8")
    front = yaml.safe_load(text.split("---\n", 2)[1])
    assert note.name == "opencode - Ledger check.md"
    assert (front["model_provider"], front["tokens_input"], front["tokens_output"], front["tokens_cache_read"],
            front["tokens_cache_write"], front["cost_usd"]) == ("anthropic, kilo", 100, 20, 300, 0, 1.25)
    assert "- **Model provider:** anthropic, kilo" in text and "- **Cost (USD):** 1.25" in text
    assert "- **Tokens:** input 100, output 20, cache read 300, cache write 0" in text
    assert catalogue_records(layout, [record]).skipped == [record.source_path]


def test_a_store_without_usage_reports_it_as_unknown_and_a_refresh_adds_the_fields(tmp_path):
    layout = _vault(tmp_path)
    note, = catalogue_records(layout, [_record()]).written
    text = note.read_text(encoding="utf-8")
    front = yaml.safe_load(text.split("---\n", 2)[1])
    assert front["cost_usd"] is None and front["tokens_input"] is None and front["model_provider"] == ""
    assert "- **Cost (USD):** unknown" in text and "- **Tokens:** unknown" in text
    note.write_text(text + "\nHuman remark\n", encoding="utf-8")
    updated, = catalogue_records(layout, [_record(tokens_input=7, tokens_output=3, cost_usd=0.5)]).updated
    refreshed = updated.read_text(encoding="utf-8")
    front = yaml.safe_load(refreshed.split("---\n", 2)[1])
    assert (front["tokens_input"], front["cost_usd"], front["tokens_cache_read"]) == (7, 0.5, None)
    assert refreshed.endswith("\nHuman remark\n") and "- **Cost (USD):** unknown" in refreshed


def test_note_records_cost_by_provider_and_a_refresh_adds_it(tmp_path):
    layout = _vault(tmp_path)
    note, = catalogue_records(layout, [_record(cost_usd=1.85)]).written
    assert yaml.safe_load(note.read_text(encoding="utf-8").split("---\n", 2)[1])["cost_by_provider"] == ""
    split = _record(cost_usd=1.85, cost_by_provider=(("anthropic", 1.6), ("kilo", 0.25)))
    updated, = catalogue_records(layout, [split]).updated
    assert yaml.safe_load(updated.read_text(encoding="utf-8").split("---\n", 2)[1])["cost_by_provider"] == "anthropic 1.6, kilo 0.25"
    fresh = _vault(tmp_path / "fresh")
    text = catalogue_records(fresh, [split]).written[0].read_text(encoding="utf-8")
    assert "- **Cost by provider (USD):** anthropic 1.6, kilo 0.25" in text


def test_a_session_with_no_conversation_gets_no_note_and_is_counted(tmp_path):
    layout = _vault(tmp_path)
    empty = _record(session_id="ses-empty", parse_status="metadata-only")
    result = catalogue_records(layout, [empty, _record()])
    assert [note.name for note in result.written] == ["opencode - Ledger check.md"]
    assert result.empty == [empty.source_key] and not result.problems
    assert len(list((layout.root / "35_Sessions").glob("*.md"))) == 1


def test_a_backtick_in_the_topic_stays_out_of_the_note_name_and_index_link(tmp_path):
    layout = _vault(tmp_path)
    note, = catalogue_records(layout, [_record(topic="Allow `chore: update` as input")]).written
    assert note.name == "opencode - Allow chore update as input.md"
    assert "[[opencode - Allow chore update as input]]" in (layout.root / "00_MOCs" / "Sessions_MOC.md").read_text(encoding="utf-8")
