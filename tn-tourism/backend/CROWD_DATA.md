# Crowd data collection and training status

**Status checked: 2026-12-21.** No source with verified, destination-level dated visitor counts was located for any of the six application destinations. No crowd model was trained, no metrics are available, and no data or model artifact has been fabricated.

## Official-source investigation

The official [Tamil Nadu Tourism statistics PDF](https://www.tamilnadutourism.tn.gov.in/img/Statistics_2024.pdf) is indexed as state/month-level tourist visits, not daily observations for the six hill stations. A Government of Tamil Nadu Statistical Handbook result is explicitly described as district-wise tourism visits; that level cannot separate destinations such as Ooty and Coonoor within Nilgiris. The indexed [district tourism PDF](https://csaf.des.tn.gov.in/sites/default/files/2025-07/40.TOURISM.pdf) could not be directly retrieved during this review because its host returned a TLS certificate-name error.

The official [Tamil Nadu Tourism destination pages](https://www.tamilnadutourism.tn.gov.in/) provide destination descriptions and travel information, not dated footfall observations. The [Ministry of Tourism statistics page](https://tourism.gov.in/market-research-and-statistics) and the [data.gov.in tourism search](https://www.data.gov.in/search?title=tourism) returned HTTP 403 to the retrieval tools. No qualifying destination-level dataset was verified in those portals. This is a report on sources checked, not proof that unpublished or non-indexed government records do not exist.

| Destination | Verified destination-level dated footfall found |
| --- | --- |
| Ooty | No |
| Kodaikanal | No |
| Yercaud | No |
| Coonoor | No |
| Yelagiri | No |
| Kolli Hills | No |

State- or district-level totals must not be copied down to these destinations or treated as destination-level labels. A district aggregate is not an acceptable substitute.

## Dataset format

Keep the original source file unchanged. Supply one CSV per source and a JSON manifest beside it. The model pipeline currently requires **daily** observations, one record per destination per date.

### CSV

Header:

```csv
destination,date,visitor_count,crowd_level,weekend,rain,holiday,historical_visitor_count
```

| Column | Requirement and meaning |
| --- | --- |
| `destination` | Required. Destination name or ID: `ooty`, `kodai`/`kodaikanal`, `yercaud`, `coonoor`, `yelagiri`, or `kolli`/`kolli hills`/`kollimalai`. Do not use a district name as a destination. |
| `date` | Required. Observation date in `YYYY-MM-DD`; each row represents that calendar day. |
| `visitor_count` | Required. Actual non-negative integer visitor entries for that destination and date. State whether this means people, tickets, vehicle entries, or another counting unit in the manifest. |
| `crowd_level` | Required when labels are publisher-provided. Allowed labels are `Low`, `Moderate`, `High`. If labels are derived from published count thresholds, the pipeline derives this column in memory and checks any supplied label against those thresholds. |
| `weekend` | Optional. If supplied, it must agree with the date; otherwise the pipeline derives it from the date. |
| `rain` | Optional. Use `true`, `false`, or `unknown`/blank. Unknown stays an explicit sentinel; it is not changed to “no rain.” |
| `holiday` | Optional. Use `true`, `false`, or `unknown`/blank, based on a documented calendar. Unknown stays explicit. |
| `historical_visitor_count` | Optional. If supplied, it must be a count from a documented prior period, not the same row's `visitor_count`. Blank is kept as an unknown sentinel. |

For `label_method: "documented_count_thresholds"`, the manifest must document inclusive thresholds and their source. `Low` is `visitor_count <= low_max_inclusive`, `Moderate` is above that through `moderate_max_inclusive`, and `High` is above it. The thresholds must come from the source; the pipeline will not select or invent thresholds. The current backend supports three classes only. `Very High` is rejected until a verified dataset and the serving model explicitly support it.

Duplicate rows for the same normalized destination/date are removed only if every observed value agrees. Conflicting duplicates and invalid rows appear in the validation report and block training. Rows with incomplete required values are not imputed. Dates/features are derived without changing the original CSV; visitor counts are never used as a model feature for their own crowd label.

At prediction time, `POST /api/crowd/predict` can receive `rain: null` or `holiday: null` when those inputs are unknown; omitted values are also unknown. Boolean values remain supported. Weekend is derived from the requested travel date for model inference.

### JSON provenance manifest

Template only; replace every placeholder with source documentation. Leave `verification_status` as `pending` until a person has reviewed the original source, units, coverage, and labels.

```json
{
  "publisher": "REPLACE_WITH_PUBLISHER",
  "source_url": "https://REPLACE_WITH_ORIGINAL_DATA_SOURCE",
  "retrieved_on": "YYYY-MM-DD",
  "observation_start": "YYYY-MM-DD",
  "observation_end": "YYYY-MM-DD",
  "destinations_covered": ["Ooty"],
  "observation_unit": "daily_visitor_entries",
  "collection_method": "REPLACE_WITH_DOCUMENTED_COUNTING_METHOD",
  "verification_status": "pending",
  "label_method": "published_categories",
  "label_source_url": "https://REPLACE_WITH_LABEL_DEFINITION_SOURCE"
}
```

For documented count thresholds, set `label_method` to `documented_count_thresholds` and include the source-published numbers:

```json
"crowd_count_thresholds": {
  "low_max_inclusive": "REPLACE_WITH_PUBLISHED_INTEGER",
  "moderate_max_inclusive": "REPLACE_WITH_PUBLISHED_INTEGER"
}
```

The numeric placeholders above are intentionally not usable thresholds. For training, a reviewed manifest must additionally contain `verification_status: "verified"`, `verified_by`, and `verified_on`. This is an explicit human review gate; metadata alone cannot prove that a source is authentic.

## Prepare, validate, and train

From `backend\`, validate an input without fitting or saving a model:

```powershell
python train_crowd_model.py --csv .\crowd_data.csv --manifest .\crowd_data.manifest.json --validate-only
```

Optionally save the normalized rows to a separate file for review:

```powershell
python train_crowd_model.py --csv .\crowd_data.csv --manifest .\crowd_data.manifest.json --validate-only --prepared-output .\crowd_data_prepared.csv
```

Validation reports accepted/excluded/duplicate counts, date range, class counts, and row coverage for every destination. It also reports missing destinations; partial coverage is not represented as full coverage.

Training is a separate explicit step and refuses a pending manifest, excluded rows, fewer than ten distinct dates for a date-grouped split, or a training period that does not contain every observed class:

```powershell
python train_crowd_model.py --csv .\crowd_data.csv --manifest .\crowd_data.manifest.json
```

The trainer compares Decision Tree, Random Forest, and Gradient Boosting using a chronological split over unique dates (60% train, 20% validation, 20% final test; all destinations on the same date remain in one partition). It selects on validation macro-F1 and reports final held-out accuracy, macro precision/recall/F1, confusion matrix, and class-wise metrics. There is no model-size or performance claim until this command succeeds on reviewed data.

The artifact records which destinations were observed. If a future verified dataset covers only some destinations, the model loader uses the existing rule-based fallback for destinations outside that observed coverage.
