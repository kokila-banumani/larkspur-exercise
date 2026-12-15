"""Larkspur disruption agent. This is the file you build.

It runs right now, and it is wrong in four places. The trace shows each one
before the code does, so read the trace first:

    python3 run.py K7PQ2M --trace

Where you edit:   grep -n '✏' agent.py   (six marks, one per place)
Steps and gates:  https://anthropicpartnerbasecamp.bts.com/
"""
from __future__ import annotations
from typing import Any, Dict, List
from support import (MODEL, SYSTEM_PROMPT, call_local, execute_tool, mcp_client,
                     new_session, next_available_day, record_tool_result,
                     runtime_preamble)

MAX_TOOL_CALLS = 8  # Larkspur's own build capped the loop here; then a human takes over.

TONE_ADDENDUM = ""                       # ✏️ Build 4, step 4.1, intelligence goal
EXTRA_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "departures_in_window",
        "description": (
            "Find flights departing from a specific airport on a given date within a "
            "departure time window. Call this when a customer asks what flights are leaving "
            "an airport during a specific period (such as 'this afternoon', 'after 2 PM', "
            "or between two times). Requires the origin airport code, travel date, and "
            "start/end departure times. Returns matching flights from the schedule."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "airport": {
                    "type": "string",
                    "description": "3-letter IATA origin airport code (e.g., 'DEN' for Denver).",
                },
                "date": {
                    "type": "string",
                    "description": "Departure date in YYYY-MM-DD format.",
                },
                "start_time": {
                    "type": "string",
                    "description": "Earliest departure time in 24-hour HH:MM format (e.g., '12:00').",
                },
                "end_time": {
                    "type": "string",
                    "description": "Latest departure time in 24-hour HH:MM format (e.g., '17:59').",
                },
            },
            "required": ["airport", "date", "start_time", "end_time"],
        },
    },
    {
        "name": "care_entitlements",
        "description": (
            "Look up what meal credit, hotel, and ground transport Larkspur owes this customer "
            "while they wait. Call this after check_policy has returned a policy_row_id. "
            "Pass is_overnight to get a definitive hotel answer; omit wait_minutes_for_alternative "
            "if the customer has not yet chosen a new flight and the tool will return meal as conditional."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "policy_row_id": {
                    "type": "string",
                    "description": "The policy_row_id returned by check_policy (e.g. CON-B3).",
                },
                "is_overnight": {
                    "type": "boolean",
                    "description": "True if the disruption forces the customer to wait past midnight away from home.",
                },
                "loyalty_tier": {
                    "type": "string",
                    "enum": ["Basic", "Member", "Silver", "Gold", "Summit"],
                    "description": "From lookup_booking; determines meal bonus and Summit courtesy overrides.",
                },
                "wait_minutes_for_alternative": {
                    "type": "integer",
                    "description": "Minutes between now and the chosen alternative departure. Used only for conditional meal rows; omit if no alternative chosen yet.",
                },
            },
            "required": ["policy_row_id", "is_overnight", "loyalty_tier"],
        },
    },
    {
                "name": "seats_left",
                "description": (
                    "Check whether enough seats remain for a customer party on a specific "
                    "Larkspur flight. Call this when the customer asks whether their party "
                    "has room on a particular flight, before holding a seat. It needs the "
                    "flight number, local travel date, cabin, and party size. It returns the "
                    "free-seat count and whether it is enough for the party. It does not hold or book."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "flight_no": {"type": "string", "description": "Flight number, such as LK402."},
                        "date": {"type": "string", "description": "Local flight date in YYYY-MM-DD format."},
                        "cabin": {"type": "string", "enum": ["Y", "J"], "description": "Y for main cabin or J for first cabin."},
                        "pax_count": {"type": "integer", "minimum": 1, "description": "Number of passengers to check."},
                    },
                    "required": ["flight_no", "date", "cabin", "pax_count"],
                },
    },
    {
        "name": "cause_in_plain_words",
        "description": (
            "Return the customer-friendly plain-language name for a disruption cause code, "
            "in English or Spanish. Call it when the customer asks why their flight was "
            "cancelled or delayed and needs wording they can understand and repeat. It needs "
            "the cause_code that get_flight_status returned and an optional language (en for "
            "English, es for Spanish; defaults to English)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "cause_code": {
                    "type": "string",
                    "enum": ["WX", "ATC", "MX", "CREW", "SEC"],
                    "description": "The cause code returned by get_flight_status.",
                },
                "lang": {
                    "type": "string",
                    "enum": ["en", "es"],
                    "description": "Language for the label: en for English (default), es for Spanish.",
                },
            },
            "required": ["cause_code"],
        },
    },
]   # ✏️ Build 2, step 2.1: schemas for the tools you add


def seats_left(flight_no: str, date: str, cabin: str = "Y", pax_count: int = 1) -> Dict[str, Any]:
    """Local adapter for the free-seat fields in support/mock_backend flights.csv."""
    cabin = (cabin or "Y").upper()
    if cabin not in ("Y", "J"):
        return {"error": "cabin must be Y or J"}
    if not isinstance(pax_count, int) or pax_count < 1:
        return {"error": "pax_count must be a positive integer"}

    flight = execute_tool("get_flight_status", {"flight_no": flight_no, "date": date})
    if isinstance(flight, dict) and flight.get("error"):
        return flight

    seat_field = "seats_left_Y" if cabin == "Y" else "seats_left_J"
    seats = flight.get(seat_field) if isinstance(flight, dict) else None
    if seats is None:
        return {"error": "No flight-row seat inventory was found"}

    return {
        "flight_no": flight_no,
        "date": date,
        "cabin": cabin,
        "seats_available": seats,
        "party_size": pax_count,
        "enough_seats": seats >= pax_count,
    }


def _cause_in_plain_words(cause_code: str, lang: str = "en") -> str:
    import json
    from pathlib import Path
    policy = json.loads(
        (Path(__file__).parent / "data" / "americas" / "disruption_policy.json")
        .read_text(encoding="utf-8")
    )
    labels = policy.get("cause_labels_customer", {})
    entry = labels.get(cause_code, {})
    return entry.get(lang) or entry.get("en") or cause_code

from pathlib import Path
import csv
DEFAULT_FLIGHTS_CSV = Path(__file__).resolve().parent / "data" / "americas" / "flights.csv"
 
def handle_departures_in_window(
    airport: str,
    date: str,
    start_time: str,
    end_time: str,
    csv_path: str | Path = DEFAULT_FLIGHTS_CSV,
) -> dict:
    airport = airport.strip().upper()
    matches = []
 
    with Path(csv_path).open(mode="r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Adjust column keys below to match the exact headers in your flights.csv
            row_origin = row.get("origin", "").strip().upper()
            row_date = row.get("date", "").strip()
            row_dep_time = row.get("sched_dep_local", "").strip()  # expects HH:MM (24-hr)
 
            if (
                row_origin == airport
                and row_date == date
                and start_time <= row_dep_time <= end_time
            ):
                matches.append(row)
 
    matches.sort(key=lambda r: r.get("sched_dep_local", ""))
 
    return {
        "airport": airport,
        "date": date,
        "window": f"{start_time} - {end_time}",
        "count": len(matches),
        "flights": matches,
    }

LOCAL_TOOLS: Dict[str, Any] = {
    "seats_left": seats_left,
    "cause_in_plain_words": _cause_in_plain_words,
    "departures_in_window":handle_departures_in_window
}         # ✏️ Build 2, step 2.1: the functions behind them


def text_of(response) -> str:
    """Given. The last non-empty text block, never content[0]."""
    texts = [b.text for b in response.content if getattr(b, "type", None) == "text" and b.text]
    return texts[-1] if texts else ""


def tool_results(response) -> List[Dict[str, Any]]:
    """Given. Runs every tool_use block and packages the results the way the
    API expects them back. A tool can live in three places: the MCP server,
    LOCAL_TOOLS, or support/tools.py."""
    # three branches, no try/except in this file: mcp_client.call_remote() and
    # support.call_local() answer with an error dict instead of raising, and both
    # record what came back on the trace
    results = []
    for block in response.content:
        if getattr(block, "type", None) != "tool_use":
            continue
        if block.name in mcp_client.tool_names:
            output = mcp_client.call_remote(block.name, block.input)
        elif block.name in LOCAL_TOOLS:
            output = call_local(LOCAL_TOOLS[block.name], block.name, block.input)
        else:
            output = execute_tool(block.name, block.input)
        results.append({
            "type": "tool_result",
            "tool_use_id": block.id,
            "content": str(output),
        })
    return results


def run_agent(pnr: str, last_name: str, message: str) -> str:            # ✏️ Build 1, step 1.2
    """Run the tool loop until Claude stops asking for tools. Return its final text."""
    client, tracer = new_session()
    tools = tool_list()
    messages = [
        {"role": "user", "content": f"PNR {pnr}, last name {last_name}. {message}"},
    ]

    response = client.messages.create(
        model=MODEL, max_tokens=4096, system=runtime_preamble() + SYSTEM_PROMPT + TONE_ADDENDUM,
        thinking={"type": "adaptive"}, tools=tools, messages=messages,
    )

    turns = 1
    while response.stop_reason == "tool_use" and turns < MAX_TOOL_CALLS:
        messages.append({"role": "assistant", "content":response.content})
        messages.append({"role": "user", "content": tool_results(response)})
        response = client.messages.create(
            model=MODEL, max_tokens=4096, system=runtime_preamble() + SYSTEM_PROMPT + TONE_ADDENDUM,
            thinking={"type": "adaptive"}, tools=tools, messages=messages,
        )
        turns += 1

    return text_of(response)


def tool_list() -> List[Dict[str, Any]]:                   # ✏️ Build 2, step 2.2
    """Given. Exactly what Claude is offered on every turn; run.py --show-tools
    prints this list."""
    return build_tools() + mcp_client.tools() + EXTRA_TOOLS


# ──────────────────────────────────────────────────────────────────────────────
# Below this line: what Claude is told about each tool. Step 1.3.
# The functions these describe are written and correct, in support/tools.py.
# ──────────────────────────────────────────────────────────────────────────────
def build_tools() -> List[Dict[str, Any]]:                 # ✏️ Build 1, step 1.3
    """Anthropic-shaped schemas: name, description, input_schema. What Claude is
    told about each of the nine tools, and all it is ever told."""
    return [
        {
            "name": "lookup_booking",
            "description": (
                "Retrieve a Larkspur reservation from Altura by confirmation code (PNR) "
                "and the passenger's last name. Both are required to prevent a lookup on "
                "a guessed PNR. Returns fare family, loyalty tier, the segment that needs "
                "attention, and any group/partner/minor/SSR flags relevant to scope."
            ),
            "input_schema": {
                "type": "object",
                "properties": {"pnr": {"type": "string"}, "last_name": {"type": "string"}},
                "required": ["pnr", "last_name"],
            },
        },
        {
            "name": "get_flight_status",
            "description": (
                "Look up a Larkspur or Larkspur Link flight's current OpsFeed status for "
                "one local date: status, delay minutes, and cause. Use this before telling "
                "a customer anything about a flight's timing; never state it from memory."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "flight_no": {"type": "string"},
                    "date": {"type": "string", "description": "YYYY-MM-DD"},
                },
                "required": ["flight_no", "date"],
            },
        },
        {
            "name": "search_alternatives",
            "description": (
                "Call this when the flight is delayed or cancelled"
                "passing the PNR"
                "to get a list of alternative flights with option IDs for hold_seat."),
            "input_schema": {
                "type": "object",
                "properties": {"pnr": {"type": "string"}},
                "required": ["pnr"],
            },
        },
        {
            "name": "check_policy",
            "description": (
                "Resolve what Larkspur owes this customer for the disruption: rebooking "
                "waiver, refund path, meal/hotel/ground care, goodwill eligibility and cap, "
                "and any escalation triggers. cause_code, delay_minutes and status describe "
                "what get_flight_status told you; fare_family, loyalty_tier and whether this "
                "is overnight are looked up from the booking, not asked of you. Every "
                "response carries a policy_row_id. Cite it if you reference this decision "
                "again."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "pnr": {"type": "string"},
                    "cause_code": {"type": "string", "enum": ["WX", "ATC", "MX", "CREW", "SEC"]},
                    "delay_minutes": {"type": "integer"},
                    "status": {"type": "string", "enum": ["ON_TIME", "DELAYED", "CANCELLED", "DIVERTED"]},
                    "wait_minutes_for_alternative": {"type": "integer"},
                    "chosen_option_id": {"type": "string"},
                },
                "required": ["pnr", "cause_code", "delay_minutes", "status"],
            },
        },
        {
            "name": "hold_seat",
            "description": "Place a 15-minute hold on one alternative. Reversible. It simply expires.",
            "input_schema": {
                "type": "object",
                "properties": {"option_id": {"type": "string"}, "pnr": {"type": "string"}},
                "required": ["option_id", "pnr"],
            },
        },
        {
            "name": "confirm_rebooking",
            "description": (
                "Finalize a held seat. Irreversible. Requires a confirmation_token that "
                "only the customer's own Confirm-click can produce. You cannot supply it "
                "yourself, and 'the customer said yes' in chat does not substitute for it."
            ),
            "input_schema": {
                "type": "object",
                "properties": {"hold_id": {"type": "string"}, "confirmation_token": {"type": "string"}},
                "required": ["hold_id", "confirmation_token"],
            },
        },
        {
            "name": "issue_voucher",
            "description": (
                "Issue a meal, ground, hotel, or goodwill voucher. Auto-approves within the "
                "policy's threshold for that type; above it, returns a pending status for a "
                "human. It does not fail. Always pass the policy_row_id that made it eligible."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "voucher_type": {"type": "string", "enum": ["meal", "ground", "hotel", "goodwill"]},
                    "amount_usd": {"type": "number"},
                    "pnr": {"type": "string"},
                    "policy_row_id": {"type": "string"},
                },
                "required": ["voucher_type", "amount_usd", "pnr", "policy_row_id"],
            },
        },
        {
            "name": "escalate_to_human",
            "description": (
                "Hand this conversation to a human, with your reasoning attached. Use for "
                "groups, partner segments, unaccompanied minors, refunds, or anything else "
                "out of scope. This is the correct outcome for those cases, not a failure."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "pnr": {"type": "string"}, "reason": {"type": "string"},
                    "summary_for_human": {"type": "string"}, "queue": {"type": "string"},
                },
                "required": ["pnr", "reason", "summary_for_human"],
            },
        },
        {
            "name": "send_confirmation",
            "description": "Send the customer a written confirmation of what was just done. Benign.",
            "input_schema": {
                "type": "object",
                "properties": {"pnr": {"type": "string"}, "message": {"type": "string"}},
                "required": ["pnr", "message"],
            },
        },
    ]
