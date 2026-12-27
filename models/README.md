# bdtwin-models

Pure-Python scientific package. No dependency on the API or frontend.

Phase 1 contents:

- `bdtwin_models.units` — explicit unit registry and dimension-checked conversions.
- `bdtwin_models.model_card` — the model card contract every model must satisfy
  (see [docs/MODEL_CARDS.md](../docs/MODEL_CARDS.md)).

```bash
uv sync && uv run pytest && uv run ruff check . && uv run mypy bdtwin_models tests
```
