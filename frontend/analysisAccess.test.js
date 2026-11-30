import assert from 'node:assert/strict';
import test from 'node:test';
import { allowsLocalAnalysis } from './analysisAccess.js';

test('analysis accepts only local addresses and loopback hosts with a matching browser origin', () => {
  const request = (address, headers) => ({ socket: { remoteAddress: address }, headers });
  assert(allowsLocalAnalysis(request('::ffff:127.0.0.1', { host: 'localhost:7001', origin: 'http://localhost:7001' })));
  assert(allowsLocalAnalysis(request('::1', { host: '[::1]:3000' })));
  assert(!allowsLocalAnalysis(request('192.168.1.8', { host: 'localhost:7001' })));
  assert(!allowsLocalAnalysis(request('127.0.0.1', { host: 'remote.example:7001' })));
  assert(!allowsLocalAnalysis(request('127.0.0.1', { host: 'localhost:7001', origin: 'http://localhost:3000' })));
  assert(!allowsLocalAnalysis(request('127.0.0.1', { host: 'localhost:7001', 'sec-fetch-site': 'cross-site' })));
});
