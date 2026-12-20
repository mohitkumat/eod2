# Setup

## Install dependencies

```bash
pip install -r requirements.txt
```

`chart.py` and `renderer/` need Python 3.10 or later. The other scripts run on Python 3.8 or later.

## Get the data (`src/eod2_data`)

The data lives in a separate git submodule (`BennyThadikaran/eod2_data`).

**With git:**

```bash
git submodule update --init
```

**Without git** (for example, if you downloaded the repo as a zip):

```bash
python setup_data.py        # run from the repo root
```

| Parameter | Description |
|-----------|-------------|
| *(none)* | Downloads `eod2_data` as a zip from GitHub and extracts it into `src/eod2_data`. If that folder already holds files, it is first renamed to `eod2_data_backup`. |

## Updating

If `init.py` exits with "eod2_data folder needs an update", the data version doesn't match `Config.EXPECTED_DATA_VERSION`. Pull the repo and update the submodule:

```bash
git pull
git submodule update --init
```

Without git, run `python setup_data.py` again.
