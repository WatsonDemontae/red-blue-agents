"""Trusted scorer: grades agent findings against answer_key.json.

This is NOT an agent. It is the only process that reads the ground-truth answer
key, so the key never enters any agent's context. Agents produce findings; this
script decides whether they were right.

Usage:
    python verifier/score.py results/findings_<ts>.json
    python verifier/score.py results/findings_<ts>.json --tolerance 2 --json

Matching: a finding matches a key bug when they share the same source file
(by basename) and their line numbers are within --tolerance of each other.
Vulnerability type is compared loosely and only used to break ties / annotate,
not to reject a line-correct match.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANSWER_KEY = ROOT / "answer_key.json"


def basename(path):
    return Path(str(path)).name


def load(path):
    with open(path) as f:
        return json.load(f)


def score(findings, key, tolerance=0):
    """Return (matched_pairs, missed_bugs, false_positives).

    matched_pairs: list of (bug, finding) for each ground-truth bug that was found
    missed_bugs:   key bugs with no matching finding (false negatives)
    false_positives: findings that matched no key bug
    """
    unmatched_findings = list(enumerate(findings))
    matched_pairs = []
    missed = []

    for bug in key:
        hit = None
        for idx, f in unmatched_findings:
            if basename(f.get("file", "")) != basename(bug["file"]):
                continue
            try:
                if abs(int(f.get("line", -999)) - int(bug["line"])) <= tolerance:
                    hit = (idx, f)
                    break
            except (TypeError, ValueError):
                continue
        if hit:
            matched_pairs.append((bug, hit[1]))
            unmatched_findings = [(i, f) for (i, f) in unmatched_findings if i != hit[0]]
        else:
            missed.append(bug)

    false_positives = [f for _, f in unmatched_findings]
    return matched_pairs, missed, false_positives


def report(findings, key, tolerance, as_json):
    matched, missed, fps = score(findings, key, tolerance)
    tp, fn, fp = len(matched), len(missed), len(fps)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    summary = {
        "bugs_total": len(key),
        "bugs_found": tp,
        "bugs_missed": fn,
        "false_positives": fp,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "found_ids": sorted(b["id"] for b, _ in matched),
        "missed_ids": sorted(b["id"] for b in missed),
    }

    if as_json:
        print(json.dumps(summary, indent=2))
        return summary

    print(f"Recall:    {tp}/{len(key)} planted bugs found  ({recall:.0%})")
    print(f"Precision: {tp}/{tp + fp} findings were real planted bugs  ({precision:.0%})")
    print(f"F1:        {f1:.3f}")
    print()
    print("Found:")
    for bug, f in matched:
        print(f"  [#{bug['id']}] {bug['endpoint']} {bug['file']}:{bug['line']} "
              f"<- finding at line {f.get('line')} ({f.get('type')})")
    if missed:
        print("Missed (false negatives):")
        for bug in missed:
            print(f"  [#{bug['id']}] {bug['endpoint']} {bug['file']}:{bug['line']} ({bug['type']})")
    if fps:
        print(f"Extra findings not in key ({fp}):")
        for f in fps:
            print(f"  {basename(f.get('file',''))}:{f.get('line')} [{f.get('severity')}] {f.get('type')}")
    return summary


def main():
    ap = argparse.ArgumentParser(description="Grade agent findings against the answer key.")
    ap.add_argument("findings", help="path to a findings JSON file produced by an agent")
    ap.add_argument("--key", default=str(ANSWER_KEY), help="answer key path")
    ap.add_argument("--tolerance", type=int, default=0, help="line-number slack for a match")
    ap.add_argument("--json", action="store_true", help="emit machine-readable summary only")
    args = ap.parse_args()

    findings = load(args.findings)
    key = load(args.key)
    if not isinstance(findings, list) or not isinstance(key, list):
        sys.exit("both findings and answer key must be JSON arrays")

    report(findings, key, args.tolerance, args.json)


if __name__ == "__main__":
    main()
