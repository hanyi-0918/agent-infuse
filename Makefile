PYTHON ?= python3

.PHONY: test lint

test:
	$(PYTHON) -m pytest -q

lint:
	find . \( -name .git -o -name .venv \) -prune -o -type f -name '*.sh' -exec sh -c 'for file do sh -n "$$file" || exit 1; done' sh {} +
	@if command -v plutil >/dev/null 2>&1; then plutil -lint launchd/*.plist; fi
	find . \( -name .git -o -name .venv \) -prune -o -type f -name '*.py' -exec $(PYTHON) -m py_compile {} +
