import argparse
import json
import pickle
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score


def parse_args():
    parser = argparse.ArgumentParser(description="Train baseline Pokemon ranking model.")
    parser.add_argument("--month", required=False, help="Dataset month, e.g. 2026-04")
    parser.add_argument(
        "--test-ratio",
        type=float,
        default=0.2,
        help="Anchor-level split ratio for test set",
    )
    parser.add_argument("month_positional", nargs="?", default=None)
    args = parser.parse_args()
    if not args.month and args.month_positional:
        args.month = args.month_positional
    if not args.month:
        parser.error("the following arguments are required: --month")
    return args


def build_feature_map(features_json):
    feature_map = {}
    for rec in features_json["records"]:
        feature_map[rec["name"]] = {
            "usageScore": rec.get("usageScore", 0.0),
            "viabilityScore": rec.get("viabilityScore", 0.0),
            "rawCount": rec.get("rawCount", 0.0),
            "statFeatures": rec.get("statFeatures", {}),
            "roleScores": rec.get("roleScores", {}),
            "typeFeatures": rec.get("typeFeatures", {}),
        }
    return feature_map


def vec_for_pair(anchor_name, cand_name, feature_map):
    a = feature_map.get(anchor_name)
    c = feature_map.get(cand_name)
    if not a or not c:
        return None

    a_stats = a["statFeatures"]
    c_stats = c["statFeatures"]
    a_roles = a["roleScores"]
    c_roles = c["roleScores"]
    a_types = a["typeFeatures"]
    c_types = c["typeFeatures"]

    # Compact but expressive baseline pairwise feature vector.
    return [
        a["usageScore"],
        c["usageScore"],
        a["viabilityScore"],
        c["viabilityScore"],
        float(a["rawCount"] > 0),
        float(c["rawCount"] > 0),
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


def main():
    args = parse_args()
    root = Path(__file__).resolve().parent.parent
    processed = root / "data" / "processed"
    models_dir = root / "models"
    models_dir.mkdir(parents=True, exist_ok=True)

    train_examples_path = processed / f"train_examples_{args.month}.json"
    features_path = processed / f"features_{args.month}.json"

    with train_examples_path.open("r", encoding="utf-8") as f:
        train_examples = json.load(f)
    with features_path.open("r", encoding="utf-8") as f:
        features_json = json.load(f)

    feature_map = build_feature_map(features_json)
    pairwise = train_examples["pairwise"]

    anchors = sorted({row["anchor"] for row in pairwise})
    rng = np.random.default_rng(202604)
    rng.shuffle(anchors)
    split_idx = int(len(anchors) * (1 - args.test_ratio))
    train_anchors = set(anchors[:split_idx])
    test_anchors = set(anchors[split_idx:])

    X_train, y_train, X_test, y_test = [], [], [], []
    test_rows = []

    for row in pairwise:
        vec = vec_for_pair(row["anchor"], row["candidate"], feature_map)
        if vec is None:
            continue
        y = int(row["label"])
        if row["anchor"] in train_anchors:
            X_train.append(vec)
            y_train.append(y)
        elif row["anchor"] in test_anchors:
            X_test.append(vec)
            y_test.append(y)
            test_rows.append(row)

    if not X_train or not X_test:
        raise RuntimeError("Not enough train/test samples after split.")

    X_train = np.array(X_train, dtype=np.float32)
    y_train = np.array(y_train, dtype=np.int32)
    X_test = np.array(X_test, dtype=np.float32)
    y_test = np.array(y_test, dtype=np.int32)

    model = LogisticRegression(
        max_iter=2000,
        class_weight="balanced",
        random_state=202604,
    )
    model.fit(X_train, y_train)

    test_proba = model.predict_proba(X_test)[:, 1]
    auc = float(roc_auc_score(y_test, test_proba))

    # Anchor-level ranking metrics.
    grouped = {}
    for row, score in zip(test_rows, test_proba):
        grouped.setdefault(row["anchor"], []).append((row["label"], float(score)))

    def hit_at_k(k):
        total = 0
        hit = 0
        for samples in grouped.values():
            ranked = sorted(samples, key=lambda x: x[1], reverse=True)[:k]
            total += 1
            if any(label == 1 for label, _ in ranked):
                hit += 1
        return hit / total if total else 0.0

    metrics = {
        "month": args.month,
        "test_ratio": args.test_ratio,
        "train_samples": int(len(X_train)),
        "test_samples": int(len(X_test)),
        "train_anchors": int(len(train_anchors)),
        "test_anchors": int(len(test_anchors)),
        "roc_auc": auc,
        "hit_at_1": hit_at_k(1),
        "hit_at_3": hit_at_k(3),
        "hit_at_5": hit_at_k(5),
    }

    model_path = models_dir / f"ranker_{args.month}.pkl"
    metrics_path = models_dir / f"ranker_metrics_{args.month}.json"
    feature_info_path = models_dir / f"ranker_features_{args.month}.json"

    with model_path.open("wb") as f:
        pickle.dump(model, f)
    with metrics_path.open("w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)

    feature_names = [
        "anchor_usage",
        "candidate_usage",
        "anchor_viability",
        "candidate_viability",
        "anchor_has_raw_count",
        "candidate_has_raw_count",
        "candidate_speed_norm",
        "candidate_bulk_index",
        "candidate_physical_bias",
        "candidate_special_bias",
        "speed_diff",
        "bulk_diff",
        "candidate_role_hazard_setter",
        "candidate_role_hazard_removal",
        "candidate_role_pivot",
        "candidate_role_recovery",
        "candidate_role_setup",
        "candidate_role_speed_control",
        "pivot_role_diff",
        "setup_role_diff",
        "shared_type_count",
    ]
    coefficients = [float(x) for x in model.coef_[0]]
    with feature_info_path.open("w", encoding="utf-8") as f:
        json.dump(
            {
                "feature_names": feature_names,
                "coefficients": coefficients,
                "intercept": float(model.intercept_[0]),
            },
            f,
            indent=2,
        )

    print(f"[done] model={model_path.as_posix()}")
    print(f"[done] metrics={metrics_path.as_posix()}")
    print(f"[done] roc_auc={metrics['roc_auc']:.4f}")
    print(f"[done] hit@1={metrics['hit_at_1']:.4f}")
    print(f"[done] hit@3={metrics['hit_at_3']:.4f}")
    print(f"[done] hit@5={metrics['hit_at_5']:.4f}")


if __name__ == "__main__":
    main()
