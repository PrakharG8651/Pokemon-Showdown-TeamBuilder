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
    "priority": "priority",
    "status": "statusSpreader",
    "phaze": "phazer",
    "screen": "screens",
    "trick room": "trickRoom",
    "weather": "weatherSetter",
    "terrain": "terrainSetter",
    "cleric": "cleric",
    "wish": "wishSupport",
    "knock": "itemRemoval",
    "item": "itemRemoval",
    "stallbreak": "stallbreaker",
    "taunt": "stallbreaker",
    "trap": "trapping",
    "redirection": "redirection",
    "fake out": "fakeOut",
    "doubles": "doublesSupport",
}

HAZARD_ROLES = {"hazardSetter", "hazardRemoval"}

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

MOVE_NAME_OVERRIDES = {
    "stealthrock": "Stealth Rock",
    "stickyweb": "Sticky Web",
    "toxicspikes": "Toxic Spikes",
    "rapidspin": "Rapid Spin",
    "mortalspin": "Mortal Spin",
    "uturn": "U-turn",
    "voltswitch": "Volt Switch",
    "flipturn": "Flip Turn",
    "partingshot": "Parting Shot",
    "chillyreception": "Chilly Reception",
    "swordsdance": "Swords Dance",
    "nastyplot": "Nasty Plot",
    "dragondance": "Dragon Dance",
    "calmmind": "Calm Mind",
    "bulkup": "Bulk Up",
    "quiverdance": "Quiver Dance",
    "thunderwave": "Thunder Wave",
    "trickroom": "Trick Room",
    "icywind": "Icy Wind",
    "psychoboost": "Psycho Boost",
    "lightscreen": "Light Screen",
    "powertrip": "Power Trip",
    "populationbomb": "Population Bomb",
    "noretreat": "No Retreat",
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


def prettify_move(move_name):
    compact = normalize(move_name).replace(" ", "").replace("-", "")
    if compact in MOVE_NAME_OVERRIDES:
        return MOVE_NAME_OVERRIDES[compact]
    return re.sub(r"([a-z])([A-Z])", r"\1 \2", str(move_name)).replace("-", " ").title()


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

    if category in {"physical_sweeper", "physical_wallbreaker", "mixed_wallbreaker", "revenge_killer", "cleaner", "priority_attacker", "speed_control"}:
        return "252 Atk / 4 Def / 252 Spe", "Jolly"
    if category in {"special_sweeper", "special_wallbreaker"}:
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
    if category in {"pivot", "offensive_pivot"}:
        if atk >= spa:
            return "248 HP / 8 Atk / 252 Spe", "Jolly"
        return "248 HP / 8 SpA / 252 Spe", "Timid"
    if category in {"screens", "weather_setter", "terrain_setter", "trick_room", "doubles_support"}:
        return "252 HP / 4 Def / 252 Spe", "Timid"

    # Balanced fallback from actual offensive bias.
    if atk > spa + 15:
        return "252 Atk / 4 SpD / 252 Spe", "Jolly"
    if spa > atk + 15:
        return "4 Def / 252 SpA / 252 Spe", "Timid"
    if hp + deff >= hp + spd:
        return "252 HP / 252 Def / 4 SpD", "Bold"
    return "252 HP / 4 Def / 252 SpD", "Calm"


def classify_candidate(candidate, role_needs=""):
    requested = normalize(role_needs)
    roles = candidate.get("roleScores", {})
    stats = candidate.get("statFeatures", {})
    raw_stats = candidate.get("stats", {})
    atk = raw_stats.get("atk", 0)
    spa = raw_stats.get("spa", 0)
    bulk = stats.get("bulkIndex", 0.0)
    speed = stats.get("speNorm", 0.0)

    if "screens" in requested and roles.get("screens", 0.0) >= 0.08:
        return "screens", "Screens Setter"
    if "trick room" in requested and roles.get("trickRoom", 0.0) >= 0.04:
        return "trick_room", "Trick Room Setter"
    if "weather" in requested and roles.get("weatherSetter", 0.0) >= 0.04:
        return "weather_setter", "Weather Setter"
    if "terrain" in requested and roles.get("terrainSetter", 0.0) >= 0.04:
        return "terrain_setter", "Terrain Setter"
    if "status" in requested and roles.get("statusSpreader", 0.0) >= 0.08:
        return "status_spreader", "Status Spreader"
    if "cleric" in requested and roles.get("cleric", 0.0) >= 0.04:
        return "cleric", "Cleric"
    if "wish" in requested and roles.get("wishSupport", 0.0) >= 0.04:
        return "wish_support", "Wish Support"
    if "stallbreaker" in requested and roles.get("stallbreaker", 0.0) >= 0.08:
        return "stallbreaker", "Stallbreaker"
    if "priority" in requested and roles.get("priority", 0.0) >= 0.08:
        return "priority_attacker", "Priority Attacker"
    if "offensive pivot" in requested or "voltturn" in requested:
        return "offensive_pivot", "Offensive Pivot"
    if "defensive pivot" in requested:
        return "pivot", "Defensive Pivot"
    if "tank" in requested:
        return "physical_wall" if atk >= spa else "special_wall", "Tank"
    if "status absorber" in requested:
        return "special_wall", "Status Absorber"
    if "revenge" in requested:
        return "revenge_killer", "Revenge Killer"
    if "cleaner" in requested:
        return "cleaner", "Cleaner"
    if "wallbreaker" in requested and spa > atk:
        return "special_wallbreaker", "Special Wallbreaker"
    if "wallbreaker" in requested and atk >= spa:
        return "physical_wallbreaker", "Physical Wallbreaker"
    if "hazard removal" in requested and roles.get("hazardRemoval", 0.0) >= 0.12:
        return "hazard_control", "Hazard Control"
    if "hazard" in requested and roles.get("hazardSetter", 0.0) >= 0.15:
        return "hazard_lead", "Hazard Lead"
    if "physical wall" in requested and raw_stats.get("def", 0) >= raw_stats.get("spd", 0):
        return "physical_wall", "Physical Wall"
    if "special wall" in requested and raw_stats.get("spd", 0) >= raw_stats.get("def", 0):
        return "special_wall", "Special Wall"
    if "special sweeper" in requested and spa >= atk:
        return "special_sweeper", "Special Breaker"
    if "physical sweeper" in requested and atk >= spa:
        return "physical_sweeper", "Physical Breaker"

    if roles.get("hazardRemoval", 0.0) >= 0.16:
        return "hazard_control", "Hazard Control"
    if roles.get("hazardSetter", 0.0) >= 0.18:
        return "hazard_lead", "Hazard Lead"
    if roles.get("pivot", 0.0) >= 0.18:
        return "pivot", "Pivot"
    if roles.get("setup", 0.0) >= 0.1 and atk >= spa:
        return "physical_sweeper", "Physical Sweeper"
    if roles.get("setup", 0.0) >= 0.1 and spa > atk:
        return "special_sweeper", "Special Sweeper"
    if bulk >= 0.38 and speed < 0.45:
        if raw_stats.get("def", 0) >= raw_stats.get("spd", 0):
            return "physical_wall", "Physical Wall"
        return "special_wall", "Special Wall"
    if speed >= 0.5:
        return "speed_control", "Speed Control"
    if spa > atk:
        return "special_sweeper", "Special Breaker"
    return "physical_sweeper", "Physical Breaker"


def requested_role_fit(candidate, role_needs):
    text = normalize(role_needs)
    if not text:
        return 0.0

    roles = candidate.get("roleScores", {})
    stats = candidate.get("statFeatures", {})
    raw_stats = candidate.get("stats", {})
    checks = []

    if any(word in text for word in ["hazard setter", "hazards", "rocks", "spikes"]):
        checks.append(float(roles.get("hazardSetter", 0.0)))
    if any(word in text for word in ["hazard removal", "remove", "removal", "defog", "spin"]):
        checks.append(float(roles.get("hazardRemoval", 0.0)))
    if "pivot" in text:
        checks.append(float(roles.get("pivot", 0.0)))
    if "offensive pivot" in text or "voltturn" in text:
        checks.append(0.55 * float(roles.get("pivot", 0.0)) + 0.25 * float(stats.get("speNorm", 0.0)) + 0.2 * max(float(stats.get("physicalBias", 0.0)), float(stats.get("specialBias", 0.0)), 0.0))
    if "defensive pivot" in text:
        checks.append(0.5 * float(roles.get("pivot", 0.0)) + 0.5 * float(stats.get("bulkIndex", 0.0)))
    if "speed" in text or "revenge" in text or "cleaner" in text:
        checks.append(0.6 * float(roles.get("speedControl", 0.0)) + 0.4 * float(stats.get("speNorm", 0.0)))
    if "physical sweeper" in text or "physical breaker" in text:
        checks.append(
            0.45 * float(roles.get("setup", 0.0))
            + 0.35 * max(0.0, float(stats.get("physicalBias", 0.0)))
            + 0.2 * float(stats.get("speNorm", 0.0))
        )
    if "special sweeper" in text or "special breaker" in text:
        checks.append(
            0.45 * float(roles.get("setup", 0.0))
            + 0.35 * max(0.0, float(stats.get("specialBias", 0.0)))
            + 0.2 * float(stats.get("speNorm", 0.0))
        )
    if "physical wall" in text:
        checks.append(0.55 * float(stats.get("bulkIndex", 0.0)) + 0.45 * (float(raw_stats.get("def", 0)) / 255))
    if "special wall" in text:
        checks.append(0.55 * float(stats.get("bulkIndex", 0.0)) + 0.45 * (float(raw_stats.get("spd", 0)) / 255))
    if "wall" in text and "wallbreaker" not in text and "physical wall" not in text and "special wall" not in text:
        checks.append(0.65 * float(stats.get("bulkIndex", 0.0)) + 0.35 * float(roles.get("recovery", 0.0)))
    if "tank" in text:
        checks.append(
            0.45 * float(stats.get("bulkIndex", 0.0))
            + 0.35 * max(float(stats.get("physicalBias", 0.0)), float(stats.get("specialBias", 0.0)), 0.0)
            + 0.2 * float(candidate.get("usageScore", 0.0))
        )
    if "status absorber" in text:
        item = normalize(candidate.get("topItem", "")).replace(" ", "")
        abilities = " ".join(normalize(a).replace(" ", "") for a in candidate.get("topAbilities", []))
        checks.append(
            max(
                0.7 if item in {"toxicorb", "flameorb"} else 0.0,
                0.6 if any(term in abilities for term in ["poisonheal", "guts", "magicguard", "naturalcure"]) else 0.0,
                0.25 * float(roles.get("recovery", 0.0)),
            )
        )

    direct_role_checks = {
        "priority": "priority",
        "status": "statusSpreader",
        "phazer": "phazer",
        "phaze": "phazer",
        "screens": "screens",
        "screen": "screens",
        "trick room": "trickRoom",
        "weather": "weatherSetter",
        "terrain": "terrainSetter",
        "cleric": "cleric",
        "wish": "wishSupport",
        "knock off": "itemRemoval",
        "item removal": "itemRemoval",
        "stallbreaker": "stallbreaker",
        "taunt": "stallbreaker",
        "trapper": "trapping",
        "redirection": "redirection",
        "fake out": "fakeOut",
        "doubles": "doublesSupport",
    }
    for phrase, role_name in direct_role_checks.items():
        if phrase in text:
            checks.append(float(roles.get(role_name, 0.0)))

    if "special wallbreaker" in text:
        checks.append(
            0.42 * max(0.0, float(stats.get("specialBias", 0.0)))
            + 0.25 * float(roles.get("setup", 0.0))
            + 0.18 * float(stats.get("speNorm", 0.0))
            + 0.15 * float(candidate.get("usageScore", 0.0))
        )
    elif "physical wallbreaker" in text:
        checks.append(
            0.42 * max(0.0, float(stats.get("physicalBias", 0.0)))
            + 0.25 * float(roles.get("setup", 0.0))
            + 0.18 * float(stats.get("speNorm", 0.0))
            + 0.15 * float(candidate.get("usageScore", 0.0))
        )
    elif "wallbreaker" in text:
        checks.append(
            0.45 * max(float(stats.get("physicalBias", 0.0)), float(stats.get("specialBias", 0.0)), 0.0)
            + 0.25 * float(roles.get("itemRemoval", 0.0))
            + 0.2 * float(roles.get("setup", 0.0))
            + 0.1 * float(candidate.get("usageScore", 0.0))
        )
    if "mixed wallbreaker" in text:
        checks.append(
            0.4 * (1.0 - min(1.0, abs(float(stats.get("physicalBias", 0.0)) - float(stats.get("specialBias", 0.0)))))
            + 0.3 * max(float(stats.get("physicalBias", 0.0)), float(stats.get("specialBias", 0.0)), 0.0)
            + 0.3 * float(candidate.get("usageScore", 0.0))
        )
    if "spikes" in text or "toxic spikes" in text or "anti lead" in text:
        checks.append(0.65 * float(roles.get("hazardSetter", 0.0)) + 0.35 * float(stats.get("speNorm", 0.0)))
    if "revenge" in text:
        checks.append(0.55 * float(stats.get("speNorm", 0.0)) + 0.45 * float(roles.get("priority", 0.0)))
    if "cleaner" in text:
        checks.append(0.5 * float(stats.get("speNorm", 0.0)) + 0.3 * float(roles.get("setup", 0.0)) + 0.2 * float(roles.get("priority", 0.0)))

    return max(checks) if checks else 0.0


def requested_hazard_focus(role_needs):
    text = normalize(role_needs)
    return any(word in text for word in ["hazard", "rocks", "spikes", "remove", "removal", "defog", "spin"])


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
    fit = requested_role_fit(candidate, role_needs)
    if not fit:
        return 0.0
    return fit * 0.22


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


def heuristic_pair_score(anchor, candidate, role_needs):
    a_stats = anchor.get("statFeatures", {})
    c_stats = candidate.get("statFeatures", {})
    a_roles = anchor.get("roleScores", {})
    c_roles = candidate.get("roleScores", {})
    a_types = anchor.get("typeFeatures", {})
    c_types = candidate.get("typeFeatures", {})

    complementary_roles = abs(a_roles.get("pivot", 0.0) - c_roles.get("pivot", 0.0)) + abs(
        a_roles.get("setup", 0.0) - c_roles.get("setup", 0.0)
    )
    type_overlap = sum(a_types.get(k, 0) * c_types.get(k, 0) for k in c_types.keys())
    speed_spacing = abs(a_stats.get("speNorm", 0.0) - c_stats.get("speNorm", 0.0))
    bulk_balance = 1.0 - min(1.0, abs(a_stats.get("bulkIndex", 0.0) - c_stats.get("bulkIndex", 0.0)))
    hazard_penalty = 0.0
    if role_needs and not requested_hazard_focus(role_needs):
        hazard_penalty = 0.08 * (
            float(c_roles.get("hazardSetter", 0.0)) + float(c_roles.get("hazardRemoval", 0.0))
        )

    return (
        0.4 * candidate.get("usageScore", 0.0)
        + 0.2 * candidate.get("viabilityScore", 0.0)
        + 0.12 * min(1.0, complementary_roles)
        + 0.12 * speed_spacing
        + 0.1 * bulk_balance
        + 0.28 * requested_role_fit(candidate, role_needs)
        - 0.05 * type_overlap
        - hazard_penalty
    )


def role_profile(candidate):
    roles = candidate.get("roleScores", {})
    labels = {
        "hazardSetter": "Hazards",
        "hazardRemoval": "Removal",
        "pivot": "Pivot",
        "recovery": "Recovery",
        "setup": "Setup",
        "speedControl": "Speed",
        "priority": "Priority",
        "statusSpreader": "Status",
        "phazer": "Phaze",
        "screens": "Screens",
        "trickRoom": "Trick Room",
        "weatherSetter": "Weather",
        "terrainSetter": "Terrain",
        "cleric": "Cleric",
        "wishSupport": "Wish",
        "itemRemoval": "Item removal",
        "stallbreaker": "Stallbreak",
        "trapping": "Trap",
        "redirection": "Redirect",
        "fakeOut": "Fake Out",
        "doublesSupport": "Doubles"
    }
    ranked = sorted(labels.items(), key=lambda item: float(roles.get(item[0], 0.0)), reverse=True)
    visible = [item for item in ranked if float(roles.get(item[0], 0.0)) > 0.015][:8]
    if not visible:
        visible = ranked[:6]
    return [{"key": key, "label": label, "score": round(float(roles.get(key, 0.0)), 3)} for key, label in visible]


def candidate_reason(candidate, role_needs, playstyle):
    reasons = []
    roles = candidate.get("roleScores", {})
    best_role = max(roles.items(), key=lambda x: x[1])[0] if roles else None
    category_key, category_label = classify_candidate(candidate, role_needs)
    del category_key
    reasons.append(f"Category: {category_label}")
    if best_role and roles.get(best_role, 0) > 0.12:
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
    model = None
    if model_path.exists():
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

        if model:
            rows = [vec_for_pair(anchor, cand) for anchor in anchors]
            x = np.array(rows, dtype=np.float32)
            score = float(model.predict_proba(x)[:, 1].mean())
        else:
            score = sum(heuristic_pair_score(anchor, cand, args.role_needs) for anchor in anchors) / len(anchors)
        score += role_preference_bonus(cand, args.role_needs)
        score += playstyle_bonus(cand, args.playstyle)

        ranked.append((score, cand))

    ranked.sort(key=lambda x: x[0], reverse=True)
    picks = []
    for score, cand in ranked[: args.topk]:
        moves = cand.get("topMoves", [])[:4]
        item = cand.get("topItem") or (cand.get("topItems", [None])[0])
        category_key, category_label = classify_candidate(cand, args.role_needs)
        ev_spread, nature = build_evs_and_nature(cand, category_key)
        pretty_moves = [prettify_move(m) for m in moves]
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
                "usageScore": round(float(cand.get("usageScore", 0.0)), 4),
                "viabilityScore": round(float(cand.get("viabilityScore", 0.0)), 4),
                "roleProfile": role_profile(cand),
                "topTeammates": cand.get("topTeammates", [])[:4],
                "reason": candidate_reason(cand, args.role_needs, args.playstyle),
            }
        )

    output = {
        "month": args.month,
        "scoringMode": "trained-ranker" if model else "heuristic-fallback",
        "partialTeamRecognized": [a["name"] for a in anchors],
        "picks": picks,
    }
    print(json.dumps(output))


if __name__ == "__main__":
    main()
