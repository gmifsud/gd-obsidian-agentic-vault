export const SESSION_PROVIDERS = ['claude', 'codex', 'cursor', 'gemini', 'kilocode', 'copilot'];
const aliases = { 'kilo': 'kilocode', 'kilo code': 'kilocode', 'claude code': 'claude', 'openai': 'codex', 'obsidian copilot': 'copilot' };

export function sessionRowKey(session) {
  return JSON.stringify([session.provider, session.sourceKey || session.id, session.sourcePath]);
}

export function matchesSession(session, query) {
  const q = query.trim().toLowerCase();
  if (!q) return true;
  const provider = aliases[q] || (SESSION_PROVIDERS.includes(q) ? q : null);
  if (provider) return session.provider === provider;
  return [session.project, session.id, session.topic, session.sourceLabel].some(value => String(value || '').toLowerCase().includes(q));
}
