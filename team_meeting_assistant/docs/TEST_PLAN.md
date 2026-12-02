# Test plan

## Automated tests

Run `python -m pytest -q` from the project folder. Ollama is not needed: the tests start a small fake Ollama HTTP server (`tests/fake_ollama.py`), so the real LangChain client makes real HTTP calls against it. Result at the time of writing: **114 tests, all passing**.

| File | Tests | What it checks |
|---|---|---|
| `test_core.py` | 8 | Original terminal logic: speaking order, tag parsing, session tracker, database, LangGraph answer merging |
| `test_config.py` | 1 | `.env` parsing (inline comments removed, quoted values kept) |
| `test_migrations.py` | 3 | Version 1 to 2 upgrade keeps data, converts feature blockers, can run twice |
| `test_projects_tasks.py` | 10 | Projects, features, milestones, tasks, blockers: create, edit, filter, delete rules |
| `test_meetings.py` | 26 | Meeting start, live messages, stop, failure, summary, fallback and empty-summary handling, hidden inline tags, blockers kept for approval, regeneration, approval flow, one meeting at a time |
| `test_insights_analytics.py` | 6 | Dashboard, rule-based findings, AI suggestion validation, chart data and empty states |
| `test_api_robustness.py` | 53 | Invalid and hostile requests (bad JSON, wrong types, oversized text, SQL text, unknown ids) get a clear 4xx in the standard format, and data stays intact |
| `test_e2e_fake_ollama.py` | 3 | A full meeting through the real HTTP stack: transcript, summary, approvals, tasks |
| `test_restart_subprocess.py` | 1 | Starts the real server, kills it with `SIGKILL` mid-meeting, restarts it, and checks saved data and the failed-meeting marking (skipped on Windows) |
| `test_docs_sync.py` | 2 | Every API route appears in `docs/API.md`, and `docs/API.md` lists no route that does not exist |

## Manual checks

Automated tests cannot judge the real model. Do these on your own computer with Ollama running.

| # | Check | Expected |
|---|---|---|
| 1 | `python scripts/verify_real_ollama.py --turns 3` | Meeting completes; no FAIL lines. WARN lines show model weaknesses (repeated replies, fallback summary). |
| 2 | Open Settings with Ollama stopped | "Not reachable" with a clear message, and the rest of the app still opens |
| 3 | Start a meeting with Ollama stopped | Clear error, no meeting is left running |
| 4 | Choose a model that is not installed | Settings refuses it and says to run `ollama pull` |
| 5 | Start a meeting, press Stop | Stops after the current reply; transcript is kept |
| 6 | Start a meeting, close the server window, start it again | The meeting shows as failed; saved replies and all other data remain |
| 7 | Approve an action item twice (two tabs) | The second attempt is refused; one task exists |
| 8 | Reject an action item | No task is created |
| 9 | Open every page on an empty database | Each shows a helpful empty state, not an error |
| 10 | Settings, Add sample data, then open Dashboard and Analytics | Charts and lists fill in |
| 11 | Resize the browser to phone width | Pages stay usable |
| 12 | Read a real meeting and its AI suggestions | Check that nothing is stated as fact that is not in the project data |

## Browser tests done during development

Headless Chromium (Playwright) scripts walked through all pages with empty and sample data, checked there were no console errors or failed requests, and took screenshots. These scripts are not part of the repository.

## Not yet tested

- Real-model answer quality, speed and summary success rate. Run check 1 and record the result before the demonstration.
- Windows `SIGKILL` restart (the restart test is skipped there; the start-up marking is covered by a unit test).
- Many users at once. The app is single-user.
