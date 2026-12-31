# NED-Beta
> "Turning data into resilience one function at a time" - J.B.

#### Nonstructural Element Database
This repository provides remote hosting and version control for the development of NED, the Nonstructural Element Database. NED is a relational database that collects information from experimental, analytical, and historic performance observations of nonstructural building elements into seismic fragilities and consequence models to support building-specific seismic performance research and assessments. Currently, the project is still in its active development and does not yet have consequence models or data from historical events, but has collected over 2000 experimental data points and compiled a fragility data set that includes and expands upon the full FEMA P-58 nonstructural database. The experimental test data and seismic fragility are explicitly related through primary and foreign key architecture within the database to promote data transparency and reuse.

## Contents
- [Database Architecture](#database-architecture)
- [Repository Organization](#repository-organization)
  - [Data Schema](#data-schema)
- [Setting up the environment](#setting-up-the-environment)
  - [Updating dependencies](#updating-dependencies)
- [Exporting Data to CSV](#exporting-data-to-csv)
  - [Using the `query_to_csv` Command](#using-the-query_to_csv-command)
- [Importing Data from CSV](#importing-data-from-csv)
  - [Using the `import_model` Command](#using-the-import_model-command)
  - [Using the `import_fragility` Command](#using-the-import_fragility-command)
  - [Using the `import_observation` Command](#using-the-import_observation-command)
    - [Label rules](#label-rules)
  - [Templates](#templates)
  - [CSV Conventions](#csv-conventions)
  - [Examples](#examples-1)
  - [Tips](#tips)
  - [Recovering from a failed import](#recovering-from-a-failed-import)
- [Front-end (UI)](#front-end-ui)
  - [Running the UI locally](#running-the-ui-locally)
  - [Push the UI to the deployment repo (maintainers)](#push-the-ui-to-the-deployment-repo-maintainers)
- [Contributors Guide](#contributors-guide)
  - [Local Development Setup](#local-development-setup)
  - [How to Add New Data or Modify Existing Data](#how-to-add-new-data-or-modify-existing-data)
  - [Changing an identifier](#changing-an-identifier)
  - [How to Modify the Database Structure](#how-to-modify-the-database-structure)
  - [Launch the Django Admin](#launch-the-django-admin)
- [Architecture Overview](#architecture-overview)
  - [Key Components](#key-components)
  - [Data Flow](#data-flow)
  - [Code quality assurance](#code-quality-assurance)
- [Disclaimer:](#disclaimer)

## Database Architecture
The goal of this project is to develop a robust and scalable database of fragility and consequence models of nonstructural building elements for seismic performance evaluation. Data is organized in a way such that each data table represents an abstract portion of the fragility model, e.g., separating observations of component performance from an experimental test from that of a fragility model and repair costs consequence models. In that way, that data is both nimble/scalable with new information and can be clearly linked back to original source data and models through explicit relational keys. The outcomes of this project will expand the applicability of performance- and recovery-based earthquake assessments, resulting in a publicly available database to support current research and building design. The figure below outlines the current portions of the database under development and future development plans.

> **Note:** the figure predates the split of each experiment record into a program, specimen, test and observation, so it still shows the old flat Experiment table. The [hierarchy diagram](ui/assets/data_dictionary.md#hierarchy) in the data dictionary shows the current structure; redrawing the figure is planned follow-up work.

<img width="950" height="1232" alt="ned_erd" src="https://github.com/user-attachments/assets/52debba8-324a-43c4-9f27-7906e7200c7c" />

## Repository Organization
- **resources/data/** - Canonical JSON data files serving as the single source of truth for the database.
- **ned_app** - Django application (python) facilitating database management (e.g., model definition, serializers, management commands).
- **ned_proj** - Django project settings.
- **resources/example_data/** - Example JSON files showing the format of each data file, and `observation_example.csv`, an example observation import whose output is the example facility, program, specimen, test and observation files.
- **resources/import_templates/** - CSV templates for the import commands (see [Importing Data from CSV](#importing-data-from-csv)), and a generated `README.md` listing the values already used for each component's specimen fields.
- **resources/archive/observation_id_map.json** - Maps each observation's id from before the experiment split (`exp…`) to its `observation_id` (see [resources/archive/README.md](resources/archive/README.md)).
- **scripts** - General project scripts that are outside the Django application management process.
- **ui** - The Streamlit front-end (browser UI). NED is the source of truth for this code; it is published to the separate deployment repo via `scripts/export_frontend.py` (see [Front-end (UI)](#front-end-ui)).
- **db.sqlite3** - SQLite database file (disposable build artifact, generated from JSON data via `python manage.py ingest`).
- **pyproject.toml** - Project metadata: runtime dependencies plus the `dev` and `ui` dependency groups.
- **uv.lock** - Locked, exact versions for every dependency; `uv sync` installs from this file.

### Data Schema
A human-readable data dictionary describing every attribute of the main tables (definitions, accepted values, and bounds) is provided in [ui/assets/data_dictionary.md](ui/assets/data_dictionary.md); it lives under `ui/` so the same document is also rendered as the *Data dictionary* page of the browser UI. The authoritative schema definition lives in the docstrings and field declarations in ned_app/models.py. The overview below provides a brief description of two attributes: the component subcategorization, recorded on each specimen, and the DS Class, recorded on each observation.

#### Component Subcategorization Hierarchy
To categorize building components, we rely on the UNIFORMAT II element classification system (NISTIR 6389). However, this system only classifies nonstructural components at a high level, and further detail is needed to adequately separate different types of components within each category for the purpose of assessing building performance.  Therefore, we propose a new subcategorization hierarchy consisting of four nested component attributes:
-	**Child Attribute 1: Connection Detail** – Describes the specific type of installation or connection type of the component, such as perimeter-fixed vs back-braced ceilings.
-	**Child Attribute 2: Material** – Describes a general grouping of components based on material, e.g., light weight vs heavy weight ceiling tiles or CPVC vs iron sprinkler pipes.
-	**Child Attribute 3: Size Class** - Describes a general grouping of components based on size, e.g., large gridded area of ceiling tiles or specific equipment size.

The purpose of the component subcategorization is to provide further structured detail to end users who use the collected data for fragility development. Each child attribute is only nested under the parent component category attribute; no explicit hierarchy exists between child attributes and not all subcategorization layers need to be assigned if they are not applicable. Consistent naming, case, and spelling schemes should be used when populating subcategorization attributes; see [Tag Conventions](#tag-conventions) below. Reviewers should review the Sweets MasterFormat construction products database to familiarize themselves with general component taxonomy and terminology prior to developing subcategorization hierarchies for particular component types.

#### Tag Conventions
The subcategorization tags (`comp_detail`, `material`, `size_class`) and `governing_design_standard` are free text, so their usefulness for searching, filtering and grouping depends on every contributor writing the same fact the same way. Nothing in the database enforces these conventions; contributors and reviewers apply them.

**Reuse an existing tag before creating a new one.** When adding new data, carefully review the tags already in use before writing any. [resources/import_templates/README.md](resources/import_templates/README.md) lists them per component. Also look at related components, since one family often shares tags: windows, curtain walls and storefronts share glazing tags, and interior and exterior doors share door tags. Use an existing tag whenever it describes the specimen, even if you would have worded it differently. Create a new tag only when no existing tag fits, because the fact is new or genuinely different, and then write it in the form below. A detail that does not change the classification (a dimension, a fastener spacing, a feature the source singles out) belongs in `comp_description` or `notes`, not in a new tag.

**Subcategorization tags** (`comp_detail`, `material`, `size_class`):
- A tag with several levels lists them from general to specific, separated by a space, a hyphen and a space: `Full height - Fixed`, `Swinging - Fire-rated`, `Dry-glazed stick built - Monolithic (single-pane)`.
- The first word of every level starts with a capital letter. Every other word is lowercase, except proper nouns, acronyms, designations and unit abbreviations: `Fully tempered`, `Annealed and laminated`, `SDC D/E/F hospital - Braced - Hard ceiling`, `Schedule 40 ASTM A53Grade B black steel pipe`, `100 to 350 kVA`.
- Alternatives within one level are joined by a slash with no spaces: `Roll-up/slide-up`, `SDC A/B`.
- A tag is a label, not a sentence: no final period.
- Write the same fact with the same words as the existing tags. A door is `Fire-rated` or `Not fire-rated`; a pair of facts keeps one order (`Annealed and laminated`, not `Laminated and annealed`).
- `size_class` is a size class relative to other components of the same type. The measured dimensions of one specimen, such as a door's width and height, go in `comp_description`.

**Governing design standard** (`governing_design_standard`):
- Write the designation as its publisher writes it, with no other words: `NZS 4284`, not `New Zealand standard NZS4284`; `ASME A17.1`, not `ASME A17.1 provisions`.
- If the designation carries its own edition suffix, that is the edition: `ASTM C754-11`, `ASTM E580/E580M-11b`. Otherwise add the edition year in parentheses: `International Building Code (2006)`, `NFPA 13 (2010)`. Leave the year off if the source does not give it.
- Separate several standards with a semicolon and a space: `ASCE 7-10; ACI 318-08; PCI MNL 120-04; ANSI/AISC 360-05`. A slash belongs to a joint designation (`AAMA/WDMA/CSA 101/I.S.2/A440-22`), never between two standards.

#### DS Class
To provide a structured detail of observed damage attributes, we propose a DS Class attribute consisting of the possible mutually exclusive classifications: 
-	**No damage**: no change in state was observed from the test.
-	**Inconsequential Damage**: (aesthetic) damage was observed but is unlikely to require repair or impact system operation (no action required). E.g., if the component was hidden would the building user ever know there was a problem? Or would the building performance be affected in any way? 
-	**Consequential Damage**: May require repair or impact system operation (observable and requires action).

![image](https://github.com/user-attachments/assets/b9f4a4bd-3083-4028-bc7b-dba06b1f3dd0)

The purpose of the DS Class attribute is to provide a first-pass structured grouping of observed damage to aid in later fragility development. However, we recognize that any grouping of damage states introduces subjectiveness into the process. Therefore, our goal is to implement as little subjectiveness as possible while still providing useful structured data for later users of the database. This attribute simply acts to separate consequential damage from inconsequential damage. Further separation of consequential damage into multiple damage states is an attribute of the damage state itself and not the initial observation of damage and is therefore up to the fragility developer to refine.

All observations of damage in the database are assigned into one of the three aforementioned DS classes; if for some reason a damage state class cannot be identified by the contributor, it should be flagged as “unknown”. When in doubt, we err towards assigning observed damage as consequential, to allow the later fragility developers the option to decide whether or not to include the observation in their fragility development.

#### New Specimen or New Test
A specimen is one physical installation of one component, and a test is one loading run of it. When a reference loads the same installation again, decide whether the result is a new specimen or another test of the same specimen. This is a judgment call, guided by these cases:
-	**A physical change that alters the specimen's target performance or installation makes a new specimen**, for example adding bracing to an unbraced component, or removing it. Give the new specimen its own label, and say in its `notes` which specimen it was changed from.
-	**A repair that restores the specimen to its state before it was first damaged, without changing its target performance or installation, makes a new test of the same specimen.** Record the damage carried into the test in `prior_damage` and the repair in `prior_damage_repaired`.
-	**A test that follows damage nobody repaired is also a new test of the same specimen**, for example the next, stronger motion of a test series. Record the damage carried into it in `prior_damage`, and that it was not repaired in `prior_damage_repaired`.
-	**A change to the test setup is a variation of the test, not a new specimen**, for example the loading condition, an axial load, the position of a movable object in the building, or the location of an elevator cab and counterweight. Record the variation in the test's label, `loading_protocol` or `notes`.

Several tests of one specimen each need a `test_order` (see the `test_order` rule under [Label rules](#label-rules)).

Two cases concern the reference rather than the specimen:
-	**One specimen of a program is documented by its own report.** Keep it in the program and set its `reference` in `specimen.json`, which overrides the program's. A paper that reports its own test campaign gets its own program instead.
-	**Two papers report the same tests.** Keep both sets of records, each under its own reference, and give the matching specimens the same label. Say in the `notes` of each which records it matches and where the values differ, so that nobody counts the tests twice.

Where a case fits none of these, choose the closest reading and explain the choice in the notes.

## Setting up the environment
NED manages its Python environment with [uv](https://docs.astral.sh/uv/). Install it once, with no admin rights required:
```bash
# macOS/Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# Windows PowerShell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# or, via an existing package manager
pipx install uv
brew install uv
```
NED targets Python 3.11 and up; `.python-version` pins 3.12 for local environments, and uv downloads that version if it is not already on your machine.

From the repository root, run:
```bash
uv sync
```
This creates a virtual environment in a `.venv` folder and installs every dependency from `uv.lock`, including the `dev` group (ruff, codespell, pytest) and the `ui` group (streamlit, pandas, numpy, plotly); both sync by default. There are two ways to run a command inside that environment: prefix it with `uv run` (e.g. `uv run python manage.py migrate`), or activate the environment once per shell (`source .venv/bin/activate`, or `.venv\Scripts\activate` on Windows) and run commands directly.

The command examples in this README are written as `python manage.py ...`; run them with an activated environment or a `uv run` prefix.

### Updating dependencies
To add, remove, or change a dependency, edit `pyproject.toml`, then run `uv lock` followed by `uv sync`. Commit `pyproject.toml` and `uv.lock` together. The front-end's pip `requirements.txt` is derived from the lock at publish time and is not committed (see [Push the UI to the deployment repo](#push-the-ui-to-the-deployment-repo-maintainers)).

To upgrade a single package, run `uv lock --upgrade-package NAME`; to upgrade everything, run `uv lock --upgrade`. `ruff`, `codespell` and `pytest` are pinned to exact versions in `pyproject.toml` to ensure robust CI results.


## Exporting Data to CSV

The NED database includes a management command for simple table queries and exporting results to CSV files. The command does not currently handle more complex table queries such as filtering by partial strings or joining results across tables.

### Using the `query_to_csv` Command

The `query_to_csv` management command allows you to export any database table to CSV format with optional filtering and field selection.

#### Basic Usage

**Export all records from a table:**
```bash
python manage.py query_to_csv --model Observation --output_file exports/all_experiments.csv
```

This exports all fields from the Observation table to a CSV file. The output directory will be created automatically if it doesn't exist.

#### Available Parameters

| Parameter | Required | Description |
|-----------|----------|-------------|
| `--model` | Yes | Model name to query (e.g., `Observation`, `Reference`, `Component`, `FragilityModel`) |
| `--output_file` | Yes | Path where the CSV file will be saved |
| `--fields` | No | Comma-separated list of specific fields to export (default: all fields) |
| `--filter` | No | Comma-separated key=value pairs to filter results |

#### Examples

**Export specific fields only:**
```bash
python manage.py query_to_csv --model Observation \
  --output_file exports/experiment_summary.csv \
  --fields observation_id,test,ds_class,edp_value
```

**Export with filters (AND logic):**

Filters apply to the model being exported. Specimen-level fields (such as `material` and `contributor`) are filtered on `Specimen`, and test-level fields (such as `test_type`) on `Test`:
```bash
python manage.py query_to_csv --model Specimen \
  --output_file exports/steel_specimens.csv \
  --filter material=Steel,contributor=John

python manage.py query_to_csv --model Test \
  --output_file exports/monotonic_tests.csv \
  --filter test_type__startswith=Monotonic
```
Filter values can't contain commas (commas separate the filters), so a test type such as `Monotonic, tension` is matched with a lookup like `__startswith`.

**Combine field selection and filtering:**
```bash
python manage.py query_to_csv --model Specimen \
  --output_file exports/filtered_data.csv \
  --fields specimen_id,name,material,component \
  --filter contributor=John
```

#### Available Models
To see all available models in the database, run:

```bash
python manage.py query_to_csv --list-models
```

This will display a complete list of queryable models. Use the exact model name (case-sensitive) when specifying the `--model` argument.

#### Tips and Best Practices

- **Filter logic**: Multiple filters use AND logic (all conditions must match). For complex queries, consider using the Django shell
- **Large exports**: For tables with thousands of records, specify `--fields` to reduce file size
- **Dates and special characters**: The CSV output uses UTF-8 encoding to properly handle special characters common in engineering data
- **Verify output**: Open the CSV file in your preferred spreadsheet application (Excel, Google Sheets, etc.) to verify the export

#### Troubleshooting

**"Model not found" error:**
```bash
# Ensure the model name matches exactly (case-sensitive)
python manage.py query_to_csv --model observation  # ❌ Wrong (lowercase)
python manage.py query_to_csv --model Observation  # ✅ Correct
```

**No data exported:**
Check your filter conditions. If a filter returns no results, the command will report "No data found matching criteria."

```bash
# Debug: Export all records first to see what values exist
python manage.py query_to_csv --model Specimen --output_file test.csv

# Then apply filters based on actual values in the data
python manage.py query_to_csv --model Specimen --output_file filtered.csv --filter material=Steel
```

**File path issues on Windows:**
Use forward slashes or raw strings in PowerShell:
```powershell
# Using forward slashes
python manage.py query_to_csv --model Observation --output_file exports/data.csv

# Or escape backslashes
python manage.py query_to_csv --model Observation --output_file exports\\data.csv
```


## Importing Data from CSV

The NED database includes a management command for importing new records from CSV files directly into the canonical JSON source data. This provides an alternative to manually editing JSON files, which may be preferable for contributors working primarily in spreadsheet tools.

> **Important:** `import_model` and `import_fragility` only convert your CSV into JSON and append it to the source files — they do **not** validate the data. `import_observation` checks identity and consistency before it writes anything, and its `--dry_run` runs the full validation (a real `ingest` of a scratch copy) without writing. After importing, you must (1) check JSON files in the `resources/data/` directory to ensure what has been appended to the source files is correct, (2) run `python manage.py ingest` to load the new records into the database, and (3) run `python manage.py test` to validate them. `ingest` reports any invalid records and exits with a non-zero status if any fail.

### Using the `import_model` Command

Use `import_model` to import **Reference** or **ObservationFragilityModelBridge** records from a CSV. For fragility models, curves, and component links, use [`import_fragility`](#using-the-import_fragility-command) instead; for observations, use [`import_observation`](#using-the-import_observation-command).

#### Basic Usage

```bash
python manage.py import_model --model Reference --input_file my_data.csv
```

#### Available Parameters

| Parameter | Required | Description |
|-----------|----------|-------------|
| `--model` | Yes | Model name to import (`Reference` or `ObservationFragilityModelBridge`) |
| `--input_file` | Yes | Path to the CSV file containing new records |
| `--dry_run` | No | Report what would be appended without writing any changes |
| `--list-models` | No | Show all models that support CSV import |

### Using the `import_fragility` Command

The `import_fragility` command imports fragility models, their damage-state curves, and component links all at once from a single flat join CSV. This is the recommended workflow for adding new fragility models.

Each row in the CSV represents one damage state (one `FragilityCurve`). Multiple rows sharing the same `reference` and `model_id` belong to the same fragility model and must repeat the model-level fields identically.

#### Basic Usage

```bash
python manage.py import_fragility --input_file my_fragilities.csv
```

#### Available Parameters

| Parameter | Required | Description |
|-----------|----------|-------------|
| `--input_file` | Yes | Path to the fragility import CSV file |
| `--dry_run` | No | Report what would be appended without writing any changes |

### Using the `import_observation` Command

The `import_observation` command imports experimental observations from a single flat CSV, one row per observation. Each row also names the facility, program, specimen and test the observation belongs to, so the command splits the rows across `facility.json`, `program.json`, `specimen.json`, `test.json` and `observation.json`, creates the parent records that don't exist yet, and derives every id. This is the only way to add observations, or the records above them (see [How to Add New Data or Modify Existing Data](#how-to-add-new-data-or-modify-existing-data)).

#### Basic Usage

```bash
python manage.py import_observation --input_file my_observations.csv --dry_run
python manage.py import_observation --input_file my_observations.csv
```

#### Available Parameters

| Parameter | Required | Description |
|-----------|----------|-------------|
| `--input_file` | Yes | Path to the observation import CSV file |
| `--dry_run` | No | Import into a scratch copy of the data directory, then run `migrate` and `ingest` into a scratch database and the JSON integrity checks over the copy. Reports every problem and writes nothing. It rebuilds the whole database, so it takes minutes |
| `--data_dir` | No | The JSON data directory to import into (default: `resources/data/`) |

**What is checked, and where.** The command itself checks identity and consistency: the header, the identity columns, the labels, that the rows naming a record agree, and that no id is taken. Choice values, required fields and the component are checked by `ingest`, which is what `--dry_run` runs on the scratch copy, so the dry run applies the same checks `ingest` will apply after a real import (you still regenerate the fixture afterwards: see the [working order](#working-order)). **Always run the dry run first.** Every problem the command finds is reported with its row and column, and both values where two disagree, and nothing is written until all of them are fixed. A disagreement is never resolved by majority vote or by taking the first row.

#### Template columns

Start from `resources/import_templates/observation_template.csv`. Rows that describe the same specimen or test repeat its columns. The *Record* column says which record a column fills in; the fields themselves are defined in the [data dictionary](ui/assets/data_dictionary.md).

| Column | Record | Required | Notes |
|---|---|---|---|
| `reference` | Program | Yes | The `reference_id` of an existing reference (e.g. `Smith-2020`). Import the reference first. It is always the program's reference: the command never sets a specimen's reference override |
| `program` | Program | No | Leave blank for the reference's single program, which is created on first use. Fill it only when one reference documents more than one program: an existing `program_id`, or the label of a new program |
| `facility` | Specimen | Yes | The label of the facility where the specimen was tested. A new label creates the facility |
| `facility_location` | Facility | No | Where the facility is. Sets the location of a new facility; for an existing one, leave it blank or match the stored value |
| `specimen` | Specimen | Yes | The specimen's label |
| `specimen_name` | Specimen | No | The specimen's name or ID as the paper writes it, verbatim. The app shows the label when it's blank |
| `contributor`, `component`, `comp_detail`, `material`, `size_class`, `design_objective`, `governing_design_standard`, `comp_description` | Specimen | `component`, `comp_description` | `component` is an existing `component_id`. [resources/import_templates/README.md](resources/import_templates/README.md) lists the values already used for each component; reuse one where it fits, and write a new one in the [Tag Conventions](#tag-conventions) form |
| `specimen_notes` | Specimen | No | |
| `test` | Test | Yes | The test's label, as the paper names the test; `a` for a specimen's only test. Labels carry no order |
| `test_order` | Test | When the specimen has more than one test | The paper's test number: see the `test_order` rule under [Label rules](#label-rules) |
| `test_type`, `loading_protocol`, `peak_test_amplitude` | Test | `test_type` | |
| `prior_damage`, `prior_damage_repaired` | Test | No | About the test, not the previous observation: the specimen's condition entering this test, and whether that damage was repaired before it |
| `test_notes` | Test | No | |
| `observation` | Observation | Yes | The observation's label. Observations sort by it as text: see [Label rules](#label-rules) |
| `damage_location`, `ds_description`, `ds_class`, `edp_metric`, `edp_unit`, `edp_value`, `alt_edp_metric`, `alt_edp_unit`, `alt_edp_value`, `notes` | Observation | `ds_description`, `ds_class`, `edp_metric`, `edp_unit`, `edp_value` | `edp_value` may be blank only when it is genuinely unavailable |

**Every template column must be in the header**, once and spelled as in the template, in any order. A missing, misspelled, repeated or extra column is an error, because its values would otherwise be lost without notice. To leave an optional column out, keep it and leave its cells blank.

The **identity columns**, `reference`, `facility`, `specimen`, `test` and `observation`, must also be filled in on every row. Rows are grouped by them: the rows with the same `reference` and `program` belong to one program, the rows with the same `specimen` label in that program to one specimen, the rows with the same `test` label in that specimen to one test, and every row is one observation.

Whether a reloading of the same installation is a new specimen or another test of it is explained under [New Specimen or New Test](#new-specimen-or-new-test).

A few fields are not in the template. A new facility or program is created with a blank `name` and `notes` (the command reminds you to name a new facility), and a new specimen with no reference override (`Specimen.reference` is null). Set them afterwards by editing the JSON.

#### Label rules

The `facility`, `program`, `specimen`, `test` and `observation` columns are **labels**: short identifiers you choose, from which NED derives each record's id by joining it to its parent's id with `|`. The program's id is its label, or the reference id when the label is blank, so observation `obs01` of test `1` of specimen `W1` in the program of `Smith-2020` is `Smith-2020|W1|1|obs01`.

- **Characters:** 1 to 100 letters, digits, `_`, `.` and `-`. No spaces, and no `|`, which separates the parts of an id. An invalid label is an error whose message suggests a valid one (`Specimen 3` → `Specimen_3`); the command never rewrites a label for you.
- **Case is kept but not significant.** `S6` and `s6` are the same label, so they can't both exist under one parent. A label that differs from a stored one only in case (`ucsd_lab` for a stored `UCSD_Lab`) is an error naming both spellings; use the stored one.
- **Uniqueness:** a facility label and a program label are unique across the whole database (a facility has no parent, and a program label replaces the reference id outright, so it can't equal another program's id). A specimen label is unique within its program, a test label within its specimen, and an observation label within its test.
- **The `reference_label` rule:** a reference's optional `reference_label` is a token in its derived `reference_id`, with stricter rules than the labels here: 1 to 100 letters, digits and underscores only (no hyphens, since the hyphen comes before the year, and no dots or spaces), no leading or trailing underscore, and not a bare number such as a year. The labels here may use `.` and `-`, and may be a bare number (test `1`).
- **Test labels carry no order.** Name the test as the paper does (`Test_14`, `B-1`). The order goes in `test_order`. A test labelled `1` with a blank `test_order`, as a few in the data are, is not known to be its specimen's first.
- **Observation labels sort as text**, and a test's observations are shown in label order, so `10` sorts before `2`. Zero-pad numbers (`01`, `02`), or better, use a prefix (`obs01`, `obs02`): Excel strips the leading zeros from a bare number such as `01`. Excel also rewrites other labels that look like numbers or dates, and the result can still be a valid label that the command accepts: `1.10` becomes `1.1`, and `1-2` becomes `2-Jan`. Format the label columns as Text before you type in them. The command warns when a test's observation labels have numbers of different widths.
- **The `test_order` rule:** the paper's test number, copied exactly, gaps included (tests 7–13 stay 7–13), as a positive whole number unique within the specimen. If the paper's identifiers aren't whole numbers (`3a`, `3b`), put them in the `test` label, give whole numbers that keep their order here, and say so in `test_notes`. Leave it blank if the paper gives no basis for an order, rather than writing `1`: NED may hold only some of a specimen's tests, so an invented order can be wrong.
  - **Required when a specimen has more than one test**, on every one of its tests, because the order decides whether earlier damage was present. The command reports a missing order, including on a stored test: to add a second test to a specimen whose stored test has no order, set that order in `test.json` first (the command never changes a stored test). If a paper reports several tests of one specimen and gives no basis for their order, raise it before importing.

To change a label once it is in the data, use `rename_identity`; see [Changing an identifier](#changing-an-identifier).

#### Existing records

A CSV can add tests to an existing specimen, or observations to an existing test, by naming it with the same identity columns.

- **A blank cell for an existing record means "not restated".** A row adding an observation to a stored test still fills in the identity columns, but can leave the specimen's and test's other columns (`comp_description`, `test_type` and so on) blank. A cell that is filled in must equal the stored value, after trimming spaces at either end and normalizing line endings.
- **For a new record, every row naming it must agree exactly** on its columns.
- **The reference must already exist.** A program that exists under a different reference is an error, and so is a blank `program` when the reference has only labelled programs, or when other rows give the same reference a new labelled program (it would otherwise create a second program silently).
- **An observation that already exists is an error**, so re-importing the same CSV fails and writes nothing.

#### Working order

1. **References first,** with `import_model --model Reference` (see [Using the `import_model` Command](#using-the-import_model-command)). If your specimens use a component type NED doesn't have yet, add it to `component.json` by hand; there is no component importer.
2. **Observations,** with `import_observation`: run it with `--dry_run`, fix what it reports, then run it without.
3. **Fragility models,** if you have any, with `import_fragility`.
4. **Observation–fragility links,** with `import_model --model ObservationFragilityModelBridge`. They need each observation's `observation_id`. `import_observation` lists the new ones, and you can also build them from your CSV: the `program_id`, then the specimen, test and observation labels, joined with `|` (e.g. `Smith-2020|W1|1|obs01`).
5. **Validate and regenerate the fixture.** After a real import into `resources/data/`, the command prints the steps: build a fresh database, regenerate the fixture, run the tests, and commit the data and the fixture together (see [Validate Locally](#3-validate-locally-recommended)). If you like, also rerun `python scripts/list_field_values.py` to refresh the list of existing specimen values, and commit it with them.

#### Trying the example

`resources/example_data/observation_example.csv` is a complete example: one facility, one program, one specimen, two tests and four observations. Its reference (`Smith-2020`) and component (`A.10.1.1.A`) are placeholders that aren't in the real data, so run it against a scratch data directory seeded with the example reference and component, never against `resources/data/`:

```bash
mkdir example_run
cp resources/example_data/reference.json resources/example_data/component.json example_run/
python manage.py import_observation --input_file resources/example_data/observation_example.csv --data_dir example_run --dry_run
python manage.py import_observation --input_file resources/example_data/observation_example.csv --data_dir example_run
```
In PowerShell, copy the two files with `Copy-Item resources/example_data/reference.json, resources/example_data/component.json example_run/`.

The dry run leaves `example_run/` untouched. The real import writes `facility.json`, `program.json`, `specimen.json`, `test.json` and `observation.json` there, identical to the files of the same names in `resources/example_data/`. Running it again fails on the four existing observations and writes nothing. Delete `example_run/` when you are done.


### Templates

CSV templates with example rows are provided in `resources/import_templates/`. Copy the relevant template, replace the example row(s) with your data, and remove any rows you do not wish to import. `resources/import_templates/README.md` lists the values already used for each component's specimen fields; it is generated by `python scripts/list_field_values.py`. The list is a snapshot that nothing checks; rerun the script after adding or changing specimens to refresh it (see [Validate Locally](#3-validate-locally-recommended)).

### CSV Conventions

- **Foreign key columns** point at an existing record by its identifier, not a numeric database ID:
  - `reference` → the generated id of the reference it belongs to (e.g., `Smith-2020`)
  - `component` → the `component_id` (e.g., `D.50.2.1.A`)
  - `fragility_model` → the full `fragility_model_id` (e.g., `Smith-2020|fra001`)
  - `observation` (in the observation–fragility link template) → the derived `observation_id`, `{test_id}|{label}` (e.g., `Smith-2020|S1|a|01`)
- **In the observation template**, the `facility`, `program`, `specimen`, `test` and `observation` columns hold labels, not ids: see [Label rules](#label-rules).
- **Choice fields** must exactly match one of the valid values. See the [data dictionary](ui/assets/data_dictionary.md#shared-choice-vocabularies) or `ned_app/models.py` for accepted values.
- **Optional numeric fields** (e.g., `alt_edp_value`) may be left blank; they will be stored as `null`.
- **Values containing commas** must be wrapped in double quotes (standard CSV quoting).
- Files should be **UTF-8** encoded and **comma-delimited**. Some non-US Excel versions save semicolon-delimited CSVs; if the importer reports this, re-save as *CSV UTF-8 (Comma delimited)*.
- **Reference imports** use flattened `csl_*` columns for the bibliographic details; the command reconstructs them into the nested CSL-JSON `csl_data`. NED generates the `reference_id` for you at ingest from the first author's surname and the year (e.g. `Smith-2020`). Fill the optional `reference_label` column to choose the token yourself — for an institutional author (e.g. `FEMA_P58`), or when two references would otherwise derive the same id (same surname and year), which **requires** a distinguishing label. See the `reference_label` rule under [Label rules](#label-rules) for the characters allowed, and see [How to Add New Data or Modify Existing Data](#how-to-add-new-data-or-modify-existing-data) for details.

### Examples

**Preview an import without writing changes:**
```bash
python manage.py import_model --model Reference \
  --input_file my_references.csv \
  --dry_run
```

**Import references:**
```bash
python manage.py import_model --model Reference \
  --input_file my_references.csv
```

**Import observation-fragility links:**
```bash
python manage.py import_model --model ObservationFragilityModelBridge \
  --input_file my_links.csv
```

**Import fragility model and curves:**
```bash
python manage.py import_fragility --input_file my_fragilities.csv
```

### Tips

- **Import order matters for foreign keys.** Import `Reference` records before the records that reference them; `ingest` resolves foreign keys by natural key, so the target records must already be present. See the [working order](#working-order) for observations.
- **Use `--dry_run` first** to preview which records would be appended (and surface the column warning) before changing the JSON files.
- **Always run `ingest` and the test suite after importing** — they are where invalid values, choices, and foreign keys are caught.
- **Commit after each successful batch.** Once `ingest` and the tests pass, commit before starting the next import. Each commit is a safe checkpoint: if a later batch fails validation, you can restore to it without losing the batches you already verified.
- **Windows path syntax**: Use forward slashes or quoted backslashes in PowerShell:
  ```powershell
  python manage.py import_model --model Reference --input_file exports/my_data.csv
  ```

### Recovering from a failed import

If `ingest` reports errors, **stop before committing.** The invalid records are already in the canonical JSON files, because the import step only converts and appends without validating. `ingest` also applies records one at a time without a wrapping transaction, so the database now holds whatever it created before the failure. Since `ingest` never deletes, restoring the JSON is not enough on its own; you must also rebuild the database.

Assuming your last good batch is already committed (see the tip above), recover in two steps:

1. **Discard the appended JSON**, which reverts only the failed batch:
   ```bash
   git restore resources/data/
   ```
2. **Rebuild the database** from the restored source, so it no longer contains the partially-applied records:
   ```bash
   rm -f db.sqlite3
   python manage.py migrate
   python manage.py ingest
   ```

Then fix the CSV and import again.


## Front-end (UI)
The `ui/` directory contains the Streamlit application that powers the browser-based NED interface. The deployed version is hosted from a **separate** repository so that deployment can be handed off independently of the database back end. To avoid two sources of truth, **the code is authored here, in `ui/`, and published outward**. The only handshake between the two repositories is the database (`db.sqlite3`), which is built from the canonical JSON data and injected into the front-end at publish time.

### Running the UI locally
The UI reads the database path from the `DB_PATH` environment variable, defaulting to a bundled copy. Point it at your locally built `db.sqlite3` so the UI reflects your back-end changes immediately. The UI's dependencies are part of the environment that `uv sync` builds (see [Setting up the environment](#setting-up-the-environment)), so there is nothing extra to install.

```
# 1. From the project root, build the database from the canonical data
uv run python manage.py migrate
uv run python manage.py ingest

# 2. **Run the app from inside ui/,** pointed at your local database
cd ui
DB_PATH=../db.sqlite3 AUTH_ENABLED=false uv run streamlit run app.py
```
On Windows PowerShell, step 2 is: `cd ui; $env:DB_PATH = "../db.sqlite3"; $env:AUTH_ENABLED = "false"; uv run streamlit run app.py`.

- Run from **inside `ui/`**. The app resolves its assets (`assets/logo.png`) and Streamlit config (`.streamlit/config.toml`) relative to the current directory, just as it does from the repo root when deployed. Running from elsewhere breaks those paths.
- `DB_PATH` is resolved relative to the current directory (`ui/` here), so `../db.sqlite3` points at the database you built in the project root. It is required: without it the app looks for its bundled deployment copy at `backend/db.sqlite3`, which does not exist in a local checkout.
- `AUTH_ENABLED=false` skips the login screen for local use. Authentication is on by default; the deployment supplies `APP_USERNAME` / `APP_PASSWORD`. To exercise the login flow locally instead, omit `AUTH_ENABLED` and set those two variables.

Add data or change the schema, re-run `ingest`, refresh the browser, and the changes appear in the UI.

### Push the UI to the deployment repo (maintainers)
`scripts/export_frontend.py` pushes the front-end code and the freshly built database into a clone of `ned-frontend`. It is *non-destructive*: it writes only the NED-owned paths plus `backend/db.sqlite3`, leaving the deployment repo's own files (`deploy/`, `.streamlit/secrets.toml`, etc.) untouched.

```bash
# Rebuild the db, then write code + db into the deployment repo's working tree
python scripts/export_frontend.py --frontend ../ned-frontend --rebuild-db
```
Useful flags: `--rebuild-db` (run `migrate` + `ingest` first). Run `python scripts/export_frontend.py --help` for details.

The export script generates the deployment repo's `requirements.txt` from `uv.lock` (the `ui` group) and writes it straight into the deployment repo; it is never committed to NED. It refuses to run while `ui/`, `pyproject.toml`, or `uv.lock` has uncommitted changes, so everything published matches the NED commit it reports. To see the pins without publishing, run `python scripts/export_requirements.py` (prints to stdout; `-o FILE` writes a file).


## Contributors Guide

### Local Development Setup

After installing dependencies, you must set up the local database:

```bash
# 1. Apply database migrations
python manage.py migrate

# 2. Build the database from canonical JSON data (REQUIRED)
python manage.py ingest
```

The `ingest` command reads all JSON files from `resources/data/` and populates the SQLite database. This step is mandatory for local development, as the `db.sqlite3` file is not tracked in version control—it's a disposable build artifact generated from the JSON source data.

### How to Add New Data or Modify Existing Data
We welcome contributions of new experimental results, reference data, and fragility models! Because NED uses a **"Git-as-Source"** architecture, adding data, or correcting existing records involves working directly with the JSON files that serve as our single source of truth.


Follow this step-by-step guide to contribute:

#### 1. Fork and Branch
Create your own fork of the repository and start a new feature branch for your specific contribution (e.g., `data/add-ucsd-experiments`).


#### 2. Add Your Data or Edit existing data
You have two options for adding data. **New observations must use Option B:** observations, and the facilities, programs, specimens and tests they belong to, are added only with `import_observation`, which derives their ids and checks that the rows describing each record agree. Never add records to `facility.json`, `program.json`, `specimen.json`, `test.json` or `observation.json` by hand.

**Option A — Edit JSON directly** (for references, components and fragility data, and for correcting values in any file):
Directly edit the JSON files in the `resources/data/` directory.
*   **Important:** Do **not** use the Django Admin interface or a web API to input new data.
*   **Templates:** Check `resources/example_data/` for examples of proper formatting.
*   **Components** are always added this way, in `component.json`: there is no component importer.

> **Reference identifiers are auto-generated — do not assign them.** When adding a reference, provide only the bibliographic `csl_data` (with **no `id` field**) plus, optionally, a `reference_label`. NED derives the `reference_id` at ingest: `<reference_label>-<year>` when a label is set, otherwise `<first-author-surname>-<year>` (e.g. `Smith-2020`). Use `reference_label` (see the `reference_label` rule under [Label rules](#label-rules)) to choose the token yourself — for an institutional author (e.g. `FEMA_P58`) or one author's multiple works (e.g. `Bhatta_CladdingCyclic`). **A distinguishing `reference_label` is required whenever two references would otherwise derive the same id** (same first-author surname and year); without one they collide and silently merge on ingest, so a data-integrity test rejects duplicate derived ids. Any `reference_id`, or any `id` inside `csl_data`, that you include is **ignored and stripped on ingest**, so a stored value can never disagree with the derived id. Records in `program.json`, `specimen.json`, `fragility_model.json`, and the bridge/curve files refer to a reference by its derived `reference_id`.

**Option B — Import from CSV** (useful for larger datasets or contributors who prefer spreadsheet tools):
Populate a CSV template from `resources/import_templates/` and use the appropriate import command:
```bash
# Observations, with their facilities, programs, specimens and tests (one flat CSV)
python manage.py import_observation --input_file my_observations.csv --dry_run
python manage.py import_observation --input_file my_observations.csv

# References, and observation-fragility links (import the references first)
python manage.py import_model --model Reference --input_file my_references.csv
python manage.py import_model --model ObservationFragilityModelBridge --input_file my_links.csv

# Fragility models, curves, and component links (all in one flat CSV)
python manage.py import_fragility --input_file my_fragilities.csv
```
See [Importing Data from CSV](#importing-data-from-csv) for full instructions, and the [working order](#working-order) when you add references, observations and fragility links together.
*   **Common Files:**
    *   `facility.json`, `program.json`, `specimen.json`, `test.json`, `observation.json`: Experimental results, as a hierarchy. Written by `import_observation`.
    *   `reference.json`: For new bibliographic references.
    *   `component.json`: For new component types (edited by hand).
    *   `fragility_model.json`, `fragility_curve.json`, `component_fragility_model_bridge.json`: For new fragility functions. Written by `import_fragility`.
    *   `observation_fragility_model_bridge.json`: Links between observations and fragility models.
*   **Editing Existing Records:** Only modify field values; do **not** change the data structure or schema.    

If modifying existing data:
*   **Important:** Only modify field values; do not change the structure or schema. Hand-editing JSON is for correcting values, never for adding records to the hierarchy files (see Option B above). If you need to add, rename, or remove a *field*, stop here and follow [How to Modify the Database Structure](#how-to-modify-the-database-structure) instead — schema changes go through the Django model, never through these files.
*   **Examples of valid modifications:**
    *   Correcting spelling or grammar in descriptions
    *   Updating numeric values or material classifications
    *   Adding or refining component details
    *   Correcting references or citations (a change to a citation, a `reference_label` or any `label` goes through `rename_identity`: see [Changing an identifier](#changing-an-identifier))

> **For large or systematic edits, use a script — don't hand-edit or use the Django admin.** When a change touches many records (e.g. renaming a stored *value* across the dataset, or recomputing a derived field), write a small script that performs the edit and commit it together with the resulting JSON change, so a reviewer can see the logic behind the diff. Remove the script in the very next commit, so it does not linger after the change; reviewers still see it in the commit that made the change. Large opaque hand-edits — and the Django admin, whose changes leave no reviewable logic and bypass the ingest validation and id-derivation rules — make the diff challenging to audit. This applies to values only: a **field name** is part of the schema, so renaming one is a migration, not a scripted edit of the JSON.

#### 3. Validate Locally (Recommended)
Before submitting, we strongly recommend building the database locally to catch any errors. This ensures your data fits the schema and doesn't break any links.

**Build a fresh local DB:**
```bash
rm -f db.sqlite3
python manage.py migrate
python manage.py ingest
```
`ingest` stops with an error if any record fails, if a record holds a key that is not one of its fields (often a misspelling), if a specimen with several tests has one without a `test_order`, or if the data directory holds a JSON file it does not read.

Start from a fresh database, not one you have been ingesting into: the fixture below is dumped from it, and only a fresh build keeps the fixture's keys and order stable, so its diff shows just your changes. On Windows, deleting `db.sqlite3` fails while the Streamlit UI has it open, so stop the UI first (in PowerShell, delete it with `Remove-Item db.sqlite3`).

**Regenerate the fixture snapshot:**

**Windows (PowerShell):**
```powershell
$env:PYTHONUTF8 = "1"
python manage.py dumpdata ned_app --indent 2 --output ned_app/fixtures/initial_data.json
```

**macOS/Linux/WSL:**
```bash
PYTHONUTF8=1 python manage.py dumpdata ned_app --indent 2 --output ned_app/fixtures/initial_data.json
```

*   *Why:* The fixture is a snapshot of the expected database state. Your data modifications must be captured in it so tests pass. Always use `--output` (or `-o`) rather than shell redirection (`>`). On Windows, also set `PYTHONUTF8=1` so Python's entire I/O stack uses UTF-8 — without it, Django's serializer will fail or corrupt any non-ASCII characters (e.g., Unicode fractions, special hyphens) when the Windows system code page is active.

**Run the integrity check:**
```bash
python manage.py test ned_app.tests
```
*   *What this checks:* It verifies that all Foreign Keys match (e.g., every specimen points to a valid component ID) and that Primary Keys are unique.

**Refresh the list of existing values (optional):**
```bash
python scripts/list_field_values.py
```
*   If you added or changed specimens, this rewrites `resources/import_templates/README.md`, the values already used for each component's specimen fields. The list is a snapshot that nothing checks, so this step is optional; if the file changed, commit it with your data.

#### 4. Submit a Pull Request
Commit your changes and open a Pull Request (PR) to the `main` branch. 

**In your PR description, please include:**
*   A summary of what data you are adding, or what data was modified and why
*   The specific records or fields that changed, if any and the rationale for the change (e.g., "Corrected spelling to match FEMA P-58 terminology").
*   The source of the data (citations, reports) or any citations or references that support the changes made.
*   Any context notes that would help the reviewer.

#### What Happens Next? (The Review Process)
A project maintainer will review your PR. They will check the "JSON Diff" to see exactly what data is entering the system or what data changed and ensure the automated tests pass. Once approved and merged, your data is effectively "published" and will be live on the next deployment!


### Changing an identifier
Labels and citations are identities. Every child file stores its parent's derived id (an observation's `test` is e.g. `Smith-2020|S1|a`), and a fragility model's id embeds its `reference_id`. So **never hand-edit a `label`, a `reference_label` or a citation (`csl_data`) in the JSON**: the children would still name the old id and fail at `ingest`. Use `rename_identity` instead. In one transaction it saves the record and rewrites every descendant's foreign keys and derived ids, then it exports `resources/data/`.

1. **Build a fresh database from the current JSON first** (`rm db.sqlite3 && python manage.py migrate && python manage.py ingest`; in Windows PowerShell 5.1, run them as separate lines and delete with `Remove-Item db.sqlite3`). The command exports the database over the JSON, so it refuses to run unless an export already matches `resources/data/` byte for byte.
2. **Run the command.** Quote ids that contain `|`:
```bash
python manage.py rename_identity facility    UCSD_Lab --label UCSD_LHPOST
python manage.py rename_identity facility    UCSD_lab2 --merge_into UCSD_LHPOST [--force]
python manage.py rename_identity program     Smith-2020 --label Smith_Walls   # --label '' clears it
python manage.py rename_identity specimen    "Smith-2020|S1" --label S1a
python manage.py rename_identity test        "Smith-2020|S1|a" --label b
python manage.py rename_identity observation "Smith-2020|S1|a|01" --label 02
python manage.py rename_identity reference   Smith-2020 [--reference_label Smith_Walls] [--csl_json corrected.json]
```
   `--data_dir` points it at another data directory (default `resources/data/`).
3. **Regenerate the fixture, run the checks, and commit.** The command prints the fixture commands (see [Validate Locally](#3-validate-locally-recommended)) but doesn't run them, since they need a fresh build: do it once per batch of renames, run the test suite, and commit the data and the fixture together.

**What follows a rename:**
*   a **reference**: its programs (an unlabelled program's id *is* the reference id, so it changes with everything under it; a labelled program keeps its id), specimens that override their program's reference, and its fragility models with their curves and both bridge files;
*   a **facility**: its specimens;
*   a **program**, **specimen**, **test** or **observation**: everything below it, down to the observation–fragility links.

**Rules and notes:**
*   A new id that already exists, even in a different case, is refused and nothing is written. Ids are unique regardless of case, so a program label can't take a reference id either. A **case-only rename** of the record itself (`s1` → `S1`) is allowed, and its children are rewritten to match.
*   A rename that changes nothing writes nothing. A failure part-way rolls everything back.
*   `--csl_json` replaces the citation with the one CSL-JSON object in the file. It is validated as `ingest` validates it, and any `id` in it is dropped. `--reference_label` and `--csl_json` can be combined.
*   `--merge_into` (facilities only) repoints the facility's specimens to the target and deletes it. It refuses if the facility has a non-blank `name`, `location` or `notes` that differs from the target's; `--force` discards them, and the command prints what it discards.
*   **Renaming an observation changes its display order**, since observations are shown in label order.
*   **A rename on one branch and new records on another can merge without a git conflict**, leaving records that name the old id. CI reports them as missing parents. Merge `main` into your branch before renaming, and rebuild the database after merging.
*   Old ids don't follow a rename: `resources/archive/observation_id_map.json` (old `exp…` ids, as of the observation split) and deep links published with an old id still name it.

### How to Modify the Database Structure

**For Developers:** If you need to change the database schema (e.g., adding a new field like `data_source_type`, renaming a column, or creating a new table), you must follow a strict "Round-Trip" protocol. This ensures that the mapping between our JSON source of truth and the runtime database remains perfectly synced.

> **Never hand-edit `resources/data/*.json` to carry out a schema change — change the model and regenerate them.** Those files are the canonical source of the *data*, but their on-disk form is **generated output**: `export_data` writes them with `json.dump(..., indent=4, sort_keys=True)`, so keys are stored in alphabetical order. Editing a key in place leaves the file parsing correctly and passing the round-trip tests while sitting in the wrong sort position. Nothing fails, and the drift stays invisible until the next contributor runs `export_data` and gets thousands of lines of unexplained reordering mixed into their own diff. Change `models.py`, migrate a populated database, and let `export_data` rewrite the files. `CanonicalJsonFormatTests` in `ned_app/tests/test_data_integrity.py` enforces this by comparing the committed bytes against a canonical re-dump.

#### Step 1: Prepare Your Workspace
Start with a fresh local database populated with the current canonical data. **Keep a copy of this database** — you will need it later to apply your new migrations.
```bash
rm -f db.sqlite3
python manage.py migrate
python manage.py ingest
cp db.sqlite3 db_before.sqlite3
```
On Windows, `rm db.sqlite3` fails while the Streamlit UI has the file open: stop the UI first, here and in Step 5.

#### Step 2: Implement Schema Change & Data Migration
Modify `models.py` and create your migrations.
*   **Critical:** If your schema change affects existing data (e.g., adding a required field), your migration file must also include the logic to migrate the existing data.
*   *Example:* Use `RunPython` operations or default values in the migration to ensure all 2000+ existing rows remain valid.
```bash
python manage.py makemigrations
```

#### Step 3: Update the Pipelines
Update the remaining code to match the **new** schema:
*   **`serializer.py`:** Update serializer fields and classes to reflect the new model structure.
*   **`ingest` command:** Update the logic to map JSON keys to your new DB fields.
*   **`export_data` command:** Update the logic to serialize your new DB fields back to JSON.
*   **`admin.py`:** Register any new models and update existing admin classes as needed.
*   *Constraint:* The loop `Export(Ingest(Source))` must be idempotent (lossless).
*   **The field-list test**, `test_export_keys_match_serializer_fields` in `ned_app/tests/management/test_export_data_command.py`, fails when a file's exported keys differ from its serializer's fields, so a field added to one but not the other is caught.

For the hierarchy models (`Facility`, `Program`, `Specimen`, `Test`, `Observation`), also update:
*   **`import_observation`:** the CSV column maps at the top of `ned_app/management/commands/import_observation.py`, and the template `resources/import_templates/observation_template.csv` with them.
*   **`rename_identity`:** its relation table (`CHILDREN` in `ned_app/management/commands/rename_identity.py`), for a new foreign key onto a derived id.
*   **`ned_app/json_guards.py`:** the derived-id rules and parent checks run over the JSON.
*   **`ui/sql/observation_flat.sql`:** the flat view the browser UI reads observations through.

#### Step 4: Apply Migrations to the Saved Database
Restore the database you saved in Step 1 and apply your new migrations to it. This transforms the data **through the migration**, ensuring correctness without relying on the updated serializers (which expect the new schema).
```bash
cp db_before.sqlite3 db.sqlite3
python manage.py migrate
```

> **Do not rebuild the database with `ingest` at this point.** `ingest` would read `resources/data/*.json`, which still uses the *old* schema, and it rejects every record with a key the serializers no longer have. Don't get around that by deleting the key from the JSON: a field that is `blank=True` is not required, so `ingest` would then report **0 failures** with every value of the field gone, and Step 5 would export the emptied column over your source data. Migrating the populated database you saved in Step 1 is what carries the values across.

#### Step 5: Export Updated Canonical Data
Export the migrated database to generate the updated canonical JSON files, then regenerate the fixture from a **fresh** build of those files, not from the migrated database:
```bash
python manage.py export_data --output_dir resources/data/
rm db.sqlite3 && python manage.py migrate && python manage.py ingest
PYTHONUTF8=1 python manage.py dumpdata ned_app --indent 2 --output ned_app/fixtures/initial_data.json
```
These are the same fixture commands that `import_observation` and `rename_identity` print. A fresh build keeps the fixture's keys and order stable, so its diff shows only real changes. Windows PowerShell 5.1 has no `&&`, so there run the rebuild as separate lines (`Remove-Item db.sqlite3`, `python manage.py migrate`, `python manage.py ingest`) and set `$env:PYTHONUTF8 = "1"` before `dumpdata` (see [Validate Locally](#3-validate-locally-recommended)).

#### Step 6: Verification (The "Round-Trip" Protocol)
Run these tests to prove that data flows safely in both directions:
```bash
python manage.py test ned_app.tests.test_data_integrity.DataIntegrityTests.test_db_round_trip
python manage.py test ned_app.tests.test_data_integrity.DataIntegrityTests.test_json_to_db_to_json_round_trip_is_lossless
```

#### Step 7: Update and Run Unit Tests
Review and update existing unit tests to match the new schema, and add tests for any new models, serializers, or commands. The UI tests ingest their own records, so update `ui/tests/data/` too if you renamed, removed or required a field. Ensure both test suites pass:
```bash
python manage.py test ned_app.tests
python -m pytest ui/tests -q
```

#### Step 8: Finalize and Commit
If your change affects the user-facing data structure, update `README.md`, the data dictionary (`ui/assets/data_dictionary.md`), the examples in `resources/example_data/` and the CSV templates in `resources/import_templates/`. If the specimen data changed, rerun `python scripts/list_field_values.py` to refresh `resources/import_templates/README.md`. Commit all changed files (models, migrations, updated JSONs, scripts, and fixtures, but not `db_before.sqlite3`) and open your PR.

### Launch the Django Admin
To launch and take advantage of the administrative interface, run the web server:
```
python manage.py runserver
```
Then, in a browser, launch the URL: http://localhost:8000/admin/


>Note, you may need to set up your own admin username and password by running the following command*
```
python manage.py createsuperuser
```

## Architecture Overview

NED implements a **"Git-as-Source"** data pipeline where JSON files serve as the single source of truth for all database content. This architecture ensures data integrity, version control, and reproducibility.

### Key Components

**1. Canonical Data Source (`resources/data/`)**
- All authoritative data lives in JSON files within the `resources/data/` directory
- These files are version-controlled and serve as the definitive source of truth
- Changes to the database must be preserved eventually by updating these JSON files

**2. Database as Build Artifact (`db.sqlite3`)**
- The SQLite database file is a disposable build artifact, not tracked in version control
- It is generated from the JSON source files and can be rebuilt at any time
- Think of it like compiled code: it's derived from the source (JSON) and can be regenerated

**3. Ingestion Pipeline (`python manage.py ingest`)**
- Reads JSON files from `resources/data/`
- Validates data against defined schemas
- Populates the SQLite database using Django models and serializers
- Implements idempotent operations (can be run multiple times safely)
- This command must be run after `migrate` to build a working local database

**4. Export Pipeline (`python manage.py export_data`)**
- Reads data from the database
- Serializes models back to JSON format
- Writes canonical JSON files to `resources/data/`
- Used to regenerate the canonical JSON from the database — e.g. after a schema migration (see the Round-Trip protocol) or a scripted data fix

### Data Flow

```
JSON Files (resources/data/) 
    ↓ [python manage.py ingest]
SQLite Database (db.sqlite3)
    ↓ [python manage.py export_data]
JSON Files (resources/data/)
```

This bidirectional pipeline maintains JSON as the canonical source: the database is rebuilt from JSON via `ingest`, and regenerated back to JSON via `export_data` after a migration or scripted change.


### Code quality assurance
We use automated checks at every commit to maintain a high-quality codebase. Our continuous integration (CI) pipeline runs four types of tests that must all pass before code can be merged. Please ensure all of the following tests pass before committing new code.

#### 1. Code Linting with Ruff
Ruff checks your Python code for style issues, potential bugs, and code quality problems. It enforces consistent coding standards across the project.

**To run locally:**
```bash
uv run ruff check
```

**To fix auto-fixable issues:**
```bash
uv run ruff check --fix
```

**Common issues and fixes:**
- **Unused imports**: Remove any imports that aren't used in your code
- **Unused variables**: Remove variables that are assigned but never used
- **Line too long**: Break long lines to stay under 85 characters
- **Missing docstrings**: Add Google-style docstrings to functions and classes

**Configuration**: Ruff settings are defined in `pyproject.toml`.

#### 2. Code Formatting with Ruff
Ruff format ensures consistent code formatting across the entire codebase. It automatically formats your Python code to match the project's style guidelines.

**To check formatting without making changes:**
```bash
uv run ruff format --check
```

**To automatically format your code:**
```bash
uv run ruff format
```

**Key formatting rules:**
- **Single quotes**: Use single quotes for strings (e.g., `'hello'` not `"hello"`)
- **Line length**: Maximum 85 characters per line
- **Indentation**: 4 spaces (no tabs)
- **Import sorting**: Imports are automatically organized

#### 3. Spell Checking with Codespell
Codespell catches spelling mistakes in text files, comments, and docstrings. This helps maintain professional documentation and code comments.

**To run locally:**
```bash
uv run codespell .
```

**Handling false positives:**
- Add words to `ignore_words.txt` if they generate false positives
- Skip entire files by adding them to the `skip` list in `pyproject.toml`
- Common technical terms and abbreviations are already in the ignore list

**What it checks:**
- Python code comments and docstrings
- Markdown files (like this README)
- Configuration files
- Excludes: the resources/ directory

#### 4. Unit Tests with Django Test Suite
The project includes comprehensive unit tests that verify the functionality of models, serializers, and data processing components. All tests must pass to ensure your changes don't break existing functionality.

**To run all tests:**
```bash
uv run python manage.py test ned_app.tests
```

**To run specific test files:**
```bash
python manage.py test ned_app.tests.test_models
python manage.py test ned_app.tests.serialization.test_serializers
python manage.py test ned_app.tests.test_data_integrity
```

**To run a specific test method:**
```bash
python manage.py test ned_app.tests.test_models.ReferenceModelTest.test_save_populates_title_from_csl_data
```

**Understanding test output:**
- **OK**: All tests passed
- **FAIL**: A test failed - check the error message for details
- **ERROR**: A test couldn't run due to an error in the test setup

**Common test failure causes:**
- **Database issues**: Make sure you haven't changed model fields without creating migrations
- **Missing test data**: Ensure test fixtures and sample data are properly set up
- **Import errors**: Run `uv sync` to make sure your environment has every dependency from the lock

**Test coverage**: The test suite covers models, serializers, and data processing. When adding new features, consider adding corresponding tests.

**Data Integrity Tests**: The test suite includes critical end-to-end validation tests that ensure the integrity of the Git-as-Source data pipeline:
- `test_db_round_trip`: Validates that data can be exported from the database and re-ingested without loss
- `test_json_to_db_to_json_round_trip_is_lossless`: Ensures complete round-trip fidelity between JSON source files and the database

These tests are essential for maintaining data quality and ensuring that the `ingest` and `export_data` commands work correctly together.

#### 5. UI Tests with Pytest
The Streamlit front end (`ui/`) has its own test suite in `ui/tests/`, separate from the Django `ned_app.tests` suite above. It covers `ui/`'s pure helper functions and its SQLite query layer (`db.py`) against a small test database that `migrate` and `ingest` build from the records in `ui/tests/data/` — no real `db.sqlite3` required to run it. See [ui/README.md](ui/README.md#testing) for what it covers and its known gaps.

**To run locally (from the repository root):**
```bash
uv run python -m pytest ui/tests -q
```

#### Running All Quality Checks Locally
To run all quality checks that the continuous integration (CI) pipeline will run, use these commands in sequence:

```bash
# 1. Check code formatting
uv run ruff format --check

# 2. Run linting
uv run ruff check

# 3. Check spelling
uv run codespell .

# 4. Run unit tests
uv run python manage.py test ned_app.tests

# 5. Run UI tests
uv run python -m pytest ui/tests -q
```


---

This repository is principally developed and maintained by:

1. Dustin Cook, Research Structural Engineer
   - Engineering Laboratory, Materials and Structural Systems Division, Earthquake Engineering Group
   - @dustin-cook
   - dustin.cook@nist.gov

Please reach out with questions and comments.

## Disclaimer:
Certain equipment, instruments, software, or materials are identified here in order to specify the data/code adequately.  Such identification is not intended to imply recommendation or endorsement of any product or service by NIST, nor is it intended to imply that the materials or equipment identified are necessarily the best available for the purpose.

NIST-developed software is provided by NIST as a public service. You may use, copy, and distribute copies of the software in any medium, provided that you keep intact this entire notice. You may improve, modify, and create derivative works of the software or any portion of the software, and you may copy and distribute such modifications or works. Modified works should carry a notice stating that you changed the software and should note the date and nature of any such change. Please explicitly acknowledge the National Institute of Standards and Technology as the source of the software.

NIST-developed software is expressly provided "AS IS." NIST MAKES NO WARRANTY OF ANY KIND, EXPRESS, IMPLIED, IN FACT, OR ARISING BY OPERATION OF LAW, INCLUDING, WITHOUT LIMITATION, THE IMPLIED WARRANTY OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE, NON-INFRINGEMENT, AND DATA ACCURACY. NIST NEITHER REPRESENTS NOR WARRANTS THAT THE OPERATION OF THE SOFTWARE WILL BE UNINTERRUPTED OR ERROR-FREE, OR THAT ANY DEFECTS WILL BE CORRECTED. NIST DOES NOT WARRANT OR MAKE ANY REPRESENTATIONS REGARDING THE USE OF THE SOFTWARE OR THE RESULTS THEREOF, INCLUDING BUT NOT LIMITED TO THE CORRECTNESS, ACCURACY, RELIABILITY, OR USEFULNESS OF THE SOFTWARE.

You are solely responsible for determining the appropriateness of using and distributing the software and you assume all risks associated with its use, including but not limited to the risks and costs of program errors, compliance with applicable laws, damage to or loss of data, programs or equipment, and the unavailability or interruption of operation. This software is not intended to be used in any situation where a failure could cause risk of injury or damage to property. The software developed by NIST employees is not subject to copyright protection within the United States.
