import json
import sqlite3
from pathlib import Path
import pytest
from session_browsing import discover, read_record, connect, execute


def cursor_db(path):
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE cursorDiskKV(key TEXT PRIMARY KEY, value TEXT)')
        db.execute('CREATE TABLE composerHeaders(composerId TEXT, value TEXT)')
        composer = {'composerId':'same', 'name':'Synthetic conversation', 'fullConversationHeadersOnly':[
            {'bubbleId':'u', 'type':1}, {'bubbleId':'a', 'type':2}, {'bubbleId':'missing', 'type':2}]}
        for key, value in [('composerData:same', composer), ('bubbleId:same:u', {'type':1,'text':'Question'}),
                           ('bubbleId:same:a', {'type':2,'text':'Answer'})]:
            db.execute('INSERT INTO cursorDiskKV VALUES(?,?)',(key,json.dumps(value)))
        db.execute('INSERT INTO composerHeaders VALUES(?,?)',('metadata-only',json.dumps({'name':'Unavailable body'})))


def kilo_db(path):
    with sqlite3.connect(path) as db:
        db.executescript('''CREATE TABLE session(id TEXT,title TEXT,directory TEXT,time_created INTEGER,time_updated INTEGER);
        CREATE TABLE message(id TEXT,session_id TEXT,time_created INTEGER,data TEXT);
        CREATE TABLE part(id TEXT,session_id TEXT,message_id TEXT,time_created INTEGER,data TEXT);''')
        db.execute('INSERT INTO session VALUES(?,?,?,?,?)',('same','Kilo task','D:/synthetic',1,2))
        for i in reversed(range(35)):
            db.execute('INSERT INTO message VALUES(?,?,?,?)',(str(i),'same',i,json.dumps({'role':'user' if i==0 else 'assistant'})))
            db.execute('INSERT INTO part VALUES(?,?,?,?,?)',(str(i),'same',str(i),i,json.dumps({'type':'text','text':f'Turn {i}'})))


def test_cursor_native_order_missing_bodies_and_read_only(tmp_path):
    path=tmp_path/'cursor.db'; cursor_db(path)
    records, outcomes=discover(['cursor'], [('cursor','Cursor','cursor',path)])
    assert len(records)==2 and outcomes[0]['status']=='complete'
    main=next(r for r in records if r['_native']=='same')
    messages, diagnostics=read_record(main)
    assert [m['content'] for m in messages]==['Question','Answer']
    assert '1 referenced bubbles' in diagnostics[0]
    assert read_record(next(r for r in records if r['_native']=='metadata-only'))[1]
    db=connect(path)
    try:
        with pytest.raises(sqlite3.OperationalError): db.execute('DELETE FROM cursorDiskKV')
    finally: db.close()


def test_kilo_store_identity_order_paging_and_revision(tmp_path, monkeypatch):
    import session_browsing
    a,b=tmp_path/'a.db',tmp_path/'b.db'; kilo_db(a); kilo_db(b)
    sources=[('kilocode','Kilo','kilo',a),('kilocode','Kilo RC','kilo',b)]
    monkeypatch.setattr(session_browsing,'stores',lambda:sources)
    listing=execute('browse_sessions',{'providers':['kilocode']})
    records=listing['sessions']
    assert len({r['id'] for r in records})==2
    first=execute('browse_detail',{'provider':'kilocode','id':records[0]['id']})
    second=execute('browse_detail',{'provider':'kilocode','id':records[0]['id'],'offset':30})
    assert first['messages'][0]['content']=='Turn 0' and first['nextOffset']==30
    assert second['messages'][-1]['content']=='Turn 34' and second['nextOffset'] is None
    assert first['record']['source_revision']==second['record']['source_revision']
    assert not first['qualified']
    with pytest.raises(ValueError): execute('browse_detail',{'provider':'claude','id':records[0]['id']})


def test_claude_metadata_and_cowork_audit_ignore_config(tmp_path):
    desktop,cowork=tmp_path/'desktop',tmp_path/'cowork'; desktop.mkdir();cowork.mkdir()
    (desktop/'sess_one.json').write_text(json.dumps({'sessionId':'one','cliSessionId':'cli','title':'Desktop'}))
    (desktop/'config.json').write_text('{invalid configuration must not be read')
    (cowork/'local_two.json').write_text(json.dumps({'sessionId':'two','title':'Cowork'}))
    (cowork/'local_two').mkdir()
    (cowork/'local_two/audit.jsonl').write_text('\n'.join([json.dumps({'message':{'role':'user','content':'Hello'}}),
        json.dumps({'message':{'role':'assistant','content':[{'type':'text','text':'Answer'},{'type':'tool_use','name':'check'}]}}),'{bad']))
    records,outcomes=discover(['claude'],[('claude','Desktop','desktop',desktop),('claude','Cowork','cowork',cowork)])
    assert len(records)==2 and all(o['status']=='complete' for o in outcomes)
    assert records[0]['parseStatus']=='metadata-only' and read_record(records[0])[0]==[]
    messages,diagnostics=read_record(records[1])
    assert [m['role'] for m in messages]==['user','assistant','tool'] and diagnostics==['Unreadable audit record L3']


def test_missing_and_corrupt_stores_do_not_hide_working_source(tmp_path):
    good,bad=tmp_path/'good.db',tmp_path/'bad.db'; kilo_db(good);bad.write_text('bad sqlite')
    records,outcomes=discover(['kilocode'],[('kilocode','Bad','kilo',bad),('kilocode','Missing','kilo',tmp_path/'absent'),('kilocode','Good','kilo',good)])
    assert len(records)==1 and [o['status'] for o in outcomes]==['error','unavailable','complete']


def test_codex_source_selection_stays_within_discovered_store(tmp_path, monkeypatch):
    from test_native_lifecycle import source
    from session_providers import find_session
    transcript=source(tmp_path)
    original=Path(transcript.record.source_path)
    copy=original.with_name('rollout-2026-11-16T01-00-00-copy.jsonl')
    copy.write_bytes(original.read_bytes())
    monkeypatch.setenv('CODEX_SESSIONS_PATH',str(original.parent))
    with pytest.raises(ValueError,match='ambiguous'):
        find_session('codex',transcript.record.session_id,tmp_path)
    selected=find_session('codex',transcript.record.session_id,tmp_path,source_path=str(copy))
    assert Path(selected.record.source_path)==copy
    with pytest.raises(ValueError):
        find_session('codex',transcript.record.session_id,tmp_path,source_path=str(tmp_path/'outside.jsonl'))
