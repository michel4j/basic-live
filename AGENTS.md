# Agent Instructions

## Agent skills

### Issue tracker

GitHub Issues via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Canonical 5-role triage vocabulary. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout (`CONTEXT.md` and `docs/adr/` at repo root). See `docs/agents/domain.md`.


## Environment Setup and Execution

* **Activation:** Run `source .venv/bin/activate` within the project directory to activate the environment.
* **Dependency Installation:** Run `uv sync --all-extras` to set up or sync the environment.
* **Preferred Invocation:** Always run commands prefixing them with `uv run` (e.g., `uv run pytest`, `uv run python main.py`).
* **Do Not Use:** Avoid `uv shell` because non-interactive agents cannot properly manage subshell sessions.
* **Environment Path Inspection:** Use `uv python find` if an absolute path to the virtual environment python interpreter is required.

## Commands
- Run the full test suite: `uv run python manage.py test`
- Run tests for a specific app: `uv run python manage.py test basiclive.core.lims`
- Run a specific test file: `uv run python manage.py test basiclive.core.lims.tests.test_conf`
- Run a specific test case: `uv run python manage.py test basiclive.core.lims.tests.test_conf.LimsConfTests`