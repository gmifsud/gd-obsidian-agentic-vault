import express from 'express';
import { allowsLocalAnalysis } from './analysisAccess.js';
import { engineCall, lifecycleError } from './lifecycle.js';

const actions = new Set(['models', 'preview', 'quote', 'start', 'history', 'status', 'review', 'delete']);
const sampleActions = new Set(['list', 'summary', 'case', 'create', 'save']);
const active = new Set(['queued', 'running']);
const WORK_TIMEOUT_MS = 8 * 60 * 1000;

export function sessionAnalysisRouter(vaultRoot) {
  const router = express.Router();
  let running = false;
  let requested = false;

  function wake() {
    requested = true;
    if (running) return;
    running = true;
    void drain();
  }

  async function drain() {
    try {
      while (requested) {
        requested = false;
        const outcome = await engineCall('analysis_work', {}, vaultRoot, WORK_TIMEOUT_MS);
        requested ||= outcome.processed;
      }
    } catch {
      // A later status request can recover an interrupted worker. Keep evidence out of logs.
      console.error('[Session Analysis] Background worker stopped.');
    } finally {
      running = false;
    }
  }

  router.use((req, res, next) => {
    res.set('Cache-Control', 'no-store');
    if (!allowsLocalAnalysis(req)) return res.status(403).json({ error: 'Session analysis requires the local dashboard.' });
    if (!req.is('application/json')) return res.status(415).json({ error: 'Analysis requires a JSON request.' });
    next();
  });
  router.post('/samples/:action', async (req, res) => {
    const action = req.params.action;
    if (!sampleActions.has(action)) return res.status(404).json({ error: 'Unknown sample action.' });
    try {
      res.json(await engineCall(`sample_${action}`, req.body, vaultRoot));
    } catch (error) {
      lifecycleError(res, error);
    }
  });
  router.post('/:action', async (req, res) => {
    if (!actions.has(req.params.action)) return res.status(404).json({ error: 'Unknown analysis action.' });
    const action = req.params.action;
    try {
      const result = await engineCall(`analysis_${action}`, req.body, vaultRoot);
      if (((action === 'start' || action === 'status') && active.has(result.state))
        || (action === 'history' && result.runs.some(run => active.has(run.state)))) {
        // Polling an active worker needs no additional child process.
        if (action === 'start' || !running) wake();
      }
      res.status(action === 'start' ? 202 : 200).json(result);
    } catch (error) {
      lifecycleError(res, error);
    }
  });
  return router;
}
