# sdn-cnanm

Lab repository for an ipmininet-based SRv6 emulation.

## Quick start

```sh
./scripts/setup.sh    # OS packages, .venv, sudoers rule
make check            # parse/validate topologies/srv6_lab1.yaml
make run              # start the lab, then the Mininet CLI
```

All tooling runs from the project-local `.venv` created by `scripts/setup.sh`.

- **Developer guide**: `AGENTS.md`
- **SRv6 lab session (LaTeX/PDF)**: `lab_session/SRv6_Lab.tex`, `lab_session/SRv6_Lab.pdf`
- **Lab runbook**: pending (the previous version was removed)
- **VM setup**: `docs/ubuntu-22.04-vm-setup.md`, `docs/ubuntu2204-vm-operations.md`
