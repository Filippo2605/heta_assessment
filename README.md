# Data files

All synthetic. Geometry sits in EPSG:31370 (Belgian Lambert 72) around plausible Belgian
locations, but every feature, attribute value, address and reference is generated. No heta
or customer data is included.

## The three implementations

| file | catalogue | layers | split |
|---|---|---|---|
| `impl_A_hasselt.gpkg` | `task_catalogue_A.json` | 24 | **dev** — labelled |
| `impl_B_liege.gpkg` | `task_catalogue_B.json` | 22 | **blind** |
| `impl_C_partner.gpkg` | `task_catalogue_C.json` | 24 | **blind** |

`manifest.json` lists them machine-readably.

Each `.gpkg` is a multi-layer GeoPackage — one layer per design object type, as it arrives
from the designer's CAD or GIS export. Layer names, attribute schemas and naming language
differ between implementations, because they come from three different organisations.

**The three task catalogues are different from each other**, in name, language *and
granularity*. That is not incidental — it is the exercise. Read them.

## Reading the data

No GIS experience needed. `geopandas` gives you everything:

```python
import geopandas as gpd

gpd.list_layers("impl_A_hasselt.gpkg")          # layer names + geometry types
gdf = gpd.read_file("impl_A_hasselt.gpkg", layer="put_beton")
gdf.dtypes                                      # attribute schema
len(gdf)                                        # feature count
gdf.geom_type.unique()                          # Point / LineString / Polygon
gdf.drop(columns="geometry").head(5)            # sample attribute values
gdf.total_bounds                                # extent
gdf.length.sum()                                # total metres, for line layers
```

`pip install geopandas` is all the setup required.

## `task_catalogue_*.json`

```json
{
  "implementation": "impl_A_hasselt",
  "description": "...",
  "language": "nl",
  "task_types": [
    {"code": "trenching", "name": "Sleufwerk", "unit": "m", "crew": "civils",
     "description": "Open-cut civil works: excavation, bedding, backfill ..."}
  ]
}
```

The `description` is the contract. It says what the task type covers and, where it matters,
what it explicitly does not. Two implementations can both have a trenching-shaped task while
disagreeing about whether placing a chamber belongs to it.

## `labels_dev.csv` — ground truth for implementation A only

| column | meaning |
|---|---|
| `implementation`, `layer` | which layer |
| `true_decision` | `map`, `exclude` or `review` |
| `true_task_type` | the task code, empty unless `map` |
| `role` | the underlying object type, e.g. `manhole`. Diagnostic only — you will not get this at runtime |
| `feature_count` | features in the layer |
| `note` | why, for the `review` cases |

The 46 blind labels are withheld. **Look at the `role` column and then at all three
catalogues before you write any code.** If you do that, you will see the shape of the
problem immediately.

## `score.py`

Standard library only.

```bash
python score.py predictions.jsonl labels_dev.csv
python score.py predictions.jsonl labels_dev.csv --detail
```

The cost model is at the top of the file. Read it first — a layer mapping is a systematic
decision, so the penalties are shaped very differently from a per-record task.

`--detail` prints every non-zero layer with what you said and what was wanted. That is where
the useful signal is.

### Reference scores

| strategy | dev (24 layers) | blind (46 layers) |
|---|---|---|
| perfect | 0 | 0 |
| send every layer to a human | **21** (0.88/layer) | **41** (0.89/layer) |
| keyword rules on layer names, tuned on implementation A | 22 (0.92) | **56** (1.22) |
| map every layer to something, never abstain | — | 360 (7.83) — 82% of features misrouted |

Read row three carefully. A reasonable set of keyword rules, developed against the dev
implementation, **scores worse than escalating everything — and gets worse, not better, on
the blind implementations.** It costs 1.91 per layer on Liège and 0.58 on the partner
project. That asymmetry is the whole exercise, and the reason a naming heuristic is a dead
end here.
