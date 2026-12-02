# Known limitations and future work

## Known limitations

1. **Real-model quality is unmeasured by the test suite.** Small models can ignore the rules, invent details, skip the `[PROGRESS]` and `[BLOCKER]` tags, or return summary JSON that cannot be parsed. The last case is handled with a labelled fallback summary; the others need the user's judgement, which is why nothing is applied without approval.
2. **One meeting at a time.** A second start returns `409`. The local model handles one request at a time on most computers.
3. **A meeting with one participant repeats that agent.** With one selected agent and 4 replies, the same agent answers 4 times in a row.
4. **Polling, not streaming.** The interface asks for new messages every 1.5 seconds, so a reply appears when it is finished, not word by word.
5. **Stop is not instant.** It takes effect after the reply being written, which can take a minute on a slow model.
6. **No login.** Anyone who can reach the port can use the app. Run it on `127.0.0.1` (the default for `uvicorn`).
7. **AI insights need data.** `POST /api/insights/ai` returns `503 no_data` when there are no open tasks. This is a clear message, but `422` would describe it more accurately.
8. **Legacy tables.** `features` and `history` come from the first version and have no foreign keys; the service layer enforces the links.
9. **Analytics filter.** `GET /api/analytics?project=unknown` returns an empty result with `200` rather than `404`.
10. **Context size.** Project context is capped at 7000 characters per prompt, so very large projects are cut.
11. **The interface is in English only** and has no dark theme.
12. **A blocker raised in a meeting that has no project cannot be approved**; the app says so, and you can reject it or add the blocker by hand on the Blockers page.
13. **The built interface is committed** (`frontend/dist`). If `frontend/src` is changed, run `npm run build` to refresh it.

## Future enhancements

| Idea | Value |
|---|---|
| Stream replies word by word (Server-Sent Events) | Feels faster, shows progress on slow models |
| Per-agent model choice (a larger model for the PM, a small one for others) | Better answers where they matter |
| Retrieval over uploaded project documents (embeddings stored locally) | Agents could answer from real specifications, not only the summary files |
| User accounts and project membership | Safe use by a team on a shared server |
| Task comments, assignees from a real user list, due-date reminders | Makes the task board usable day to day |
| Edit and export meeting minutes (PDF or Markdown) | Meeting records can be shared |
| Calendar and chat integration (for example scheduling a meeting from an event) | Fits existing team habits |
| Voice input for questions | Hands-free use during real meetings |
| Compare models on the same question and score them | Helps choose the best local model objectively |
| Move to PostgreSQL | Needed only if the app becomes multi-user |
| Browser-based end-to-end tests in the repository | Protects the interface when it changes |
