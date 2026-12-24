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
  assert.equal(SESSION_PROVIDERS.length, 8);
});

test('opencode sessions match by harness and by the model provider that served them', () => {
  const direct = {provider:'opencode', project:'Backend', id:'one', modelProvider:'anthropic', model:'synthetic-model'};
  const gateway = {...direct, id:'two', modelProvider:'kilo'};
  for (const query of ['opencode', 'Open Code']) assert.equal(matchesSession(direct, query), true);
  assert.equal(matchesSession(direct, 'anthropic'), true);
  assert.equal(matchesSession(gateway, 'anthropic'), false);
  assert.equal(matchesSession(gateway, 'synthetic-model'), true);
});
