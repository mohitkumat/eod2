# Development

## Tests (unittest)

Run the tests from inside `tests/`, because `tests/context.py` adds `src/` to `sys.path`. Most tests also need the `eod2_data` submodule.

```bash
cd tests
python -m unittest                                   # all tests
python -m unittest test_defs                         # one module
python -m unittest test_defs.SomeTestCase.test_name  # one test
python -m unittest -v                                # verbose
```

## Lint and format (Ruff)

```bash
ruff check src tests          # lint
ruff check src tests --fix    # lint and apply automatic fixes
ruff format src tests         # format
```

The target is Python 3.8, except `chart.py` and `renderer/**`, which target Python 3.10.

## Version bumps

- `Config.VERSION` in `src/defs/config.py` sets the release version.
- If the data format changes, update `Config.EXPECTED_DATA_VERSION` and the `eod2_data` submodule together.
