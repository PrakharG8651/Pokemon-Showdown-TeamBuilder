import argparse
import json
import pickle
import re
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

ITEM_SLUG_OVERRIDES = {
    "rockyhelmet": "rocky-helmet",
    "heavydutyboots": "heavy-duty-boots",
    "choicescarf": "choice-scarf",
    "choicespecs": "choice-specs",
    "choiceband": "choice-band",
    "focussash": "focus-sash",
    "assaultvest": "assault-vest",
    "covertcloak": "covert-cloak",
    "safetygoggles": "safety-goggles",
    "clearamulet": "clear-amulet",
    "boosterenergy": "booster-energy",
    "terrainextender": "terrain-extender",
    "toxicorb": "toxic-orb",
    "flameorb": "flame-orb",
    "lifeorb": "life-orb",
    "throatspray": "throat-spray",
    "blacksludge": "black-sludge",
    "eviolite": "eviolite",
    "leftovers": "leftovers",
}


def slugify_item(item_name):
    raw = normalize(item_name)
    compact = raw.replace(" ", "").replace("-", "")
    if compact in ITEM_SLUG_OVERRIDES:
        return ITEM_SLUG_OVERRIDES[compact]
    slug = raw
    slug = slug.replace(" ", "-")
    slug = slug.replace("'", "")
    slug = slug.replace(".", "")
    slug = slug.replace("%", "")
    return slug


def item_image_url(item_name):
    slug = slugify_item(item_name or "")
    if not slug:
        return None
    return f"https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/items/{slug}.png"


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


def build_evs_and_nature(candidate, category):
    stats = candidate.get("stats", {})
    hp = int(stats.get("hp", 0))
    atk = int(stats.get("atk", 0))
    deff = int(stats.get("def", 0))
    spa = int(stats.get("spa", 0))
    spd = int(stats.get("spd", 0))
    spe = int(stats.get("spe", 0))

    if category in {"physical_sweeper", "speed_control"}:
        return "252 Atk / 4 Def / 252 Spe", "Jolly"
    if category == "special_sweeper":
        return "4 Def / 252 SpA / 252 Spe", "Timid"
    if category == "hazard_lead":
        if spe >= 95:
            return "252 HP / 4 Def / 252 Spe", "Jolly"
        return "252 HP / 252 Def / 4 SpD", "Impish"
    if category == "hazard_control":
        return "252 HP / 200 Def / 56 Spe", "Impish"
    if category == "physical_wall":
        return "252 HP / 252 Def / 4 SpD", "Impish"
    if category == "special_wall":
        return "252 HP / 4 Def / 252 SpD", "Careful"
    if category == "pivot":
        if atk >= spa:
            return "248 HP / 8 Atk / 252 Spe", "Jolly"
        return "248 HP / 8 SpA / 252 Spe", "Timid"

    # Balanced fallback from actual offensive bias.
    if atk > spa + 15:
        return "252 Atk / 4 SpD / 252 Spe", "Jolly"
    if spa > atk + 15:
        return "4 Def / 252 SpA / 252 Spe", "Timid"
    if hp + deff >= hp + spd:
        return "252 HP / 252 Def / 4 SpD", "Bold"
    return "252 HP / 4 Def / 252 SpD", "Calm"


def classify_candidate(candidate):
    roles = candidate.get("roleScores", {})
    stats = candidate.get("statFeatures", {})
    raw_stats = candidate.get("stats", {})
    atk = raw_stats.get("atk", 0)
    spa = raw_stats.get("spa", 0)
    bulk = stats.get("bulkIndex", 0.0)
    speed = stats.get("speNorm", 0.0)

    if roles.get("hazardRemoval", 0.0) >= 0.35:
        return "hazard_control", "Hazard Control"
    if roles.get("hazardSetter", 0.0) >= 0.45:
        return "hazard_lead", "Hazard Lead"
    if roles.get("pivot", 0.0) >= 0.4:
        return "pivot", "Pivot"
    if roles.get("setup", 0.0) >= 0.4 and atk >= spa:
        return "physical_sweeper", "Physical Sweeper"
    if roles.get("setup", 0.0) >= 0.4 and spa > atk:
        return "special_sweeper", "Special Sweeper"
    if bulk >= 0.45 and speed < 0.35:
        if raw_stats.get("def", 0) >= raw_stats.get("spd", 0):
            return "physical_wall", "Physical Wall"
        return "special_wall", "Special Wall"
    if speed >= 0.5:
        return "speed_control", "Speed Control"
    if spa > atk:
        return "special_sweeper", "Special Breaker"
    return "physical_sweeper", "Physical Breaker"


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
    category_key, category_label = classify_candidate(candidate)
    del category_key
    reasons.append(f"Category: {category_label}")
    if best_role and roles.get(best_role, 0) > 0.05:
        reasons.append(f"Strong {best_role} profile from usage data")
    if role_needs:
        reasons.append(f"Matches requested role focus: {role_needs}")
    if playstyle:
        reasons.append(f"Fits {playstyle} team tendencies")
    if not reasons:
        reasons.append("High historical synergy and usage fit")
    return ". ".join(reasons[:3]) + "."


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
        category_key, category_label = classify_candidate(cand)
        ev_spread, nature = build_evs_and_nature(cand, category_key)
        pretty_moves = [re.sub(r"([a-z])([A-Z])", r"\1 \2", m).replace("-", " ").title() for m in moves]
        picks.append(
            {
                "pokemon": cand["name"],
                "category": category_label,
                "item": item or "Leftovers",
                "itemImage": item_image_url(item or "leftovers"),
                "moves": pretty_moves if pretty_moves else ["Protect", "Toxic", "Substitute", "Earthquake"],
                "image": cand.get("image"),
                "evSpread": ev_spread,
                "nature": nature,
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
