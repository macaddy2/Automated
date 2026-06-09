# Automated — convenience targets.
# `make test` is what loops/autonomous-coder.yaml verifies against, so the framework can be
# pointed at its own test suite as a first real errand.

.PHONY: test lint install dryrun

test:
	python -m unittest discover -s tests -t .

install:
	python -m pip install -e .

# Light syntax check stands in for a linter (none configured yet).
lint:
	python -m compileall -q automated tests

dryrun:
	@for f in loops/*.yaml; do python -m automated.cli dry-run "$$f" >/dev/null && echo "OK  $$f"; done
