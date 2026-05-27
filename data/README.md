# Dataset bootstrap

This folder stores raw and processed data used to train team recommendation models.

## Data sources

- Smogon usage stats: monthly usage tables per format.
- Smogon chaos JSON: detailed move/item/EV usage distributions.
- PokeAPI: Pokemon stats, typing, ability metadata, and sprite/artwork URLs.

## Run ingestion

From project root:

```bash
npm run data:fetch
```

Optional flags:

- `--month YYYY-MM` (default is previous UTC month)
- `--formats gen9ou,gen9ubers,gen9vgc2024regg`
- `--top 60`
- `--no-images` (skip downloading sprite and artwork files)

Example:

```bash
node scripts/fetch_competitive_data.js --month 2026-04 --formats gen9ou,gen9ubers --top 80
```

## Build features for training

After running ingestion:

```bash
npm run data:features -- --month 2026-04 --formats gen9ou,gen9ubers
```

This produces model-ready rows with:

- normalized stat features
- one-hot type features
- usage and viability scores
- role scores (hazard setter/removal, pivot, recovery, setup, speed control)
- top moves/items/abilities and teammate priors

## Build training examples

After features are generated:

```bash
npm run data:train-examples -- --month 2026-04 --formats gen9ou,gen9ubers
```

Optional flags:

- `--neg-per-pos 3` number of negative samples per positive teammate
- `--top-teammates 20` positive teammates to keep per anchor Pokemon
- `--min-weight 5000` minimum teammate co-usage weight to be a positive

Outputs:

- `data/processed/train_examples_<month>.json`
- `data/processed/train_examples_<month>.jsonl`

These are ready for pairwise/listwise ranking model training.

## Train baseline ranker

Install Python dependencies:

```bash
pip install -r requirements.txt
```

Train:

```bash
npm run model:train -- --month 2026-04
```

Outputs:

- `models/ranker_<month>.pkl`
- `models/ranker_metrics_<month>.json`
- `models/ranker_features_<month>.json`

## Output layout

- `data/raw/<month>/...`
  - `<format>-usage.txt`
  - `<format>-chaos.json` (when available)
- `data/images/<month>/sprite/*.png`
- `data/images/<month>/artwork/*.png`
- `data/processed/pokemon_meta_<month>.json`
- `data/processed/dataset_manifest_<month>.json`
- `data/processed/features_<month>.json`
- `data/processed/train_examples_<month>.json`
- `data/processed/train_examples_<month>.jsonl`

## Notes

- Some species/form names may not resolve 1:1 between Smogon and PokeAPI.
- Unresolved names are listed in the generated dataset manifest so you can patch mappings later.
