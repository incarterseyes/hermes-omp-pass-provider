HERMES_HOME ?= $(HOME)/.hermes
PLUGIN_DIR := $(HERMES_HOME)/plugins/model-providers/omp-pass

.PHONY: install
install:
	@test -n "$(HERMES_HOME)" || { echo "HERMES_HOME is empty" >&2; exit 1; }
	mkdir -p "$(PLUGIN_DIR)"
	cp __init__.py plugin.yaml "$(PLUGIN_DIR)/"
