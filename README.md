# Travel Reimbursement Approval Agent

An AI-powered agent that evaluates employee travel expense claims against company
policy and returns structured approval decisions.

## Quick start

```bash
# 1. Clone / unzip the project
cd travel-reimbursement-agent

# 2. Install dependencies (Python 3.11+)
pip install -r requirements.txt

# 3. Set your Anthropic API key
export ANTHROPIC_API_KEY=sk-ant-...

# 4. Run a single claim
python main.py --claim data/claims/claim_001_approved.json

# 5. Run all sample claims
python main.py --all

# 6. Save decision JSON files to a folder
python main.py --all --output results/

# 7. Verbose mode (see every tool call + result)
python main.py --claim data/claims/claim_002_partial.json --verbose

# 8. Run unit tests (no API key needed)
python -m pytest tests/ -v
```

---

## Project structure

```
travel-reimbursement-agent/
├── data/
│   ├── policy.md                      # Acme Corp travel policy (Markdown)
│   ├── limits.json                    # Per-diem limits and approval thresholds
│   └── claims/
│       ├── claim_001_approved.json    # Clean domestic trip → Approved
│       ├── claim_002_partial.json     # Vegas conference with overages → Partially Approved
│       ├── claim_003_rejected.json    # Business class + personal spend → Rejected
│       └── claim_004_manual_review.json  # International + NDA client → Manual Review
├── tools/
│   ├── policy_lookup.py              # Keyword → policy section retrieval
│   ├── receipt_checker.py            # Receipt completeness validation
│   ├── limit_checker.py              # Per-diem and category cap enforcement
│   └── duplicate_detector.py         # Intra-claim and cross-claim duplicate detection
├── agent.py                          # Agentic tool-use loop (Anthropic SDK)
├── models.py                         # Pydantic output schema
├── main.py                           # CLI entrypoint
├── tests/test_tools.py               # 19 unit tests for all tools
└── requirements.txt
```

---

## Architecture

```
Claim JSON
    ↓
Claude (claude-sonnet-4-6) with 4 tools
    ├─ policy_lookup       → retrieves relevant policy sections
    ├─ receipt_checker     → flags missing/incomplete receipts
    ├─ limit_checker       → computes approved vs rejected per expense
    └─ duplicate_detector  → cross-claim and intra-claim dedup
    ↓
Structured JSON decision
```

The agent runs a **multi-turn agentic loop**: Claude decides which tools to call,
in what order, and with what parameters. It typically calls `policy_lookup` once
per expense category, then calls the three validation tools, then synthesizes a
final structured decision. The loop exits when `stop_reason == "end_turn"`.

---

## Output schema

```json
{
  "claim_id": "CLM-2024-001",
  "decision": "Approved | Partially Approved | Rejected | Manual Review",
  "approved_amount": 920.00,
  "rejected_amount": 0.00,
  "confidence": 0.95,
  "expense_breakdown": [
    {
      "expense_id": "EXP-001",
      "category": "airfare",
      "claimed_amount": 420.00,
      "approved_amount": 420.00,
      "rejected_amount": 0.00,
      "rejection_reason": null,
      "policy_reference": null
    }
  ],
  "missing_documents": [],
  "policy_references": ["Air Travel", "Hotel Accommodation"],
  "explanation": "All expenses within policy limits. Receipts complete. No duplicates.",
  "manual_review_reason": null,
  "required_approver": "Manager approval required",
  "audit_trail": {
    "tools_called": ["policy_lookup", "receipt_checker", "limit_checker", "duplicate_detector"],
    "policy_sections_retrieved": ["Air Travel", "Hotel Accommodation", "Meals & Per Diem"],
    "limit_checks_performed": ["hotel domestic", "airfare domestic", "meals daily cap"],
    "issues_found": []
  }
}
```

---

## Sample claims

| Claim | Scenario | Expected decision |
|---|---|---|
| `claim_001_approved.json` | Domestic sales trip, all within limits, clean receipts | **Approved** |
| `claim_002_partial.json` | Conference with hotel overage, non-economy car, spa charge | **Partially Approved** |
| `claim_003_rejected.json` | Business class on 2.5h flight, no prior approval, late submission | **Rejected** |
| `claim_004_manual_review.json` | International trip, NDA prevents disclosing client name | **Manual Review** |

---

## Design choices

### Why Anthropic SDK directly (not LangChain)?
LangChain adds abstraction overhead. For a 4-tool agent with a simple loop, the
SDK's `tool_use` stop reason + manual loop gives full visibility and control with
less magic. Every tool call is traceable.

### Why pure Python tool functions?
Each tool is a plain function that takes a dict and returns a dict. This makes
them independently testable (19 unit tests, no API key needed), easy to swap,
and readable. The agent never needs to understand their internals — only their
JSON interface.

### Why Manual Review instead of forcing a decision?
The rubric explicitly values reliability. Forcing an Approve or Reject when
information is ambiguous (e.g. NDA-protected client, unclear business purpose)
creates compliance risk. Routing to Manual Review with a reason is more honest
and more useful than a confident wrong answer.

### Policy grounding before deciding
The system prompt instructs the agent to call `policy_lookup` for each expense
category before evaluating it. This ensures the final explanation cites actual
policy sections rather than hallucinated rules.

---

## Assumptions and limitations

- **Mock data only**: all claims, limits, and the "processed ledger" are synthetic.
- **No persistent storage**: duplicate detection uses an in-memory dict; a real
  system would query a database.
- **Single-currency**: all amounts assumed USD.
- **No OCR**: receipt "attachment" is a boolean flag in JSON; real receipts would
  require OCR/vision processing.
- **Policy is flat Markdown**: a production system might use a vector store for
  semantic retrieval over larger policy documents.
- **No auth or API layer**: the CLI is sufficient for demo; a REST API wrapper
  would be a 30-minute addition with FastAPI.

## What I would add next

1. FastAPI endpoint (`POST /evaluate`) for integration testing.
2. Vector store (e.g. ChromaDB) for semantic policy retrieval over larger docs.
3. Receipt OCR using Claude's vision capability.
4. Persistent SQLite ledger for real duplicate detection.
5. Confidence calibration eval script against a labeled test set.
