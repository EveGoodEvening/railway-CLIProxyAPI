IMAGE ?= cliproxyapi-railway:local
PYTHON ?= python3

.PHONY: check build test verify
check:
	$(PYTHON) -m py_compile docker/bootstrap.py tests/test_deployment.py

build:
	docker build --tag "$(IMAGE)" .

test:
	IMAGE="$(IMAGE)" $(PYTHON) tests/test_deployment.py

verify: check
	$(MAKE) build
	$(MAKE) test
