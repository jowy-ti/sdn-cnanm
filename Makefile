# Convenience targets for the sdn-cnanm SRv6 lab.
#
#   make setup     one-time bootstrap (OS packages, .venv, sudoers rule)
#   make check     parse/validate a topology (default: topologies/srv6_lab1.yaml;
#                  pass another file with ARGS=<file>)
#   make run       start the lab; ARGS=<topology> picks another YAML file
#   make clean     remove Mininet/FRR leftovers after a crash or Ctrl-C
#   make doctor    preflight checks (FRR, seg6, sudoers, imports)

REPO_ROOT := $(patsubst %/,%,$(dir $(abspath $(lastword $(MAKEFILE_LIST)))))
VENV := $(REPO_ROOT)/.venv
VENV_PYTHON := $(VENV)/bin/python
ENTRYPOINT := $(REPO_ROOT)/src/net_topology_yaml.py

# `clean` deliberately uses exactly this absolute, argument-free command line,
# and so does `run` unless ARGS is set: /etc/sudoers.d/net_topology matches the
# exact argv, so passing ARGS on such a host makes sudo prompt for a password
# (see AGENTS.md).  `check` takes an optional topology via ARGS too and never
# needs root.
.PHONY: help setup deps check run clean doctor

help:
	@sed -n '2,9p' $(MAKEFILE_LIST) | sed 's/^# \{0,1\}//'

setup:
	./scripts/setup.sh

deps:
	$(VENV_PYTHON) -m pip install -r requirements-dev.txt

check:
	$(VENV_PYTHON) $(ENTRYPOINT) --check $(ARGS)

run:
	sudo $(VENV_PYTHON) $(ENTRYPOINT) $(ARGS)

clean:
	sudo $(VENV_PYTHON) -m ipmininet.clean

doctor:
	./scripts/doctor.sh
