import json
import os
from typing import Any

import anthropic
from tools.policy_lookup import policy_lookup
from tools.receipt_checker import receipt_checker
from tools.limit_checker import limit_checker
from tools.duplicate_detector import duplicate_detector


# ── Tool definitions (sent to Claude) ─────────────────────────────────────────

TOOLS: list[dict] = [
    {
        "name": "policy_lookup",
        "description": (
            "Look up relevant sections of the travel reimbursement policy for a given "
            "expense category and keywords. Call this FIRST before evaluating any expense "
            "to ground your reasoning in policy text."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "category": {
                    "type": "string",
                    "description": "Expense category: airfare, hotel, meals, ground_transport, other",
                },
                "keywords": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Extra keywords to search, e.g. ['business class', 'receipt', 'approval']",
                },
            },
            "required": ["category"],
        },
    },
    {
        "name": "receipt_checker",
        "description": (
            "Check whether receipts are attached and complete for all expenses in the claim. "
            "Returns missing and incomplete receipt details."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "expenses": {
                    "type": "array",
                    "description": "Full list of expense objects from the claim.",
                    "items": {"type": "object"},
                },
            },
            "required": ["expenses"],
        },
    },
    {
        "name": "limit_checker",
        "description": (
            "Check each expense against per-diem limits, category caps, and non-reimbursable rules. "
            "Returns per-expense approved/rejected amounts with policy reasons."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "expenses": {
                    "type": "array",
                    "description": "Full list of expense objects from the claim.",
                    "items": {"type": "object"},
                },
                "trip_type": {
                    "type": "string",
                    "enum": ["domestic", "international"],
                    "description": "Whether the trip is domestic or international.",
                },
            },
            "required": ["expenses", "trip_type"],
        },
    },
    {
        "name": "duplicate_detector",
        "description": (
            "Detect duplicate expenses within this claim and against previously processed claims. "
            "Flags cross-claim duplicates that should trigger rejection."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "claim_id": {"type": "string", "description": "The claim ID being processed."},
                "employee_id": {"type": "string", "description": "Employee ID from the claim."},
                "expenses": {
                    "type": "array",
                    "description": "Full list of expense objects from the claim.",
                    "items": {"type": "object"},
                },
            },
            "required": ["claim_id", "employee_id", "expenses"],
        },
    },
]


TOOL_FUNCTIONS = {
    "policy_lookup": lambda args: policy_lookup(**args),
    "receipt_checker": lambda args: receipt_checker(**args),
    "limit_checker": lambda args: limit_checker(**args),
    "duplicate_detector": lambda args: duplicate_detector(**args),
}


def _execute_tool(tool_name: str, tool_input: dict) -> Any:
    """Execute a tool by name and return its result."""
    fn = TOOL_FUNCTIONS.get(tool_name)
    if not fn:
        return {"error": f"Unknown tool: {tool_name}"}
    try:
        return fn(tool_input)
    except Exception as e:
        return {"error": str(e)}


SYSTEM_PROMPT = """You are a Travel Reimbursement Approval Agent for Acme Corp.

Your job is to evaluate employee travel expense claims and return a structured decision.

## Workflow (always follow this order)
1. Call `policy_lookup` for each unique expense category in the claim.
2. Call `receipt_checker` on all expenses to identify missing or incomplete receipts.
3. Call `limit_checker` on all expenses with the correct trip type.
4. Call `duplicate_detector` to check for duplicate submissions.
5. Synthesize all tool results into a final structured decision.

## Decision rules
- **Approved**: All expenses comply with policy, receipts complete, no duplicates.
- **Partially Approved**: Some expenses exceed limits, are missing receipts, or are non-reimbursable. Approve the policy-compliant portion.
- **Rejected**: Major violations (business class on short flight without approval, entirely personal expenses, duplicate submission, no prior approval when required, claim submitted >30 days after travel).
- **Manual Review**: Use this when you are uncertain, when business purpose is unclear/missing, when policy exceptions may apply, or when confidence is below 0.70.

## Confidence scoring
- Start at 1.0. Deduct:
  - 0.20 for each missing receipt on an expense >$25
  - 0.15 for each incomplete receipt
  - 0.10 for each policy limit exceeded
  - 0.20 for unclear/missing business purpose
  - 0.25 for duplicate flags
  - 0.30 for missing prior approval when required
- If confidence drops below 0.70, route to Manual Review.

## Output format
Return ONLY a valid JSON object matching this schema — no markdown, no explanation outside the JSON:

{
  "claim_id": "string",
  "decision": "Approved" | "Partially Approved" | "Rejected" | "Manual Review",
  "approved_amount": float,
  "rejected_amount": float,
  "confidence": float (0.0–1.0),
  "expense_breakdown": [
    {
      "expense_id": "string",
      "category": "string",
      "claimed_amount": float,
      "approved_amount": float,
      "rejected_amount": float,
      "rejection_reason": "string or null",
      "policy_reference": "string or null"
    }
  ],
  "missing_documents": ["list of strings"],
  "policy_references": ["list of policy sections cited"],
  "explanation": "Plain English 2–4 sentence summary",
  "manual_review_reason": "string or null",
  "required_approver": "string or null",
  "audit_trail": {
    "tools_called": ["list"],
    "policy_sections_retrieved": ["list"],
    "limit_checks_performed": ["list"],
    "issues_found": ["list"]
  }
}
"""


def evaluate_claim(claim: dict, verbose: bool = False) -> dict:
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    claim_json = json.dumps(claim, indent=2)
    user_message = f"Please evaluate this travel reimbursement claim:\n\n```json\n{claim_json}\n```"

    messages: list[dict] = [{"role": "user", "content": user_message}]
    tools_called: list[str] = []

    while True:
        response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=4096,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
        )

        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "tool_use":
            tool_results = []

            for block in response.content:
                if block.type != "tool_use":
                    continue

                tool_name = block.name
                tool_input = block.input
                tools_called.append(tool_name)

                if verbose:
                    print(f"\n[TOOL CALL] {tool_name}")
                    print(f"  Input: {json.dumps(tool_input, indent=4)}")

                result = _execute_tool(tool_name, tool_input)

                if verbose:
                    print(f"  Result: {json.dumps(result, indent=4)[:500]}...")

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps(result),
                })

            messages.append({"role": "user", "content": tool_results})

        elif response.stop_reason == "end_turn":
           
            for block in response.content:
                if hasattr(block, "text"):
                    raw = block.text.strip()
                    
                    if raw.startswith("```"):
                        raw = raw.split("```")[1]
                        if raw.startswith("json"):
                            raw = raw[4:]
                    decision = json.loads(raw.strip())
            
                    if "audit_trail" in decision:
                        if not decision["audit_trail"].get("tools_called"):
                            decision["audit_trail"]["tools_called"] = tools_called
                    return decision

            raise ValueError("No text block found in final response.")
        else:
            raise RuntimeError(f"Unexpected stop_reason: {response.stop_reason}")
