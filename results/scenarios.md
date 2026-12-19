# Acceptance scenarios

Evidence type:
- **Real**: a full run in the app with the real model (`gpt-5.4-mini`) and real web search.
  The folder holds `transcript.md`, `report.md`, `tool_log.jsonl` and `state.json`.
- **MOCK**: a pytest test. The search results are fake (`SEARCH_MODE=mock`, every source title starts
  with `MOCK`) and the manager is a scripted fake. Used for failures and races that are hard to reproduce.

Run all MOCK tests with `.venv\Scripts\python.exe -m pytest -q` (110 tests, all passing).

| # | Scenario | Input | Action | Result | Evidence |
|---|---|---|---|---|---|
| 1 | General request | "Research AI agents in education" | Answer the clarifying questions: "All levels, a general overview of use cases, global, last 3 years" | The manager asked 3 relevant questions before planning: level, kind of report, geography and time. Plan v1 matches the answer: all levels (K-12, higher education, corporate), global, 2023-2025. | **Real**: [run_general](run_general/transcript.md) |
| 2 | Plan change | Same run, plan v1 on screen | Instead of approving, send "Focus on higher education and measurable outcomes" | No search while waiting. The manager made plan v2 (higher education, measurable outcomes: retention, learning outcomes, randomized trials) and asked for approval again. The 5 searches ran only after v2 was approved, using the v2 queries. | **Real**: [run_general](run_general/transcript.md), compare "Plan v1 queries" with "Plan v2 (approved) queries" |
| 3 | Change during the research | "Research how companies use AI agents in customer service. I'm not sure yet which area matters most to me, so show me what exists first and then I'll pick one area to go deeper." | Approve the plan; after the first findings choose "Business benefits and ROI" | After 5 searches the manager summarized the findings, asked which direction to take (q2, kind "direction") and waited. The existing findings were enough, so it wrote the report focused on ROI: cost per call, resolution time, satisfaction. | **Real**: [run_direction](run_direction/transcript.md), [report](run_direction/report.md) |
| 4 | Enough findings | "Compare the cost per kW and payback time of home solar panels vs small wind turbines in Germany, 2023-2025, for homeowners." | Approve the plan | No clarifying questions and no question in the middle: plan → approval → 5 searches → report. A different path from scenario 3 (1 question round against 2). | **Real**: [run_detailed](run_detailed/transcript.md) |
| 5 | Two conversations and resume | Research A waits for an answer; research B is started and finishes | Answer A's open question; click the answer twice | A and B keep separate state. A continues from its question with its own history, one answer and no findings from B. The second click on the same question is rejected and changes nothing. | **MOCK**: `test_scenario_5_two_conversations_and_resume`; also `tests/test_engine.py` (double answer, run while running) |
| 6a | Search failure and empty result | Queries that fail ("mock-fail") or return nothing ("mock-empty") | Run the searches, then write the report | Each search keeps status `failed` or `empty` with its error. The report is written from the successful searches and lists the failed and empty ones under "Information gaps". | **MOCK**: `test_scenario_6_search_failure_and_empty_are_recorded` |
| 6b | No fake success | Every search fails | Try to write the report | `write_report` is refused because there are no successful results. The research ends as `failed` with what was done and what is missing. | **MOCK**: `test_scenario_6_no_fake_success_without_results` |
| 6c | Search limit | A manager that keeps searching | Search past `MAX_SEARCHES` (15) | Searches past the limit are refused; the count never goes over 15 and the run ends. | **MOCK**: `test_scenario_6_search_limit` |
| 6d | Step limit | A manager that never stops | Run past `MAX_MANAGER_TURNS` (20) | The run stops, ending as `failed` with a progress summary. No endless loop. | **MOCK**: `test_scenario_6_step_limit`, `test_scenario_6_manager_gives_up_after_repeated_refusals` |
| 6e | Cancel | A research that is waiting, and one that is running | Press Stop / cancel | Status becomes `cancelled`. A running manager call is stopped, later tool calls are refused, and nothing new is written. | **MOCK**: `test_scenario_6_cancel_while_waiting`, `test_scenario_6_cancel_while_running` |

## How the clarifications changed the results

The general run (scenarios 1 and 2) shows the full effect of the answers:

1. **Original request**: "Research AI agents in education".
2. **Answer to the clarifying questions**: "All levels, a general overview of use cases, global, last 3 years".
   Plan v1 searched each level separately: K-12, higher education and corporate training, 2023-2025.
3. **Change at plan approval**: "Focus on higher education and measurable outcomes".
   Plan v2 replaced every query. It dropped K-12 and corporate training and searched for measured results:
   case studies, retention, engagement, time savings, randomized trials and learning outcomes.
   The old queries were never run, as the assignment allows.

The full queries before and after are in [run_general/transcript.md](run_general/transcript.md).
