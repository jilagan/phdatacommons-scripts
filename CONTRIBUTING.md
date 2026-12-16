# Contributing a dataset

PH Data Commons accepts Philippine public datasets from anyone who looks after one: agencies, LGUs, researchers and civic groups. You add a dataset with a pull request. A check runs on the pull request and posts its results as a comment. A maintainer reviews it, and the merge adds the dataset at the **sandbox** stage (see [STAGES.md](STAGES.md)).

## Steps

1. Fork this repository.
2. Copy `datasets/_template/` to `datasets/<your-dataset-id>/`. Use lower case and hyphens for the id.
3. Fill in `dataset.json`, `prepare.py` and `README.md` (details below).
4. Run the check yourself: `python3 -I tools/check_dataset.py report datasets/<your-dataset-id>`.
5. Open a pull request. The check runs again and comments with its report.

## dataset.json

| Field | What to put |
| :- | :- |
| `id` | Same as the folder name. |
| `title`, `publisher` | The original publisher, for example "Philippine Statistics Authority". |
| `official` | `true` when the publisher is a government body. |
| `intermediary`, `intermediary_url` | Who you got the data from, if not the publisher. For example BetterGov.ph or a GitHub repository. |
| `source_url` | An https link to the publisher's own file or page. |
| `licence`, `licence_url` | The licence as the source states it. |
| `retrieved` | The date you downloaded the source. |
| `prepare`, `output` | The script and the CSV it writes. |
| `keys` | How the data joins the commons (see below). |
| `columns` | One line for every output column, with its unit. |
| `checks` | Rules every row must pass: `not_null`, `range` (min, max), `unique` (columns), `allowed` (values). |
| `join_floor` | The share of rows you expect to match a place, from 0 to 1. Default 0.9. |
| `known_problems` | Problems you know about, each with a count. |

## Keys

The commons joins datasets on shared keys:

- **Place**: `psgc` codes with the PH prefix (region `PH13`, province `PH13803`, city or municipality `PH1380300`, barangay `PH1380300025`), or `name+province` when the source has no codes (give `name_column` and `province_column`).
- **Period**: `year` (2024), `month` (2024-07), `quarter` (2024-Q3) or `date` (2024-07-31).
- **Others**: `school_id` (DepEd six-digit ID), `psic` (PSIC 2019 code), `uacs` (budget codes), `startuppulse` (StartupPulse record id).

The check reports how many rows match each key and how. Rows that match by name, or not at all, stay in the data with a flag and a confidence. A match rate under your `join_floor` is a warning and never blocks a dataset.

## What the check fails on

- `dataset.json` is missing a required field, has no https source link, or states no licence.
- `prepare.py` fails, runs longer than 30 minutes, or writes no rows.
- An output column is not described.
- A column looks like personal data (email, phone, birth date, personal names, government ID numbers), or a cell holds an email address or mobile number. If a column is public by law, such as a contractor's registered business name, explain it under `allow_columns`.
- A period value is badly formed, or a declared check fails.

## Review and promotion

A merge by @jilagan or a named reviewer adds the dataset at the sandbox stage. Moving it to review and core follows [STAGES.md](STAGES.md), and Joben decides each move. The commons credits the original publisher first and the contributor as maintainer.

## Rules for prepare.py

- Download the public source inside the script and print its SHA-256. Do not commit data files.
- Use the standard library, or list packages in a `requirements.txt` beside the script.
- No keys or passwords. If a source needs a key, it cannot be a commons dataset yet.
