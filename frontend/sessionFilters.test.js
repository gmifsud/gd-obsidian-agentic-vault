import test from 'node:test';
import assert from 'node:assert/strict';
import { matchesSession, SESSION_PROVIDERS, sessionRowKey } from './sessionFilters.js';

test('source copies with the same native identity have distinct row keys', () => {
  const a = {provider:'codex', id:'same', sourceKey:'same', sourcePath:'store/a.jsonl'};
  assert.notEqual(sessionRowKey(a),sessionRowKey({...a,sourcePath:'store/b.jsonl'}));
});

test('provider queries exclude another provider with a matching project path', () => {
  const claude = {provider:'claude', project:'D:/Repos/kilocode', id:'one'};
  const kilo = {provider:'kilocode', project:'Backend', id:'two'};
  for (const query of ['kilocode', ' Kilo Code ', 'kilo']) {
    assert.equal(matchesSession(claude, query), false);
    assert.equal(matchesSession(kilo, query), true);
  }
  assert.equal(matchesSession(claude, 'repos/kilocode'), true);
  assert.equal(matchesSession(kilo, 'backend'), true);
  assert.equal(SESSION_PROVIDERS.length, 6);
});
