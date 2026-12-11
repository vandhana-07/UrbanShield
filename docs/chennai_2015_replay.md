# Chennai 2015 flood replay

For the three-strategy benchmark across the 2015 and 2023 events, see the [replay comparison](replay_comparison.md).

The benchmark asks how two allocation strategies perform under identical pump, crew, and budget caps. The study covers the 16 points in UrbanShield’s bundled zone inventory.

## Inputs and evaluation

- **Rainfall.** ERA5 precipitation totaled over December 1, 2015 in Asia/Kolkata, queried per sample site from the nearest Open-Meteo grid cell. Nearby sites can share identical rainfall estimates. Spatial distance to the returned grid cell is passed to the existing rainfall weighting. [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)
- **Hazard and costs.** The replay uses the project’s bundled hazard categories and models the requirements and costs with the existing solver’s rules. The depth factor receives zero weight contribution because comparable depth observations are unavailable. The hazard layer may postdate this event, and ERA5 is retrospective reanalysis. The experiment is a retrospective response-planning study.
- **Spatial reference.** Class 1 features in the pinned NRSC flood extent archive are used as an exploratory reference. The archive has undocumented pixel classes, and the benchmark excludes classes 0 and 13. Coordinates and repaired polygon geometries are projected to WGS 84 / UTM zone 44N before computing the nearest distance. You can compare exact overlap and proximity at 250 m or 500 m. The default is 250 m. These distances define the evaluation thresholds. Pump service area and confirmed site flooding require separate evidence. [OpenCity catalog](https://data.opencity.in/dataset/chennai-floods-2015-data/resource/2056abd6-26d7-413b-9dfa-e63cbbf41ee7) · [NRSC archive mirror](https://huggingface.co/datasets/CashlessConsumer/chennai-flood-history)
- **Strategies.** Highest priority first walks the common ranking and accepts each site that fits within the remaining caps. The current CP-SAT solver maximizes the sum of the same priority scores under those caps. Both use the same per-site resource requirements. The input is sorted by priority score and site ID, and the benchmark uses a single solver worker. Neither strategy receives the satellite reference, which is applied after selection.

## Initial comparison

Four crews, six pumps, and ₹5,00,000, with a 250 m reference radius.

| Strategy | Sites assigned | Reference sites assigned | Priority-score coverage | Planned cost |
| --- | ---: | ---: | ---: | ---: |
| Highest priority first | 2 | 2 of 6 | 19.28% | ₹3,60,000 |
| UrbanShield solver | 3 | 1 of 6 | 21.70% | ₹4,70,000 |

With exact overlap, one site qualifies as a reference match. Neither plan assigns it resources under the default caps. At 500 m the comparison is 2 of 11 versus 1 of 11. The numbers quantify a trade-off between the project’s priority score and proximity to the archived extent. They represent the sampled points and modeled allocations.

## Reproduce

Run from the repository root with the normal Python dependencies installed.

```bash
python -m layers.replay --crews 4 --pumps 6 --budget 500000 --radius-m 250
python -m unittest discover -s backend/tests -p test_replay.py
```

To regenerate the snapshot, download the pinned archive outside the repository or to a temporary directory. The script checks the archive’s SHA-256 and requests the recorded rainfall date and grid settings. The versioned JSON lets the app run without contacting either data provider.

```bash
python -m pip install 'shapely>=2.1,<3' 'pyproj>=3.7,<4' pyarrow
curl --fail --location \
  'https://huggingface.co/datasets/CashlessConsumer/chennai-flood-history/resolve/60074d53fc80d5b61e07494d4c52cebafe242198/flood_extents/nrsc_flood_extent_2015.parquet' \
  --output /tmp/urbanshield-nrsc-2015.parquet
python research/build_chennai_2015.py /tmp/urbanshield-nrsc-2015.parquet
```

The comparison is also available at `GET /api/replays/chennai-2015` with query parameters `crews`, `pumps`, `budget`, and `radius_m`.
