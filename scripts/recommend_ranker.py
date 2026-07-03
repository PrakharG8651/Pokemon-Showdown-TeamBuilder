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

TYPE_CHART = {
    "normal": {"weak": ["fighting"], "resist": [], "immune": ["ghost"]},
    "fire": {"weak": ["water", "ground", "rock"], "resist": ["fire", "grass", "ice", "bug", "steel", "fairy"], "immune": []},
    "water": {"weak": ["electric", "grass"], "resist": ["fire", "water", "ice", "steel"], "immune": []},
    "electric": {"weak": ["ground"], "resist": ["electric", "flying", "steel"], "immune": []},
    "grass": {"weak": ["fire", "ice", "poison", "flying", "bug"], "resist": ["water", "electric", "grass", "ground"], "immune": []},
    "ice": {"weak": ["fire", "fighting", "rock", "steel"], "resist": ["ice"], "immune": []},
    "fighting": {"weak": ["flying", "psychic", "fairy"], "resist": ["bug", "rock", "dark"], "immune": []},
    "poison": {"weak": ["ground", "psychic"], "resist": ["grass", "fighting", "poison", "bug", "fairy"], "immune": []},
    "ground": {"weak": ["water", "grass", "ice"], "resist": ["poison", "rock"], "immune": ["electric"]},
    "flying": {"weak": ["electric", "ice", "rock"], "resist": ["grass", "fighting", "bug"], "immune": ["ground"]},
    "psychic": {"weak": ["bug", "ghost", "dark"], "resist": ["fighting", "psychic"], "immune": []},
    "bug": {"weak": ["fire", "flying", "rock"], "resist": ["grass", "fighting", "ground"], "immune": []},
    "rock": {"weak": ["water", "grass", "fighting", "ground", "steel"], "resist": ["normal", "fire", "poison", "flying"], "immune": []},
    "ghost": {"weak": ["ghost", "dark"], "resist": ["poison", "bug"], "immune": ["normal", "fighting"]},
    "dragon": {"weak": ["ice", "dragon", "fairy"], "resist": ["fire", "water", "electric", "grass"], "immune": []},
    "dark": {"weak": ["fighting", "bug", "fairy"], "resist": ["ghost", "dark"], "immune": ["psychic"]},
    "steel": {"weak": ["fire", "fighting", "ground"], "resist": ["normal", "grass", "ice", "flying", "psychic", "bug", "rock", "dragon", "steel", "fairy"], "immune": ["poison"]},
    "fairy": {"weak": ["poison", "steel"], "resist": ["fighting", "bug", "dark"], "immune": ["dragon"]},
}

STRUCTURE_TARGETS = {
    "hazardSetter": 0.20,
    "hazardRemoval": 0.18,
    "pivot": 0.22,
    "recovery": 0.18,
    "setup": 0.16,
    "speedControl": 0.16,
}

ROLE_MATCH_THRESHOLDS = {
    "hazard setter": 0.09,
    "spikes setter": 0.09,
    "toxic spikes setter": 0.09,
    "hazard removal": 0.08,
    "physical wallbreaker": 0.12,
    "special wallbreaker": 0.12,
    "mixed wallbreaker": 0.16,
    "physical sweeper": 0.16,
    "special sweeper": 0.16,
    "physical wall": 0.30,
    "special wall": 0.30,
    "mixed wall": 0.28,
    "tank": 0.25,
    "speed control": 0.22,
    "revenge killer": 0.22,
    "late game cleaner": 0.20,
    "priority attacker": 0.08,
    "offensive pivot": 0.12,
    "defensive pivot": 0.12,
    "voltturn pivot": 0.12,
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
    parser.add_argument("--format", required=False, default="gen9ou")
    parser.add_argument("--partial-team", required=False, default="")
    parser.add_argument("--role-needs", required=False, default="")
    parser.add_argument("--playstyle", required=False, default="balanced")
    parser.add_argument("--topk", type=int, default=6)
    return parser.parse_args()


def normalize(name):
    return str(name).strip().lower()


def compact_key(name):
    return re.sub(r"[^a-z0-9]", "", normalize(name))


def load_format_candidate_keys(root, month, battle_format):
    chaos_path = root / "data" / "raw" / month / f"{battle_format}-chaos.json"
    if not chaos_path.exists():
        return None
    with chaos_path.open("r", encoding="utf-8") as f:
        chaos = json.load(f)
    keys = set()
    for name in (chaos.get("data") or {}).keys():
        keys.add(normalize(name))
        keys.add(compact_key(name))
    return keys


def load_format_team_graph(root, month, battle_format):
    chaos_path = root / "data" / "raw" / month / f"{battle_format}-chaos.json"
    if not chaos_path.exists():
        return {}
    with chaos_path.open("r", encoding="utf-8") as f:
        chaos = json.load(f)

    graph = {}
    for name, entry in (chaos.get("data") or {}).items():
        teammates = {}
        for teammate, weight in (entry.get("Teammates") or {}).items():
            value = float(weight or 0.0)
            if value > 0:
                teammates[normalize(teammate)] = value
                teammates[compact_key(teammate)] = value
        graph[normalize(name)] = teammates
        graph[compact_key(name)] = teammates
    return graph


def parse_requested_roles(role_needs):
    return [part.strip().lower() for part in re.split(r"[,;/]+", role_needs or "") if part.strip()]


def get_types(candidate):
    type_features = candidate.get("typeFeatures", {})
    return [
        key.replace("type_", "")
        for key, value in type_features.items()
        if key.startswith("type_") and float(value or 0) > 0
    ]


def team_type_profile(team):
    profile = {
        attack_type: {"weak": 0, "resist": 0, "immune": 0}
        for attack_type in TYPE_CHART.keys()
    }
    for member in team:
        for defense_type in get_types(member):
            matchups = TYPE_CHART.get(defense_type, {})
            for attack_type in matchups.get("weak", []):
                profile[attack_type]["weak"] += 1
            for attack_type in matchups.get("resist", []):
                profile[attack_type]["resist"] += 1
            for attack_type in matchups.get("immune", []):
                profile[attack_type]["immune"] += 1
    return profile


def team_role_totals(team):
    totals = {}
    for member in team:
        for role, score in member.get("roleScores", {}).items():
            totals[role] = totals.get(role, 0.0) + float(score or 0.0)
    return totals


def defensive_need_score(team, candidate):
    if not team:
        return 0.48, []

    before = team_type_profile(team)
    after = team_type_profile(team + [candidate])

    score = 0.46
    notes = []
    candidate_types = set(get_types(candidate))
    existing_types = [t for member in team for t in get_types(member)]
    duplicate_type_count = sum(1 for t in candidate_types if t in existing_types)

    for attack_type in TYPE_CHART.keys():
        before_open = before[attack_type]["weak"] - before[attack_type]["resist"] - 1.35 * before[attack_type]["immune"]
        after_open = after[attack_type]["weak"] - after[attack_type]["resist"] - 1.35 * after[attack_type]["immune"]
        improvement = before_open - after_open
        if before_open >= 1.0 and improvement > 0:
            score += min(0.075, 0.035 * improvement)
            notes.append(f"patches {attack_type} pressure")
        if before_open <= -1.0 and improvement < -1.3:
            score -= 0.025

    if duplicate_type_count:
        score -= min(0.08, 0.035 * duplicate_type_count)
    if len(candidate_types) == 2 and not duplicate_type_count:
        score += 0.025

    return max(0.0, min(1.0, score)), notes[:2]


def structure_need_score(team, candidate):
    if not team:
        return 0.46, []

    totals = team_role_totals(team)
    roles = candidate.get("roleScores", {})
    score = 0.42
    notes = []

    for role, target in STRUCTURE_TARGETS.items():
        current = float(totals.get(role, 0.0))
        cand_value = float(roles.get(role, 0.0))
        if current < target and cand_value > 0:
            lift = min(target - current, cand_value)
            score += 0.62 * lift
            role_label = re.sub(r"([a-z])([A-Z])", r"\1 \2", role).lower()
            notes.append(f"adds {role_label}")
        elif current > target * 1.8 and cand_value > target:
            score -= 0.18 * cand_value

    stats = candidate.get("statFeatures", {})
    team_speeds = [float(member.get("statFeatures", {}).get("speNorm", 0.0)) for member in team]
    if team_speeds:
        median_speed = sorted(team_speeds)[len(team_speeds) // 2]
        if median_speed < 0.38 and float(stats.get("speNorm", 0.0)) > 0.42:
            score += 0.08
            notes.append("raises team speed")
        if median_speed > 0.52 and float(stats.get("bulkIndex", 0.0)) > 0.35:
            score += 0.06
            notes.append("adds bulk")

    return max(0.0, min(1.0, score)), notes[:2]


def role_specialist_score(candidate, role_needs):
    if role_needs:
        requested_parts = parse_requested_roles(role_needs)
        if len(requested_parts) > 1:
            part_scores = [strict_role_fit(candidate, part) for part in requested_parts]
            fit = 0.55 * max(part_scores) + 0.45 * (sum(part_scores) / len(part_scores))
        else:
            fit = strict_role_fit(candidate, role_needs)
        return max(0.0, min(1.0, 0.24 + 0.76 * fit))

    roles = candidate.get("roleScores", {})
    useful_roles = [
        "hazardSetter",
        "hazardRemoval",
        "pivot",
        "recovery",
        "setup",
        "speedControl",
        "priority",
        "statusSpreader",
    ]
    return max(0.0, min(1.0, 0.28 + 0.72 * max(float(roles.get(role, 0.0)) for role in useful_roles)))


def strict_role_fit(candidate, role_need):
    text = normalize(role_need)
    roles = candidate.get("roleScores", {})
    stats = candidate.get("statFeatures", {})
    raw = candidate.get("stats", {})
    atk = float(raw.get("atk", 0.0))
    spa = float(raw.get("spa", 0.0))
    deff = float(raw.get("def", 0.0))
    spd = float(raw.get("spd", 0.0))
    speed = float(stats.get("speNorm", 0.0))
    bulk = float(stats.get("bulkIndex", 0.0))
    physical = max(0.0, float(stats.get("physicalBias", 0.0)))
    special = max(0.0, float(stats.get("specialBias", 0.0)))

    if "special wallbreaker" in text:
        if spa < atk + 8:
            return 0.0
        return 0.55 * special + 0.2 * speed + 0.15 * float(roles.get("setup", 0.0)) + 0.1 * usage_confidence_score(candidate)
    if "physical wallbreaker" in text:
        if atk < spa + 8:
            return 0.0
        return 0.55 * physical + 0.2 * speed + 0.15 * float(roles.get("setup", 0.0)) + 0.1 * usage_confidence_score(candidate)
    if "mixed wallbreaker" in text:
        offensive = max(physical, special)
        mixed = 1.0 - min(1.0, abs(physical - special) * 2.0)
        if offensive < 0.08:
            return 0.0
        return 0.45 * offensive + 0.3 * mixed + 0.15 * speed + 0.1 * usage_confidence_score(candidate)
    if "special sweeper" in text:
        if spa < atk + 5:
            return 0.0
        return 0.45 * special + 0.32 * float(roles.get("setup", 0.0)) + 0.23 * speed
    if "physical sweeper" in text:
        if atk < spa + 5:
            return 0.0
        return 0.45 * physical + 0.32 * float(roles.get("setup", 0.0)) + 0.23 * speed
    if "physical wall" in text and "wallbreaker" not in text:
        if deff < spd - 15:
            return 0.0
        return 0.55 * bulk + 0.3 * (deff / 255.0) + 0.15 * float(roles.get("recovery", 0.0))
    if "special wall" in text and "wallbreaker" not in text:
        if spd < deff - 15:
            return 0.0
        return 0.55 * bulk + 0.3 * (spd / 255.0) + 0.15 * float(roles.get("recovery", 0.0))
    if "mixed wall" in text:
        return 0.55 * bulk + 0.225 * (deff / 255.0) + 0.225 * (spd / 255.0)
    if "tank" in text:
        return 0.45 * bulk + 0.35 * max(physical, special) + 0.2 * usage_confidence_score(candidate)
    if "hazard removal" in text:
        return float(roles.get("hazardRemoval", 0.0))
    if "hazard setter" in text or "spikes" in text or "anti lead" in text:
        return float(roles.get("hazardSetter", 0.0))
    if "offensive pivot" in text or "voltturn" in text:
        return 0.5 * float(roles.get("pivot", 0.0)) + 0.25 * speed + 0.25 * max(physical, special)
    if "defensive pivot" in text:
        return 0.55 * float(roles.get("pivot", 0.0)) + 0.45 * bulk
    if "speed control" in text or "revenge" in text or "cleaner" in text:
        return 0.55 * float(roles.get("speedControl", 0.0)) + 0.35 * speed + 0.1 * float(roles.get("priority", 0.0))
    if "priority" in text:
        return float(roles.get("priority", 0.0))
    if "status" in text:
        return float(roles.get("statusSpreader", 0.0))
    if "screens" in text:
        return float(roles.get("screens", 0.0))
    if "trick room" in text:
        return float(roles.get("trickRoom", 0.0))
    if "weather" in text:
        return float(roles.get("weatherSetter", 0.0))
    if "terrain" in text:
        return float(roles.get("terrainSetter", 0.0))
    if "cleric" in text:
        return float(roles.get("cleric", 0.0))
    if "wish" in text:
        return float(roles.get("wishSupport", 0.0))
    if "stallbreaker" in text:
        return float(roles.get("stallbreaker", 0.0))
    if "phazer" in text or "phaze" in text:
        return float(roles.get("phazer", 0.0))
    if "item removal" in text or "knock" in text:
        return float(roles.get("itemRemoval", 0.0))
    if "fake out" in text:
        return float(roles.get("fakeOut", 0.0))
    if "redirection" in text:
        return float(roles.get("redirection", 0.0))
    if "doubles" in text:
        return float(roles.get("doublesSupport", 0.0))
    if "status absorber" in text:
        return requested_role_fit(candidate, text)
    return requested_role_fit(candidate, text)


def role_match_threshold(role_need):
    text = normalize(role_need)
    for phrase, threshold in ROLE_MATCH_THRESHOLDS.items():
        if phrase in text:
            return threshold
    return 0.04


def role_gate(candidate, requested_roles):
    if not requested_roles:
        return True, 0.0, []
    matches = []
    scores = []
    for role in requested_roles:
        score = strict_role_fit(candidate, role)
        scores.append(score)
        if score >= role_match_threshold(role):
            matches.append(role)
    return bool(matches), max(scores) if scores else 0.0, matches


def usage_confidence_score(candidate):
    usage = float(candidate.get("usageScore", 0.0))
    viability = float(candidate.get("viabilityScore", 0.0))
    has_data = 1.0 if int(candidate.get("rawCount", 0) or 0) > 0 else 0.0
    return max(0.0, min(1.0, 0.54 * usage + 0.31 * viability + 0.15 * has_data))


def pairwise_synergy_score(model, anchors, candidate, role_needs):
    if not anchors:
        return usage_confidence_score(candidate)
    if model:
        rows = [vec_for_pair(anchor, candidate) for anchor in anchors]
        x = np.array(rows, dtype=np.float32)
        return float(model.predict_proba(x)[:, 1].mean())
    return sum(heuristic_pair_score(anchor, candidate, role_needs) for anchor in anchors) / len(anchors)


def ensemble_score(model, anchors, candidate, role_needs, playstyle):
    pair_score = pairwise_synergy_score(model, anchors, candidate, role_needs)
    role_score = role_specialist_score(candidate, role_needs)
    type_score, type_notes = defensive_need_score(anchors, candidate)
    structure_score, structure_notes = structure_need_score(anchors, candidate)
    style_score = max(0.0, min(1.0, 0.42 + playstyle_bonus(candidate, playstyle) * 4.2))
    confidence_score = usage_confidence_score(candidate)

    weights = {
        "synergy": 0.28,
        "role": 0.24 if role_needs else 0.16,
        "coverage": 0.20,
        "structure": 0.16,
        "playstyle": 0.06,
        "confidence": 0.06 if role_needs else 0.14,
    }

    total_weight = sum(weights.values())
    score = (
        weights["synergy"] * pair_score
        + weights["role"] * role_score
        + weights["coverage"] * type_score
        + weights["structure"] * structure_score
        + weights["playstyle"] * style_score
        + weights["confidence"] * confidence_score
    ) / total_weight

    breakdown = {
        "synergy": round(float(pair_score), 4),
        "role": round(float(role_score), 4),
        "coverage": round(float(type_score), 4),
        "structure": round(float(structure_score), 4),
        "playstyle": round(float(style_score), 4),
        "confidence": round(float(confidence_score), 4),
    }
    notes = []
    notes.extend(type_notes)
    notes.extend(structure_notes)
    return score, breakdown, notes[:4]


def team_graph_evidence(candidate, anchors, team_graph):
    if not anchors or not team_graph:
        return 0.0, []

    candidate_keys = [normalize(candidate["name"]), compact_key(candidate["name"])]
    weights = []
    source_names = []
    for anchor in anchors:
        teammates = team_graph.get(normalize(anchor["name"])) or team_graph.get(compact_key(anchor["name"])) or {}
        value = max((float(teammates.get(key, 0.0)) for key in candidate_keys), default=0.0)
        if value > 0:
            weights.append(value)
            source_names.append(anchor["name"])

    if not weights:
        return 0.0, []

    average = sum(weights) / len(anchors)
    score = min(1.0, np.log1p(average) / 18.0)
    notes = [f"common teammate with {name}" for name in source_names[:2]]
    return float(score), notes


def build_candidate_pool(all_records, anchors, requested_roles, team_graph):
    pool = {}

    def add_candidate(candidate, source, role_score=0.0, evidence_score=0.0):
        key = normalize(candidate["name"])
        current = pool.setdefault(
            key,
            {
                "candidate": candidate,
                "sources": set(),
                "roleScore": 0.0,
                "teamEvidence": 0.0,
                "matchedRoles": set(),
            },
        )
        current["sources"].add(source)
        current["roleScore"] = max(current["roleScore"], float(role_score))
        current["teamEvidence"] = max(current["teamEvidence"], float(evidence_score))

    for candidate in all_records:
        role_ok, role_score, matches = role_gate(candidate, requested_roles)
        evidence_score, _notes = team_graph_evidence(candidate, anchors, team_graph)

        if evidence_score > 0 and (not requested_roles or role_ok):
            add_candidate(candidate, "team-neighborhood", role_score, evidence_score)
            pool[normalize(candidate["name"])]["matchedRoles"].update(matches)
        if requested_roles and role_ok:
            add_candidate(candidate, "role-index", role_score, evidence_score)
            pool[normalize(candidate["name"])]["matchedRoles"].update(matches)
        if not requested_roles:
            add_candidate(candidate, "format-index", role_score, evidence_score)

    if requested_roles and len(pool) < 12:
        fallback = []
        for candidate in all_records:
            scores = [strict_role_fit(candidate, role) for role in requested_roles]
            best = max(scores) if scores else 0.0
            if best > 0:
                fallback.append((best, candidate))
        for best, candidate in sorted(fallback, key=lambda item: item[0], reverse=True)[:40]:
            add_candidate(candidate, "relaxed-role-index", best, 0.0)

    return pool


def build_evs_and_nature(candidate, category):
    stats = candidate.get("stats", {})
    hp = int(stats.get("hp", 0))
    atk = int(stats.get("atk", 0))
    deff = int(stats.get("def", 0))
    spa = int(stats.get("spa", 0))
    spd = int(stats.get("spd", 0))
    spe = int(stats.get("spe", 0))

    if category in {"physical_sweeper", "physical_wallbreaker", "mixed_wallbreaker", "revenge_killer", "cleaner", "priority_attacker"}:
        return "252 Atk / 4 Def / 252 Spe", "Jolly"
    if category in {"special_sweeper", "special_wallbreaker"}:
        return "4 Def / 252 SpA / 252 Spe", "Timid"
    if category == "speed_control":
        if spa > atk:
            return "4 Def / 252 SpA / 252 Spe", "Timid"
        return "252 Atk / 4 Def / 252 Spe", "Jolly"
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


def category_for_role_need(role_need):
    text = normalize(role_need)
    if "special wallbreaker" in text:
        return "special_wallbreaker", "Special Wallbreaker"
    if "physical wallbreaker" in text:
        return "physical_wallbreaker", "Physical Wallbreaker"
    if "mixed wallbreaker" in text:
        return "mixed_wallbreaker", "Mixed Wallbreaker"
    if "special sweeper" in text:
        return "special_sweeper", "Special Sweeper"
    if "physical sweeper" in text:
        return "physical_sweeper", "Physical Sweeper"
    if "physical wall" in text:
        return "physical_wall", "Physical Wall"
    if "special wall" in text:
        return "special_wall", "Special Wall"
    if "mixed wall" in text:
        return "mixed_wall", "Mixed Wall"
    if "hazard removal" in text:
        return "hazard_control", "Hazard Control"
    if "hazard" in text or "spikes" in text or "anti lead" in text:
        return "hazard_lead", "Hazard Lead"
    if "offensive pivot" in text:
        return "offensive_pivot", "Offensive Pivot"
    if "defensive pivot" in text or "pivot" in text:
        return "pivot", "Pivot"
    if "speed control" in text:
        return "speed_control", "Speed Control"
    if "revenge" in text:
        return "revenge_killer", "Revenge Killer"
    if "cleaner" in text:
        return "cleaner", "Cleaner"
    if "priority" in text:
        return "priority_attacker", "Priority Attacker"
    if "status" in text:
        return "status_spreader", "Status Spreader"
    if "screens" in text:
        return "screens", "Screens Setter"
    if "trick room" in text:
        return "trick_room", "Trick Room Setter"
    if "weather" in text:
        return "weather_setter", "Weather Setter"
    if "terrain" in text:
        return "terrain_setter", "Terrain Setter"
    if "cleric" in text:
        return "cleric", "Cleric"
    if "wish" in text:
        return "wish_support", "Wish Support"
    if "stallbreaker" in text:
        return "stallbreaker", "Stallbreaker"
    if "tank" in text:
        return "physical_wall", "Tank"
    return None


def selected_category(candidate, matched_roles, fallback_role_needs):
    if matched_roles:
        best_role = max(matched_roles, key=lambda role: strict_role_fit(candidate, role))
        mapped = category_for_role_need(best_role)
        if mapped:
            return mapped
    return classify_candidate(candidate, fallback_role_needs)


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
    if "physical wall" in text and "physical wallbreaker" not in text:
        checks.append(0.55 * float(stats.get("bulkIndex", 0.0)) + 0.45 * (float(raw_stats.get("def", 0)) / 255))
    if "special wall" in text and "special wallbreaker" not in text:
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


def candidate_reason(candidate, role_needs, playstyle, team_notes=None, category_label=None, matched_roles=None):
    reasons = []
    roles = candidate.get("roleScores", {})
    best_role = max(roles.items(), key=lambda x: x[1])[0] if roles else None
    if not category_label:
        category_key, category_label = classify_candidate(candidate, role_needs)
        del category_key
    reasons.append(f"Category: {category_label}")
    if matched_roles:
        reasons.append(f"Retrieved for: {', '.join(matched_roles)}")
    for note in team_notes or []:
        reasons.append(note.capitalize())
    if best_role and roles.get(best_role, 0) > 0.12:
        reasons.append(f"Strong {best_role} profile from usage data")
    if role_needs:
        reasons.append(f"Matches requested role focus: {role_needs}")
    if playstyle:
        reasons.append(f"Fits {playstyle} team tendencies")
    if not reasons:
        reasons.append("High historical synergy and usage fit")
    return ". ".join(reasons[:5]) + "."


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

    format_keys = load_format_candidate_keys(root, args.month, args.format)
    by_name = {}
    for r in features:
        by_name[normalize(r["name"])] = r
        by_name[compact_key(r["name"])] = r
        by_name[normalize(r.get("speciesName", ""))] = r
        by_name[compact_key(r.get("speciesName", ""))] = r
        by_name[normalize(r.get("pokeApiName", ""))] = r
        by_name[compact_key(r.get("pokeApiName", ""))] = r
    all_records = list(features)
    format_records = [
        record
        for record in all_records
        if format_keys is None
        or normalize(record["name"]) in format_keys
        or compact_key(record["name"]) in format_keys
    ]

    input_team = [x.strip() for x in args.partial_team.split(",") if x.strip()]
    anchors = []
    for name in input_team:
        rec = by_name.get(normalize(name)) or by_name.get(compact_key(name))
        if rec:
            anchors.append(rec)

    if not anchors:
        anchor_source = format_records if format_records else all_records
        anchors = sorted(anchor_source, key=lambda r: r.get("usageScore", 0), reverse=True)[:2]

    exclude = {normalize(x) for x in input_team}
    exclude.update(compact_key(x) for x in input_team)
    requested_roles = parse_requested_roles(args.role_needs)
    team_graph = load_format_team_graph(root, args.month, args.format)
    available_records = []
    for cand in format_records:
        cand_name_norm = normalize(cand["name"])
        if cand_name_norm in exclude or compact_key(cand["name"]) in exclude:
            continue
        available_records.append(cand)

    candidate_pool = build_candidate_pool(available_records, anchors, requested_roles, team_graph)
    ranked = []

    for pool_entry in candidate_pool.values():
        cand = pool_entry["candidate"]
        score, breakdown, team_notes = ensemble_score(model, anchors, cand, args.role_needs, args.playstyle)
        graph_score, graph_notes = team_graph_evidence(cand, anchors, team_graph)
        role_score = float(pool_entry.get("roleScore", 0.0))
        evidence_score = max(float(pool_entry.get("teamEvidence", 0.0)), graph_score)
        score = 0.78 * score + 0.14 * min(1.0, role_score) + 0.08 * min(1.0, evidence_score)
        breakdown["category"] = round(min(1.0, role_score), 4)
        breakdown["teamEvidence"] = round(min(1.0, evidence_score), 4)
        combined_notes = []
        combined_notes.extend(graph_notes)
        combined_notes.extend(team_notes)
        ranked.append((score, cand, breakdown, combined_notes[:4], pool_entry))

    ranked.sort(key=lambda x: x[0], reverse=True)
    picks = []
    for score, cand, breakdown, team_notes, pool_entry in ranked[: args.topk]:
        moves = [move for move in cand.get("topMoves", []) if move][:4]
        item = cand.get("topItem") or (cand.get("topItems", [None])[0])
        matched_roles = sorted(pool_entry.get("matchedRoles", []))
        category_key, category_label = selected_category(cand, matched_roles, args.role_needs)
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
                "scoreBreakdown": breakdown,
                "teamFitNotes": team_notes,
                "candidateSources": sorted(pool_entry.get("sources", [])),
                "matchedRoles": matched_roles,
                "roleProfile": role_profile(cand),
                "topTeammates": cand.get("topTeammates", [])[:4],
                "reason": candidate_reason(
                    cand,
                    args.role_needs,
                    args.playstyle,
                    team_notes,
                    category_label,
                    matched_roles,
                ),
            }
        )

    output = {
        "month": args.month,
        "scoringMode": "team-role-pool-trained-ranker" if model else "team-role-pool-heuristic",
        "candidatePoolSize": len(candidate_pool),
        "partialTeamRecognized": [a["name"] for a in anchors],
        "picks": picks,
    }
    print(json.dumps(output))


if __name__ == "__main__":
    main()
