# Historical mode tests

These fixtures describe retired application mode selectors and the old proposal flow. They are retained for audit and are not collected by the current test suite. Run only against the matching historical source. The current suite still verifies graph validation, session fencing, and acknowledgment with the one Gemma-first route; raw legacy grammar tests are internal interpreter tests.

An adapted contract-only subset can be run against the offline archival plugins with `.venv/bin/python -m unittest discover -s tests/historical`. That subset does not exercise the old app selectors, launch a model, or count toward current app acceptance. The current fake-worker transport suite separately verifies timeout, malformed reply, process failure, cancellation, and request correlation against the sole Gemma wire.
