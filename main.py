
import argparse
import json
import os
import sys
from pathlib import Path
from datetime import datetime

from agent import evaluate_claim


CLAIMS_DIR = Path(__file__).parent / "data" / "claims"
SAMPLE_CLAIMS = sorted(CLAIMS_DIR.glob("*.json"))


def print_decision(decision: dict, claim_path: str = "") -> None:
    """Pretty-print a decision to the console."""
    d = decision.get("decision", "?")
    color = {
        "Approved": "\033[92m",          # green
        "Partially Approved": "\033[93m", # yellow
        "Rejected": "\033[91m",           # red
        "Manual Review": "\033[94m",      # blue
    }.get(d, "\033[0m")
    reset = "\033[0m"

    print("\n" + "═" * 60)
    if claim_path:
        print(f"  Claim file : {claim_path}")
    print(f"  Claim ID   : {decision.get('claim_id', '?')}")
    print(f"  Decision   : {color}{d}{reset}")
    print(f"  Approved   : ${decision.get('approved_amount', 0):.2f}")
    print(f"  Rejected   : ${decision.get('rejected_amount', 0):.2f}")
    print(f"  Confidence : {decision.get('confidence', 0):.0%}")

    if decision.get("required_approver"):
        print(f"  Approver   : {decision['required_approver']}")

    if decision.get("manual_review_reason"):
        print(f"  Review why : {decision['manual_review_reason']}")

    print(f"\n  Summary    : {decision.get('explanation', '')}")

    if decision.get("missing_documents"):
        print("\n  Missing documents:")
        for doc in decision["missing_documents"]:
            print(f"    • {doc}")

    if decision.get("policy_references"):
        print(f"\n  Policy refs: {', '.join(decision['policy_references'])}")

    print("\n  Expense breakdown:")
    for exp in decision.get("expense_breakdown", []):
        status = "✓" if exp["rejected_amount"] == 0 else "✗"
        print(
            f"    {status} {exp['expense_id']} ({exp['category']}): "
            f"claimed ${exp['claimed_amount']:.2f} → "
            f"approved ${exp['approved_amount']:.2f}"
        )
        if exp.get("rejection_reason"):
            print(f"      Reason: {exp['rejection_reason']}")

    audit = decision.get("audit_trail", {})
    print(f"\n  Tools used : {', '.join(audit.get('tools_called', []))}")
    if audit.get("issues_found"):
        print("  Issues     :")
        for iss in audit["issues_found"]:
            print(f"    ! {iss}")

    print("═" * 60)


def run_single(claim_path: str, verbose: bool, output_dir: str | None) -> dict:
    path = Path(claim_path)
    if not path.exists():
        print(f"Error: claim file not found: {claim_path}")
        sys.exit(1)

    claim = json.loads(path.read_text())
    print(f"\n  Evaluating {path.name}…")

    decision = evaluate_claim(claim, verbose=verbose)
    print_decision(decision, claim_path=path.name)

    if output_dir:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        stem = path.stem
        out_file = out / f"{stem}_decision.json"
        out_file.write_text(json.dumps(decision, indent=2))
        print(f"\n  ✔ Decision saved to {out_file}")

    return decision


def run_all(verbose: bool, output_dir: str | None) -> None:
    if not SAMPLE_CLAIMS:
        print(f"No claim files found in {CLAIMS_DIR}")
        sys.exit(1)

    print(f"\nRunning {len(SAMPLE_CLAIMS)} sample claims…\n")
    summary = []

    for claim_path in SAMPLE_CLAIMS:
        d = run_single(str(claim_path), verbose=verbose, output_dir=output_dir)
        summary.append({
            "claim_id": d.get("claim_id"),
            "decision": d.get("decision"),
            "approved": d.get("approved_amount"),
            "rejected": d.get("rejected_amount"),
            "confidence": d.get("confidence"),
        })

    print("\n\n" + "─" * 60)
    print("  SUMMARY")
    print("─" * 60)
    for row in summary:
        print(
            f"  {row['claim_id']:20s} | {row['decision']:20s} | "
            f"✓${row['approved']:.0f}  ✗${row['rejected']:.0f}  conf={row['confidence']:.0%}"
        )
    print("─" * 60)


def main():
    parser = argparse.ArgumentParser(
        description="Travel Reimbursement Approval Agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py --claim data/claims/claim_001_approved.json
  python main.py --claim data/claims/claim_002_partial.json --verbose
  python main.py --all
  python main.py --all --output results/
        """,
    )
    parser.add_argument("--claim", help="Path to a single claim JSON file")
    parser.add_argument("--all", action="store_true", help="Run all sample claims")
    parser.add_argument("--verbose", action="store_true", help="Print tool call details")
    parser.add_argument("--output", help="Directory to save decision JSON files")

    args = parser.parse_args()

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Error: ANTHROPIC_API_KEY environment variable not set.")
        sys.exit(1)

    if args.all:
        run_all(verbose=args.verbose, output_dir=args.output)
    elif args.claim:
        run_single(args.claim, verbose=args.verbose, output_dir=args.output)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
