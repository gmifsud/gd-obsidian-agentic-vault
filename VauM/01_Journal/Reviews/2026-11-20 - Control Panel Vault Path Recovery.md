---
title: Control Panel Vault Path Recovery
type: implementation-evidence
date: 2026-11-20
status: verified
tags: [vaum, control-panel]
---

The Control Panel returned HTTP 500 for `/api/layout` because its default pointed to the absent `vault/` directory. The current layout is in `VauM/vault.config.yaml`.

Set `VAULT_PATH=D:/Repos/gd-obsidian-agentic-vault/VauM` in the repository's ignored `.env`. Restarted the port 7001 listener with Gregory's approval using `node server.js` from `frontend/`.

- The Engine loaded the `VauM` layout from `.env`.
- `/api/layout`, `/api/status`, `/api/files` and `/api/lifecycle/capabilities` returned HTTP 200.
- `/api/status` reported `D:\Repos\gd-obsidian-agentic-vault\VauM` and `/api/files` returned 63 files.
