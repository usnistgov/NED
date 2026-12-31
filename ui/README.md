# Nonstructural Element Database (NED)

An interactive data explorer for seismic fragility and consequence modeling of nonstructural building components. NED provides curated experimental data, fragility models, and research references to support loss estimation frameworks like FEMA P-58.

![Streamlit](https://img.shields.io/badge/Streamlit-1.58-red)
![Python](https://img.shields.io/badge/Python-3.11+-blue)

## What's in the database

| Data type | Count | Description |
|---|---|---|
| Components | 71 | Nonstructural building component types classified by NISTIR taxonomy |
| Specimens | 900+ | Tested installations of a component, each with one or more tests |
| Observations | 2,400+ | Individual experimental test observations with damage state classifications |
| Fragility Models | 511 | Lognormal fragility models with curve parameters (median, beta) per damage state |
| Fragility Curves | 1,008 | Individual damage-state curves within fragility models |
| References | 63 | Research publications and studies |

## Running locally

Inside the NED repository, use uv instead: see the root README's [Running the UI locally](https://github.com/usnistgov/NED#running-the-ui-locally).

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

The app opens at `http://localhost:8501`. The SQLite database (`backend/db.sqlite3`) is bundled in the repo — no external database setup is needed.

### Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `DB_PATH` | `backend/db.sqlite3` | Path to the SQLite database file |
| `APP_USERNAME` | `ned` | Login username |
| `APP_PASSWORD` | `ned2026` | Login password |

The app requires a login before any content is visible. The defaults (`ned` / `ned2026`) work out of the box for local development. To use different credentials locally, set the variables before running:

```bash
export APP_USERNAME=myuser
export APP_PASSWORD=mysecretpassword
streamlit run app.py
```

Always override the defaults before deploying to a shared environment. See [DEPLOYMENT.md](deploy/DEPLOYMENT.md) for how to pass these as Cloud Run environment variables.

## App pages

### Component database

The page the app opens on. Pick a component in the list at the top, and its records appear below on the same page. Three buttons choose which records to show: **Specimens**, **Observations** or **Fragility Models**. A button is greyed out when the component has no records of that kind.

A record has more fields than fit across the page, so each table shows a few of them to start with:

- **Sort** by clicking a column's header. Click again for the opposite order, and once more for the original order.
- **Filter** by any field, whether or not it has a column. The active filters are listed above the table, and clicking one removes it. The menu leaves out fields that are the same for every record in the table.
- **Columns** chooses which fields are shown, up to nine at a time. The choice applies to every table of that kind, so it stays when you pick another component. The menu leaves out fields that are blank for every record in the table.

The CSV download has every field of the rows that the filters leave. For fragility models, it has one row per damage state.

The tables on the Fragility Model Detail and Experiment Detail pages can be sorted, filtered and given other columns in the same way.

Components follow a four-level NISTIR taxonomy:

**Major Group → Group → Element → Subelement**

For example: *Mechanical, Electrical, Plumbing → Fire Protection → Sprinkler Systems → Horizontal Piping*

The list can be filtered by Major Group or Group, or searched by component ID, name, or element classification. It shows how many specimens, observations and fragility models each component has. Components with no records yet are listed too.

### Compare Fragilities

Plots two fragility models together and lists their attributes and damage states side by side.

### Fragility Model Detail

Displays a single fragility model's metadata — material, size class, component description, and reference citation with DOI link — along with all its damage-state curves (median, beta, EDP metric/unit, basis, number of observations).

### Experiment Detail

Shows all metadata for an individual test observation: specimen identifier, test type, loading protocol, EDP value and metric, damage state rank and classification, damage description, and prior damage history. Links back to the source reference.

### Data Dictionary

Renders the human-readable data dictionary (`assets/data_dictionary.md`): a field-by-field description of the main database tables, including definitions, accepted data types, bounds, and the exact values allowed in choice fields.

### About NED

Project overview with aggregate statistics (total specimens, observations and fragility models) and a description of the database architecture.

## Deep linking

Each page has its own URL path, so links can be bookmarked and shared directly:

| URL pattern | Page |
|---|---|
| `/?component=<id>` | A component's records |
| `/?component=<id>&show=<records>` | The same, showing its `specimens`, `observations` or `fragility-models` |
| `/fragility-model?fragility_model=<id>` | Fragility model detail |
| `/experiment?experiment=<id>` | Experiment detail |

Older links still work. A bare-root `?fragility_model=<id>` or `?experiment=<id>` redirects to
the matching page above, and `/component?component=<id>` opens the same page as `/?component=<id>`.

## Testing

`ui/tests/` covers the parts of the UI that don't require a running browser: pure
helper functions (`utils.py`, `auth.py::_load_credentials`, the component-search
synonym expansion in `views/components.py`) and the SQLite query functions in
`db.py`, run against a small test database (no real `db.sqlite3` needed).
`test_navigation.py` adds `AppTest`-based routing smoke tests on top of that —
deep links, the legacy root-URL redirect, and the default page. `AppTest` can't
press the browser's Back button or click the top nav bar, so those still need a
browser-driven check; see the notes at the top of that file.

**Install and run:**

```bash
uv sync
uv run python -m pytest ui/tests -q
```

Run from the NED repository root (not from inside `ui/`), because `ui/tests/conftest.py`
puts `ui/` on `sys.path` itself so the tests can use the same flat imports
(`from db import ...`) that `ui/`'s own modules use. This is also what CI runs
(`ui_test` job in `.github/workflows/ci.yml`).

**The test database** is built once per test session by the real
`manage.py migrate` and `manage.py ingest`, from the records in
`ui/tests/data/`, and each test gets its own copy. Its tables therefore
always match `ned_app/models.py`. To give the tests a new record, add it to those
files in the format of `resources/data/`; an optional field can be left out.
`_template_db_path` in `ui/tests/conftest.py` lists what the records cover.

## Database schema

All data lives in a single SQLite file. The app is strictly read-only.

### Core tables

**ned_app_component** — Central component registry. Each row is a component type classified by the four-level NISTIR taxonomy (`major_group`, `group`, `element`, `subelement`) with a human-readable `name` and formatted `component_id`.

**ned_app_reference** — Research publications. Stores author, title, year, study type, and a `csl_data` column containing full CSL-JSON citation metadata.

**ned_app_observation** — Individual test observations. Each record belongs to one test (`test_id`, with its `label`) and captures the engineering demand parameter (EDP metric, unit, value), damage state class, a free-text damage description, and the `legacy_ds_rank`, `legacy_prior_damage` and `legacy_prior_damage_repaired` columns. The component, reference, specimen, test type and loading protocol now live on `ned_app_specimen` and `ned_app_test`; the app reads the flat row through the TEMP view `ned_app_observation_flat` (`ui/sql/observation_flat.sql`).

**ned_app_fragilitymodel** — Fragility model definitions. Links to a component and reference, with fields for P-58 fragility ID, material, size class, and component description.

**ned_app_fragilitycurve** — Lognormal curve parameters for each damage state within a fragility model: `median`, `beta`, `edp_metric`, `edp_unit`, `basis`, and `num_observations`.

### Bridge tables

- **ned_app_componentfragilitymodelbridge** — Many-to-many link between components and fragility models.
- **ned_app_observationfragilitymodelbridge** — Many-to-many link between experiments and fragility models.

### Taxonomy reference

`backend/nistir_labels.json` maps NISTIR taxonomy codes to human-readable labels across the full four-level hierarchy.

## Project structure

```
├── app.py                      # Entry point: page config, CSS, auth gate, routing
├── auth.py                     # Login form and credential check
├── db.py                       # All SQLite query functions
├── styles.py                   # Global CSS injected at startup
├── utils.py                    # Shared UI helpers (fmt, attr, strip_prefix)
├── views/                      # One module per page
│   ├── home.py
│   ├── components.py
│   ├── fragility_model.py
│   ├── experiment.py
│   └── data_dictionary.py
├── assets/
│   ├── logo.png                # App logo
│   └── data_dictionary.md      # Human-readable schema reference (rendered by data_dictionary.py)
├── backend/                    # Files synced from the backend repo — do not edit here
│   ├── db.sqlite3              # SQLite database
├── .streamlit/
│   └── config.toml             # Streamlit config (light theme)
└── requirements.txt            # Python dependencies
```

## Dependencies

- **streamlit**, the web framework
- **pandas**, for query results and data manipulation
- **numpy**, for numerical operations
- **plotly**, for charts
- **sqlite3**, database access (Python standard library)

Exact versions are pinned in `requirements.txt`, which NED generates from its `uv.lock`.
