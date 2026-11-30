export const ANALYSIS_PATH = '/api/session-analysis';
const addresses = new Set(['127.0.0.1', '::1', '::ffff:127.0.0.1']);
const localHost = /^(?:localhost|127\.0\.0\.1|\[::1\])(?::\d{1,5})?$/i;

export function allowsLocalAnalysis(req) {
  const { host, origin } = req.headers;
  return addresses.has(req.socket.remoteAddress) && localHost.test(host || '')
    && req.headers['sec-fetch-site'] !== 'cross-site'
    && (!origin || origin === `http://${host}`);
}
