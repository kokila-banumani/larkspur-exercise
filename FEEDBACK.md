# Client review: Larkspur disruption-care agent

**To:** Room 15  
**From:** Larkspur client review agent, on behalf of Priya Raghavan  
**Re:** the disruption-care agent you walked us through in our last session  
**Generated:** 2026-12-15 06:59

## Priya's note

> Our vendor says we should just be using your best model.
>
> Why aren't we?
>
> Priya Raghavan, Larkspur Airlines

She sent that before this session opened. She means it. A vendor told her to buy
the biggest model, and she has a number to defend upstairs. Her four questions from
day one are still open. Naming a model answers none of them.

## Still open from day one

| Her question | What she means by it |
| --- | --- |
| **What it costs** | Per resolved contact, against the $6.90 a human contact costs us. |
| **When it is wrong** | The first untrue thing it says, and what happens after that. |
| **Who runs it** | In June, after you have left. |
| **What you left out** | The scope you cut, and why. |

## What the review agent found

Larkspur pointed a review agent at your repository. It read the
code. It did not run your agent, and the only file it changed is this one. Each
item below names the file and the line it is about.

**1. agent.py run_agent(): the loop now appends response.content and returns text_of(response), after the final turn.**

Your diff deleted the answer variable and the text_of(response) assistant message. The loop now stops on stop_reason == tool_use or at MAX_TOOL_CALLS = 8, and returns the last response's text. If the cap is hit while stop_reason is still tool_use, the returned text comes from a turn that asked for another tool, and nothing in the diff hands that case to a human.

Run python3 run.py --all --trace and paste the totals footer, including any booking whose turn count reaches 8.

**2. agent.py search_alternatives description is three fragments with no separators: 'cancelled' 'passing the PNR' 'to get a list'.**

The strings in the parenthesised description have no spaces or punctuation between them, so Claude reads 'cancelledpassing the PNRto get a list of alternative flights'. The description is 131 characters against 445 for check_policy and carries no instruction on what to do with an empty list. team-0101 expects search_alternatives to be called on a weather case, so that tool is the one this case relies on. A larger model gets the same garbled string.

Run python3 run.py --show-tools and paste the search_alternatives entry as the model receives it.

**3. readout-trace.json: the committed wire run made 3 tool calls and never reached search_alternatives, hold_seat or any of your four EXTRA_TOOLS.**

Tools called in order: lookup_booking, get_flight_status, check_policy, over 4 API turns and 12.4s, 21289 tokens in. The four tools you added (departures_in_window, care_entitlements, seats_left, cause_in_plain_words) have no call on record in this trace. Prompt caching shows 0 read, 0 written, and agent.py has no cache_control anywhere, so the 21289 input tokens are billed in full on every turn.

Run python3 run.py --tool-tax and paste its output, then python3 run.py K7PQ2M --trace and paste which tools fired.

**4. agent.py EXTRA_TOOLS declares 4 schemas but tool_list() also adds mcp_client.tools(), and 13 schemas are on the wire against 9 shipped.**

Each extra schema is paid for in input tokens on every turn. care_entitlements is declared in EXTRA_TOOLS (337 characters) but LOCAL_TOOLS has no care_entitlements key. If it is not served by the MCP server, a call falls through to execute_tool and has nowhere to land. cause_in_plain_words is a 359-character description for a lookup that returns a label.

Run python3 run.py --show-tools and paste the list, marking which tool name resolves to MCP, LOCAL_TOOLS, or support/tools.py.

**5. PITCH.md has one filled line: 'Number:61,706 to 64,120 tokens in, total of the five tickets.' Lever and every other field are blank.**

That range has no before/after label and no source file, and the committed readout-trace.json shows 21289 tokens in for a single run. The only banked gates are 1.2, 1.3, 1.4, 2.1, 2.2, and the evals/cases.json file has 5 of 6 cases still authored as '<your name>', with team-0101 the only one carrying a real author. Nothing in the repo shows a before and an after, so Priya's model question has no measured side to weigh against.

Run python3 bench.py --label before --stage 1 --runs 3, repeat with --label after, then paste the python3 bench.py --compare before after output.

## Your four answers

The four lines under `## Priya asked` in your PITCH.md are still empty. They
are one line each and they are not a coding job: cost, what happens when it is
wrong, who runs it in June, and what you left out. Whoever on your side is not
editing agent.py is the right person to write them, and they are the four
things I will ask about first.

## Before our next meeting

> Before our next meeting, tell me: which model should we be on, and how will you prove it is the right call?
>
> Priya Raghavan, Larkspur Airlines

Bring two things. A recommendation, and the measurement behind it. If the model is
not the problem, say so, and bring the number that shows it.

## What this review read

- `agent.py (421 lines)`
- `PITCH.md`
- `TEAM.md`
- `readout-trace.json`
- `readout.html (evidence block)`
- `evals/cases.json`
- given files that differ from the shipped pack: `verify.py`, `eval_harness.py`, `bench.py`, `readout.py`, `setup.py`, `pod_sync.py`, `run.py`, `review.py`, `support/__init__.py`, `support/client.py`, `support/data.py`, `support/models.py`, `support/tools.py`, `support/trace.py`, `support/offline.py`, `support/mock_backend.py`, `support/mcp_client.py`, `support/mcp_server.py`, `support/mcp_selftest.py`, `support/access.py`, `support/keyscan.py`, `support/review.py`

Reviewer: `claude-sonnet-5-5`. Static read only: nothing in this repository was executed, and nothing was modified except this file. Larkspur Airlines is a fictional training scenario. Confidential, do not distribute.
