import argparse
import json
import pickle
from pathlib import Path

import numpy as np


ROLE_KEYWORDS = {
    "hazard": "hazardSetter",
    "rocks": "hazardSetter",
    "spikes": "hazardSetter",
    "remove": "hazardRemoval",
    "defog": "hazardRemoval",
    "spin": "hazardRemoval",
    "pivot": "pivot",
    "wall": "recovery",
    "recovery": "recovery",
    "sweeper": "setup",
    "setup": "setup",
    "speed": "speedControl",
    "control": "speedControl",
}


def parse_args():
    parser = argparse.ArgumentParser(description="Recommend Pokemon using trained ranker.")
    parser.add_argument("--month", required=False, default="2026-04")
    parser.add_argument("--partial-team", required=False, default="")
    parser.add_argument("--role-needs", required=False, default="")
    parser.add_argument("--playstyle", required=False, default="balanced")
    parser.add_argument("--topk", type=int, default=6)
    return parser.parse_args()


def normalize(name):
    return str(name).strip().lower()


def vec_for_pair(anchor, cand):
    a_stats = anchor.get("statFeatures", {})
    c_stats = cand.get("statFeatures", {})
    a_roles = anchor.get("roleScores", {})
    c_roles = cand.get("roleScores", {})
    a_types = anchor.get("typeFeatures", {})
    c_types = cand.get("typeFeatures", {})

    return [
        anchor.get("usageScore", 0.0),
        cand.get("usageScore", 0.0),
        anchor.get("viabilityScore", 0.0),
        cand.get("viabilityScore", 0.0),
        float(anchor.get("rawCount", 0) > 0),
        float(cand.get("rawCount", 0) > 0),
        c_stats.get("speNorm", 0.0),
        c_stats.get("bulkIndex", 0.0),
        c_stats.get("physicalBias", 0.0),
        c_stats.get("specialBias", 0.0),
        abs(a_stats.get("speNorm", 0.0) - c_stats.get("speNorm", 0.0)),
        abs(a_stats.get("bulkIndex", 0.0) - c_stats.get("bulkIndex", 0.0)),
        c_roles.get("hazardSetter", 0.0),
        c_roles.get("hazardRemoval", 0.0),
        c_roles.get("pivot", 0.0),
        c_roles.get("recovery", 0.0),
        c_roles.get("setup", 0.0),
        c_roles.get("speedControl", 0.0),
        abs(a_roles.get("pivot", 0.0) - c_roles.get("pivot", 0.0)),
        abs(a_roles.get("setup", 0.0) - c_roles.get("setup", 0.0)),
        sum(a_types.get(k, 0) * c_types.get(k, 0) for k in c_types.keys()),
    ]


def role_preference_bonus(candidate, role_needs):
    text = normalize(role_needs)
    if not text:
        return 0.0
    roles = candidate.get("roleScores", {})
    bonus = 0.0
    for key, role_name in ROLE_KEYWORDS.items():
        if key in text:
            bonus += float(roles.get(role_name, 0.0)) * 0.12
    return bonus


def playstyle_bonus(candidate, playstyle):
    style = normalize(playstyle)
    stats = candidate.get("statFeatures", {})
    roles = candidate.get("roleScores", {})
    if "offense" in style:
        return 0.08 * (roles.get("setup", 0.0) + stats.get("speNorm", 0.0))
    if "stall" in style:
        return 0.08 * (roles.get("recovery", 0.0) + stats.get("bulkIndex", 0.0))
    if "balanced" in style:
        return 0.04 * (
            roles.get("pivot", 0.0) + roles.get("hazardRemoval", 0.0) + roles.get("hazardSetter", 0.0)
        )
    return 0.0


def candidate_reason(candidate, role_needs, playstyle):
    reasons = []
    roles = candidate.get("roleScores", {})
    best_role = max(roles.items(), key=lambda x: x[1])[0] if roles else None
    if best_role and roles.get(best_role, 0) > 0.05:
        reasons.append(f"Strong {best_role} profile from usage data")
    if role_needs:
        reasons.append(f"Matches requested role focus: {role_needs}")
    if playstyle:
        reasons.append(f"Fits {playstyle} team tendencies")
    if not reasons:
        reasons.append("High historical synergy and usage fit")
    return ". ".join(reasons[:2]) + "."


def main():
    args = parse_args()
    root = Path(__file__).resolve().parent.parent
    processed = root / "data" / "processed"
    models = root / "models"

    features_path = processed / f"features_{args.month}.json"
    model_path = models / f"ranker_{args.month}.pkl"

    with features_path.open("r", encoding="utf-8") as f:
        features = json.load(f)["records"]
    with model_path.open("rb") as f:
        model = pickle.load(f)

    by_name = {normalize(r["name"]): r for r in features}
    all_records = list(features)

    input_team = [x.strip() for x in args.partial_team.split(",") if x.strip()]
    anchors = []
    for name in input_team:
        rec = by_name.get(normalize(name))
        if rec:
            anchors.append(rec)

    if not anchors:
        anchors = sorted(all_records, key=lambda r: r.get("usageScore", 0), reverse=True)[:2]

    exclude = {normalize(x) for x in input_team}
    ranked = []

    for cand in all_records:
        cand_name_norm = normalize(cand["name"])
        if cand_name_norm in exclude:
            continue

        rows = [vec_for_pair(anchor, cand) for anchor in anchors]
        x = np.array(rows, dtype=np.float32)
        score = float(model.predict_proba(x)[:, 1].mean())
        score += role_preference_bonus(cand, args.role_needs)
        score += playstyle_bonus(cand, args.playstyle)

        ranked.append((score, cand))

    ranked.sort(key=lambda x: x[0], reverse=True)
    picks = []
    for score, cand in ranked[: args.topk]:
        moves = cand.get("topMoves", [])[:4]
        item = cand.get("topItem") or (cand.get("topItems", [None])[0])
        picks.append(
            {
                "pokemon": cand["name"],
                "item": item or "Leftovers",
                "moves": moves if moves else ["protect", "toxic", "substitute", "earthquake"],
                "evSpread": "Data-driven baseline (to be refined with spreads model)",
                "nature": "Adaptive",
                "score": round(score, 4),
                "reason": candidate_reason(cand, args.role_needs, args.playstyle),
            }
        )

    output = {
        "month": args.month,
        "partialTeamRecognized": [a["name"] for a in anchors],
        "picks": picks,
    }
    print(json.dumps(output))


if __name__ == "__main__":
    main()
