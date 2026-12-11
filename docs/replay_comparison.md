# Chennai flood replay comparison

The two replays use the same 16 study sites, hazard categories, per-site cost rules, and method for calculating priority. Event inputs are local-day ERA5 rainfall from December 1, 2015 and December 4, 2023. Each event uses residential population estimates for its own year. The 2015 archive and preprocessing are described in the [2015 methodology](chennai_2015_replay.md).

## Strategies and measures

- **Highest priority first** walks the common site ranking, choosing each site that fits within the remaining caps.
- **Priority solver** uses CP-SAT to maximize the sum of assigned sites’ priority scores.
- **Population-aware solver** uses the same CP-SAT constraints and maximizes the sum of priority score × estimated residents within 500 m. Coefficients use score basis points and population hundredths. The fixed residential catchments are disjoint. [WorldPop API, Global2 R2025A, 100 m, CC BY 4.0](https://api.worldpop.org/v3/documentation)

Each plan reports ordinary and population-weighted shares of total priority. Nearby resident counts sum the residential catchments around assigned sites. A reference match indicates proximity to the applicable satellite map. It does not establish the number of residents flooded or reached. The reference layers enter the comparison after site selection, and changing the reference radius leaves each plan’s assignments intact.

## Cyclone Michaung reference

The 2023 replay uses the flood and standing-water class in NRSC map 2023/CY/TN/01a/07122023, based on RISAT-1A imagery at 06:00 IST on December 7. The build checks the PDF checksum, reads the embedded WGS84 registration for the main map on page 1, and renders the study area at 200 DPI. It selects the red class within that crop and measures the nearest cell footprint in UTM zone 44N. The rendered grid is approximately 75 m. Labels are approximate near map and class boundaries. The December 7 image shows conditions after the storm, and peak flooding may differ. The 2015 vector archive and the 2023 digitized map have different coverage and timing. [NRSC Michaung map](https://ndrf.nrsc.gov.in/documents/Disaster_Document/2023/TN/tncyclone50dsc07122023_0600hrs/tncyclone50dsc07122023_0600hrs_map.pdf)

## Benchmark at the default caps

Four crews, six pumps, ₹5,00,000, and a 250 m reference radius. Resident estimates below are rounded to people.

| Event | Strategy | Sites assigned | Est. nearby residents | Ordinary priority covered | Weighted priority covered | Reference sites assigned | Cost |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2015 | Highest priority first | 2 | 17,999 | 19.28% | 26.73% | 2 of 6 | ₹3,60,000 |
| 2015 | Priority solver | 3 | 22,493 | 21.70% | 26.04% | 1 of 6 | ₹4,70,000 |
| 2015 | Population-aware solver | 3 | 26,853 | 20.50% | 28.30% | 1 of 6 | ₹4,70,000 |
| 2023 | Highest priority first | 2 | 18,701 | 18.80% | 26.28% | 0 of 1 | ₹3,60,000 |
| 2023 | Priority solver | 3 | 23,333 | 21.60% | 26.01% | 0 of 1 | ₹4,70,000 |
| 2023 | Population-aware solver | 3 | 27,893 | 20.21% | 28.09% | 0 of 1 | ₹4,70,000 |

At 500 m, four 2023 study sites qualify as reference matches and all three plans still assign zero of them under the default caps. The comparison demonstrates the effect of population weighting on the selected sites. Evidence of improved observed flood coverage would require a larger study sample or denser event observations.

## Reproduce

The app and CLI use versioned snapshots. Their runtime requires no data-provider connections.

```bash
python -m layers.replay --event chennai-2015
python -m layers.replay --event chennai-2023 --radius-m 500
python -m unittest discover -s backend/tests -p test_replay.py
```

To regenerate the population and Michaung snapshots, install the research dependencies and download the pinned NRSC map. The build scripts check the WorldPop release and the NRSC checksum.

```bash
python -m pip install 'shapely>=2.1,<3' 'pyproj>=3.7,<4' pyarrow 'pypdf==7.3.1' 'pymupdf==2.2'
curl --fail --location \
  'https://ndrf.nrsc.gov.in/documents/Disaster_Document/2023/TN/tncyclone50dsc07122023_0600hrs/tncyclone50dsc07122023_0600hrs_map.pdf' \
  --output /tmp/urbanshield-nrsc-2023.pdf
python research/build_replay_population.py
python research/build_chennai_2023.py /tmp/urbanshield-nrsc-2023.pdf
```

API endpoints are `GET /api/replays/chennai-2015` and `GET /api/replays/chennai-2023` with optional `crews`, `pumps`, `budget`, and `radius_m` query parameters.
