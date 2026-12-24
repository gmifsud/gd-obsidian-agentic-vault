---
type: runbook
project: session-trace
date: 2026-12-13
status: locally-verified
---
# session-trace

## What happened in a repository · Phase 3J

1. In Search, choose a repository and leave the query blank. **Initially unverified** reproduces the earlier involvement category. **All actions** is an independent filter. Use **Any involvement** to include newly identified work across the whole repository.
2. Select **Inspected**, **Changed**, **Committed** or **Pushed**. Each filter includes performed and observed evidence. A session can appear in several. **Needs review** includes any unresolved or failed operation, even alongside successful ones.
3. Select a cell to open its call. The evidence panel (Evidence on narrow screens) shows the action time when known, the session event time and the date of local Git verification. **More actions** expands other evidence, including earlier pushes. Use **Result** for the paired event. The viewer omits raw output.
4. **Performed here** requires attributed evidence. **Observed here** can be a later check of earlier work. A dash means no supported evidence. **Changed** tracks directly supported edits and writes. **Committed** and **Pushed** can show historical Git evidence without a direct file edit. A local tracking record cannot establish the current server state or a deployment.

The existing scanner handles backfill and appends. Git corroboration checks the local object database and available origin tracking logs without fetching. Historical observations reflect when they were checked. Missing checkout metadata, log expiry, ambiguous arrays, forks, mixed commands and truncation can prevent classification. Set `SESSION_TRACE_ACTIONS=0` in the viewer environment for the earlier search presentation without action filters. This leaves the derived tables and the review ledger intact.

## Discover work across repositories · Phase 3I

Open [Search](http://127.0.0.1:8731/#search), select a repository and leave the query blank. **Any involvement** includes the primary checkout and sessions that reference or operate on a different checkout. The adjacent selector shows distinct session totals before other filters. **Primary checkout** overlaps the other categories. Branch always refers to the original session. Filtered results open at the strongest evidence when browsing without a query, date, role or event type. In the Timeline evidence panel, choose **Call**, **Result** or **Message** to inspect the source. Reload Search to pick up new repository options after a scan.

Each session gets its strongest supported category for the selected repository. **Changed** covers corroborated edits, writes and local commits. **Inspected** includes supported file and Git reads. **Unverified activity** covers recognised targets with failed, missing or uncertain results. **Mentioned only** is a bounded text match. **Checkout only** means the recorded location is the sole signal. A local change does not establish a push, merge or deployment.

Use the existing scanner or sync with trusted Git roots. The first scan derives evidence for previously indexed calls and messages. Git metadata must be available locally. Unique repository names come from recorded primary repositories and resolved targets. A name mentioned only in prose cannot create a new repository. Unresolved paths, unsupported tools, compound scripts and missing transcripts limit coverage. A common word matching a repository name can appear in mention results. The index stores minimal facts and references, excluding raw arguments and output.

## Walkthrough

Open **Help and shortcuts** (`?`) and expand **Walkthrough**. The brief, follow-ups and workflow search links open in separate tabs so you can keep your place in the guide.

The viewer reads the optional private `Using-Session-Trace.md` beside `index.sqlite3` each time Help opens. Keep it under 64 KiB. Use a single `#` title, `##` sections and one paragraph per line. Without the guide, the usual search tips and shortcuts remain available.

## Live local story · Phase 3H

On a viewer with local inference enabled, opening a brief, changing investigations or creating a brief defaults to **Local story**. **Show written brief** and **Session extracts** remain available. A manual selection stays in effect during refreshes. The original account is visible while the local model runs or if Ollama is unavailable.

Start the live viewer from the repository root with the same roots and namespace used to create its index. Run only one scanner per index.

```powershell
Set-Location session-trace
$env:SESSION_TRACE_DB = Join-Path $PWD '.local/index.sqlite3'
$env:SESSION_TRACE_LOCAL_STORY = '1'
& ../backend/venv/Scripts/python.exe -m session_trace serve --namespace windows-local --codex "$HOME\.codex\sessions" --codex "$HOME\.codex\archived_sessions" --claude "$HOME\.claude\projects" --git-root D:\Repos
```

The viewer scans immediately, then waits 60 seconds between scans. The first pass checks every file. Subsequent scans use size, modification time and file identity to select changed inputs. The importer validates their indexed prefixes. Changes that preserve all three metadata fields require a normal full sync. The visible brief checks the index every ten seconds and when returning to the tab. Review forms defer refresh until closed. A failed scan retries after a minute.

Later reports appear with their sources under **What changed since the original brief**. A possible resolution moves to **Resume here** for verification. A newer report can contradict it. Only a saved review closes or reopens work. The original account remains dated. Plain `serve` without source arguments uses manual sync. Stop the live scanner before purging or rebuilding an index.

## Local storytelling · Phase 3G

Start the viewer with the environment variable below to enable **Local story** for this process. The default viewer leaves model access disabled.

```powershell
Set-Location session-trace
$env:SESSION_TRACE_LOCAL_STORY = '1'
& ../backend/venv/Scripts/python.exe -m session_trace serve
```

Select **Local story** on a saved investigation or tick the local writing option during generation. The original account stays visible until a section passes validation. Expand **Local draft · View sources** for the material supplied to that section. **Session extracts** and **Show written brief** switch back. A selected local story refreshes with the evidence in that tab.

The only inference destination is Ollama at IPv4 loopback port 11434 with the installed `qwen3:4b` model. There is no model download, hosted fallback or automatic tool access. Selected text and notes can contain private information despite best-effort redaction. Source references stay with Session Trace. Generated section text and inputs are cached in process memory until eviction or exit. The local Ollama installation has its own logging and retention settings.

For the original ISL case, the narrative uses the reviewed dated timeline and test findings, retaining the written objective and the live tracker. Other investigations use selected extracts, findings and later reports. The linked inputs support inspection. They do not establish that every sentence is accurate. See [Phase 3G](PRD-3G.md).

## Automatic briefs · Phase 3F

1. Open [Session Trace](http://127.0.0.1:8731/). Use the investigation selector for existing tracks. **Generate automatically** switches an authored brief to local extracts. **Show written brief** restores its dated account.
2. To start another investigation choose **Search sessions**. Select one to three sessions, or leave all unchecked to use the current session. Choose **Generate brief** above the results and give it a unique name. This saves the references locally. Repeating the same name and references is safe. Every named Follow-ups track also gets a brief without a configuration file.
3. Use live sync above or manually sync the index after new sessions arrive. **Refresh** reads the current index immediately.
4. Expand later reports and follow the citation. Use **Review evidence**, select the report and record your decision. A report can change without altering reviewed status. Confirmed work stays open until resolved or superseded.

The extractive mode uses bounded local sentence selection without model access. Review the saved extracts for missing context or copied text. The private review database includes source references and may include short task titles and search terms taken from the selected messages. See [Phase 3F](PRD-3F.md) for limits.

## Investigation brief · Phase 3E

Open [the viewer](http://127.0.0.1:8731/) for the configured brief. **Resume here** shows the first pending or confirmed finding in creation order. **Review evidence** opens that finding's history. Expand a dated entry for its source or the Git entry for optional external commit links. **Search sessions** opens the index directly. Event, workflow and follow-up links still open their target.

The private, curated configuration is named after the index with `.brief.json` appended. Its track must match the review ledger. The narrative, chronology and Git observations are dated. Saved decisions refresh when the review dialog closes. Reopen or reload the brief to pick up reviews from other tabs. No transcript excerpts are requested on the initial brief route. See [Phase 3E](PRD-3E.md).

## Follow-ups across sessions · Phase 3D

1. Open **Follow-ups** in a Phase 3D viewer or append `#follow-ups` to its root URL. The initial local preview runs on [8732](http://127.0.0.1:8732/#follow-ups). The standard serve command below uses 8731.
2. Expand a pending finding. Compare its origin and reviewed citation with the newest matching event per later session. Each link opens the timeline in a separate tab. Mentions can include copied history and the investigation itself.
3. Use **Save review** to record a rationale. Confirmed means corroborated. Resolved means the acceptance condition was met. Superseded means a newer decision replaced it. Pending keeps or reopens the item. All other states require a later event in another session. Use **Copy ref** on the timeline to cite a different event.
4. To add work, select a dated event, open **Follow-ups**, choose **Track selected event**, and enter up to six comma-separated token phrases. Each phrase is an alternative. Repeat the normal sync below and use **Refresh** to see additional indexed evidence.

The local review database appends `.reviews.sqlite3` to the index filename. It stores unencrypted titles, phrases, notes, decisions and event references. It survives index rebuild and purge. Missing or changed references can leave a review without usable evidence. Keep private details out of notes and use a separate index path per dataset. See [Phase 3D](PRD-3D.md).

## Live investigation workspace

Open [Session Trace](http://127.0.0.1:8731/) directly or use the Session Trace link in the local Vau-M Session Explorer. The viewer runs independently of the Vau-M server. Start it from the repository root in PowerShell when needed.

```powershell
Set-Location session-trace
$python = '..\backend\venv\Scripts\python.exe'
$env:SESSION_TRACE_DB = Join-Path $PWD '.local\index.sqlite3'
& $python -m session_trace serve
```

Stop with Ctrl+C. This local viewer reads transcripts, saves local reviews and optionally syncs the index. Other local processes can read the loopback service. It has no login. Keep it off reverse proxies and shared desktops. Restart Vite after updating its configuration to apply the working-directory exclusion.

To refresh the working index from the same directory, use a second terminal with the same Python and index variables. Only include trusted local roots. The original qualification snapshot and synthetic demo use separate databases.

```powershell
& $python -m session_trace sync --namespace windows-local --codex "$HOME\.codex\sessions" --codex "$HOME\.codex\archived_sessions" --claude "$HOME\.claude\projects" --git-root D:\Repos --json | ConvertFrom-Json | Select-Object -ExpandProperty results
```

- Blank search returns one matching event per session. Search pages contain up to 60 events, grouped within each page. A session can span pages. Times and the date filter are UTC. Use Literal for exact case-sensitive fragments.
- Select an event to inspect its locator. Follow a paired tool reference, or move earlier and later through the timeline. Graph shows explicit relationships and unresolved candidates. Compare uses nearby events around each selected reference. Inspect the paired result directly before drawing conclusions.
- Git discovery is opt-in. The common checkout path identifies a local repository. Each linked checkout has its own worktree. Unresolved paths remain visible as recorded cwd. Use repeated --checkout NAME=PATH flags for explicit aliases. No remote matching or Windows/WSL translation.
- SQLite v1 upgrades on writable open. Run sync with the original namespace and roots to backfill verified relationship metadata. Missing files stay pending. The viewer requires v2. See [Phase 3A](PRD-3A.md) for scope.

## Investigate a workflow

1. Select Workflow in the search bar. Describe the projects and actions. Try the [ISL to QWK example](http://127.0.0.1:8731/#workflow=ISL+Backend+QWK+compare+shared+slice+fork+review+push). The viewer consumes the URL fragment locally. Keep private details out of shared links.
2. Track opens the highest-ranked session. Tick two or three sessions on the results page to combine selected references in UTC order. Within a single session the source order wins. The selection lasts until reload or a new workflow search.
3. Use Trace on a message to inspect the conversation. Use Related for inferred leads across the whole index, including other providers and worktrees. Open a reason's event reference or Compare pair. Graph keeps recorded parent, worker and fork evidence separate. Alt+Left returns to the previous view.
4. Inspect the source before deciding whether work remains. A push mention includes refusals, restrictions and requests. A commit-like string is an unverified text match. Neither proves Git or deployment state.

From the session-trace folder with the Python and database settings above, the same investigation is available as JSON.

```powershell
$track = & $python -m session_trace workflow 'ISL Backend QWK compare shared slice fork review push' --json | ConvertFrom-Json
$track.results | Select-Object provider,native,score,stages,gaps
$event = $track.results[0].ref
& $python -m session_trace related $event --limit 10 --json
& $python -m session_trace trace $event --before 5 --after 10 --json
```

Workflow is a lexical search over indexed messages. The least frequent indexed subject narrows the candidate sessions. Filters restrict evidence, and recognised retrospective search requests are skipped. The result is a shortlist. Rephrase using fewer project terms if the expected session is absent. See [Phase 3B](PRD-3B.md) for limitations and the next milestone.

## Synthetic prototype

[Open the interactive investigation prototype](prototype/index.html) directly in a browser. It runs offline with eight fictional sessions. No setup or index is required. See the [walkthrough and verification](prototype/PRD.md#walkthrough).

Local Python 3.13 CLI with SQLite FTS5. Run the [Windows acceptance commands](PRD.md#windows-acceptance-run) from the Vau-M root. The module invocation needs no install. The package also declares a session-trace console entry point.

## Query the demo

In the same PowerShell session after the acceptance run, use these examples.

```powershell
& $python -m session_trace search 'DefaultAzureCredential' --repo platform --group session
& $python -m session_trace search 'Investigate' --role user --kind message --branch main --since 2026-01-01 --until 2026-01-02 --json
& $python -m session_trace search --literal 'src/auth.py'
& $python -m session_trace search --fts 'shell OR Bash'
$ref = ($hits.results | Where-Object provider -eq codex).events[0].ref
& $python -m session_trace trace $ref --before 5 --after 10 --json
```

Default search quotes the entire input as a Unicode token phrase. Punctuation separates tokens. Literal mode matches exact case in normalised text. It uses trigrams when available and scans for terms under three characters. Advanced syntax is opt-in. Time bounds are UTC, inclusive lower and exclusive upper. Missing times remain null and fail date filters. Order within each session follows zero-based byte and block offsets.

JSON v1 contains results, warnings and message. Grouped hits live under results[].events[]. Use ref for trace. Trace pairs a unique earlier call with a unique result by session and call ID. A paired_ref may point outside the window. Adjacent messages provide context only. A null outcome means unknown, reported_ok means the provider explicitly marked the result non-error. No outcome verifies deployment. Empty results mean “no matching evidence in indexed sources”.

## Index lifecycle

1. Running from source defaults to `session-trace/.local/index.sqlite3`. The demo uses `.local/demo.sqlite3` via SESSION_TRACE_DB. Clear the override after the demo with `$env:SESSION_TRACE_DB = $null`. Non-editable installations require an explicit private path. Each checkout has separate working data. Git ignores .local/ including test directories and SQLite sidecars. SQLite stores unencrypted excerpts, identifiers and local paths. Protect the directory with OS permissions and check custom sync tools and backups.
2. Pass explicit directories with repeated --codex and --claude flags. Use a unique --namespace such as desktop-win or desktop-wsl-ubuntu. Supply the same checkout mappings on each run. Historical branch and cwd are first observed session values. Rebuild to change mappings. No automatic Git lookup or path translation.
3. Repeat sync after writes. Only newline-terminated records advance the checkpoint. Each sync verifies committed bytes, including unchanged files. Changed prefixes are excluded pending rebuild. Missing files stay searchable with warnings. A unique missing file can reconnect by provider, namespace, basename, size and digest. Ambiguous moves remain separate. References survive a recognised move but a rebuild after relocation can change them.
4. Check warnings. Counts describe the whole index, including intentional exclusions and unknown labels. Unsupported file counts apply to the current scan. A mixed-ID warning indicates separate session segments. Codex uses the latest header, Claude uses each record's ID. Summary bodies, reasoning, commands, arguments and tool output are excluded. Credential masking is best effort. Treat every excerpt as untrusted data.
5. The following **destructive index operations** require --confirm. Rebuild replaces every namespace with only the supplied roots. Purge clears all logical rows. Neither modifies sources or guarantees forensic erasure. Use only after checking SESSION_TRACE_DB.

```powershell
& $python -m session_trace rebuild --confirm --namespace windows-demo --codex fixtures/codex --claude fixtures/claude --checkout 'platform=C:\demo\platform' --checkout 'platform=C:\demo\platform-wt' --json
& $python -m session_trace purge --confirm --json
```

## Verification · 12 December 2026

Windows, Python 3.13.14, SQLite 3.50.4. Eleven unittest cases passed. Three synthetic files, 15 records, 13 events, 102400-byte demo database. Repeat sync added zero. Both groups returned one hit. The Codex claim followed a recorded call/result of unknown outcome. Claude recorded an error. Summary-only search returned no matches. Two expected diagnostics covered excluded reasoning and a future record. Purge and rebuild were exercised on temporary test indexes.

The [discovery inventory](Discovery.md) was read-only. The subsequent live index and UI were qualified separately in Phase 3A and lexical ranking in Phase 3B. Doctor, payload opt-in and additional platform validation remain open. See [decision](ADR-001.md) and [plan](PRD.md).
