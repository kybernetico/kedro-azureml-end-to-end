# claims-frequency

An end-to-end MLOps tutorial project built with Kedro. It predicts motor insurance
claim frequency, from raw data to a monitored model on Azure ML.

## Tutorial

This project is the example of a five-part tutorial series:

1. Part 1: link follows at publication
2. Part 2: link follows at publication
3. Part 3: link follows at publication
4. Part 4: link follows at publication
5. Part 5: link follows at publication

## Quick start

Requires [uv](https://docs.astral.sh/uv/). The project pins Python 3.12.

```bash
uv sync
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
```

## Data

The data comes from OpenML. Dataset ids will be listed here once the data
pipeline is in place. The datasets are released under CC0.

Citation: C. Dutang and A. Charpentier (2018), CASdatasets.

## Licence

MIT. See [LICENSE](LICENSE).
