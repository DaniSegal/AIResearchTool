# Demo video script (up to 5 minutes)

The assignment asks the video to show **a plan change after an answer, and the research continuing from the
same point**. The email step was dropped, so there is no sending to show.

**Before recording**
- Start the app with `.venv\Scripts\python.exe app.py` and open http://127.0.0.1:7860.
- Restart it first, so the list on the left is empty.
- Keep both side columns open: the roadmap on the right shows each step as it happens.
- Cost: one real research, a few cents.

| Time | Do | Say (short) |
|---|---|---|
| 0:00-0:20 | Show the empty app. | "A manager agent decides each step itself: plan, search, write, or ask me. It pauses when it asks, and continues from the same point." |
| 0:20-0:50 | Click **+ New research**, send `Research AI agents in education`. | "A short request is missing details, so the manager asks before planning." Point at the roadmap: `ask_user · clarify`. |
| 0:50-1:20 | Answer: `All levels, a general overview of use cases, global, last 3 years`. | "My answer goes back to the same manager." |
| 1:20-1:50 | Open **Plan v1**: question, topics, 5 searches. | "It shows the plan and waits. Nothing is searched until I approve." Point at the roadmap: no `search_web` yet. |
| 1:50-2:30 | Do not approve. Send `Focus on higher education and measurable outcomes`. | "I change the plan instead." When **Plan v2** appears, open it: "The queries changed: higher education, retention, measurable outcomes." |
| 2:30-3:00 | Optional: click **+ New research**, type anything, then click back on the first research in the left list. | "Each research is separate. The first one still waits on its own question." |
| 3:00-3:15 | Click **Approve plan**. | "Approval is for version 2 only. Only now does the search start." |
| 3:15-4:15 | Let it search and write. If it asks a direction question, click a choice. | "The same research continues from where it stopped: the plan, my answers and the findings are kept." Point at the roadmap: `search_web · 5 queries`, then `write_report`. |
| 4:15-4:50 | Scroll the report: Findings, Conclusions, Assumptions, Limitations, Information gaps, Sources. Open **Full log of this research**. | "Every source is a real URL from the search. The log records each tool call with its reason." |
| 4:50-5:00 | End. | "The plan changed after my answer, and the research continued from the same point." |

If the run takes longer than expected, cut the waiting time in editing or skip the optional step.
