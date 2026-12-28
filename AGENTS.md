# AGENTS.md

## Project

SDN/CNANM SRv6 laboratory — an ipmininet (Mininet extension) emulation with
an OSPFv3/FRR underlay and SRv6 as the data plane. A single entrypoint,
`src/net_topology_yaml.py`, builds the lab from a declarative YAML file
(default: `topologies/srv6_lab1.yaml`). There is no CI, no build step, no
unit-test suite, no smoke driver, and no runtime SDN controller.

The repository is organized around the guided lab session
(`lab_session/SRv6_Lab.tex` / `lab_session/SRv6_Lab.pdf`):

- `topologies/srv6_lab1.yaml` — the starting practice topology and the default
  for `make run` / `make check`. It defines `h1 - r1 - r2 - r3` and
  `r5 - h2` with no policies; the exercises add routers, links, SRv6 SIDs and
  policies step by step.
- `topologies/srv6_lab2.yaml` — the Exercise 5 topology with hosts `h1`/`h2`,
  routers `sr1`, `r2`, `sr3`, `r4`, `r5`, `r6`, `sr7`, `r8`, `r9`, `sr10` and
  an empty `policies: []` list to be filled in. `sr1` owns
  `2001:db8:1::10` (`end.dx6` → h1), `sr10` owns `2001:db8:10::10`
  (`end.dx6` → h2), and `sr3`/`sr7` own transit `end` SIDs.
- The former `topologies/srv6.yaml`, `srv6_big.yaml`, `srv6_lab.yaml` and the
  `policies/` directory have been removed.

Every router runs FRR `zebra` + `ospf6d` through `YamlRouterConfig` (our
`RouterConfig` subclass, because `BasicRouterConfig` cannot switch OSPFv3 off)
and learns the whole topology. The lab is IPv6-only: `use_v4` defaults to
false, so there is no `ospfd`/OSPFv2 and no IPv4 addressing.

`src/net_topology_yaml.py` parses/validates a YAML file into frozen dataclasses
(`Topology`, `Router`, `Host`, `Link`, `Policy`, `Sid`) via `yaml.safe_load`,
then `YamlSRv6Topo` feeds them to ipmininet (`addRouter(lo_addresses=...,
config=YamlRouterConfig)`, `LocalSIDTable` plus the per-behaviour endpoint
functions `SRv6EndFunction`, `SRv6EndXFunction`, `SRv6EndDX6Function`). Local
SIDs carry a `behavior` (`end.dx6` default, `end` for a transit waypoint,
`end.x` for a cross-connect) and must fall inside the router's loopback
locator. The YAML schema is documented in the module docstring; the YAML is
the source of truth, and adding nodes/links/SIDs/policies should not require
touching Python. `--check` parses and validates without root.

### Policies are static

Topology and policies are changed by editing a YAML file (or passing another
one) and restarting the topology script (`make run` / `make run
ARGS=<topology>`); there are no runtime updates and no controller process.

- `policies` entries are `{node, to, via, mode?, cost?}`. `node` is the
  ingress router, `to` a destination node, `via` a non-empty list of waypoint
  router names (each with exactly one `end` SID) or IPv6 SID literals defined
  in the topology, `mode` is `encap` (default) or `inline`, and `cost` is the
  route metric. Explicit `through` lists are rejected.
- During `post_build()` the entrypoint enables SRH parsing on every node
  (`enable_srv6()`), installs local SIDs, resolves each policy into a
  forwarding-order segment list (`via` SIDs followed by the destination's
  terminal SID — normally an `end.dx6` toward the destination, or the
  destination router's `end` SID, appended unless already last), and installs
  each one with ipmininet's `SRv6Encap` (ipmininet runs the corresponding
  `ip -6 route ... encap seg6` command).
- `post_build()` runs during `IPNet` construction; `main()` then calls
  `net.start()`, opens `IPCLI(net)`, and stops the network in a `finally`
  block.

`scripts/srvtrace.py` is a helper loaded from the Mininet CLI
(`py exec(open('scripts/srvtrace.py').read())`, then `trace('h1','h2')`) that
walks the forwarding/segment path in a live lab.

## Commands

All tooling runs from a project-local Python venv (`.venv`, created by
`scripts/setup.sh` / `pip install -r requirements-dev.txt`):

```sh
./scripts/setup.sh        # one-time bootstrap: OS packages, .venv, sudoers rule
make check                # parse/validate topologies/srv6_lab1.yaml (no root, no network)
make check ARGS=topologies/srv6_lab2.yaml   # validate another topology file
make run                  # start the lab (passwordless sudo; Mininet CLI)
make run ARGS="topologies/srv6_lab2.yaml"   # start another topology
make clean                # remove Mininet leftovers after a crash/Ctrl-C (sudo; mn -c + ipmininet daemon kills)
make doctor               # preflight: venv imports, mn/mnexec, FRR, seg6, frrvty
make deps                 # reinstall requirements-dev.txt into .venv
```

`make check` validates exactly one file — the default `topologies/srv6_lab1.yaml`
— unless a path is passed via `ARGS` (or directly with
`.venv/bin/python src/net_topology_yaml.py --check <file>`). `scripts/doctor.sh`
checks `topologies/srv6_lab1.yaml`.

See `docs/ubuntu-22.04-vm-setup.md` (recipe), `docs/ubuntu-22.04-vm-setup-notes.md`
(deviations observed on this host) and `docs/ubuntu2204-vm-operations.md`
(day-to-day VM operations) for VM setup. `scripts/testbed-creation.sh` stages
the minimal runtime set on the host, copies it into the `ubuntu2204` VM and
runs `make setup` / `make doctor` inside the guest. Verify locally with
`make check` (and `make doctor` for the machine).

`docs/RUNBOOK.md` does not exist right now: the previous version was removed
and a new one will be written later. Do not recreate it, and do not treat the
removed content as current, unless explicitly asked; until the new file
exists, this file (`AGENTS.md`) is the source of developer guidance.

IPv4 is intentionally absent: `use_v4` defaults to false in the YAML schema and
is passed to both routers and hosts, so `YamlRouterConfig` registers only
OSPFv6 (zebra comes in as its dependency). Setting `use_v4: true` on a node
restores OSPFv2/IPv4 for that node.

## Dependencies (pip + venv)

- `.venv` is the **only** Python environment. The project previously used a
  Pixi/Conda environment; `pixi.toml`/`pixi.lock` have been removed, and all
  configs, scripts, docs and Makefile targets point at `.venv`. Do not
  reintroduce a second environment.
- `requirements.txt` is the runtime set: `ipmininet`, `mininet` and `PyYAML`
  only. `requirements-dev.txt` adds pyright and the OpenCode MCP server
  tooling (`-r requirements.txt` pulls the runtime set in). There is no pytest
  dependency because the repository has no test suite; do not reintroduce
  `tests/` or `make test`.
- Use the venv, not system `pip3`: Ubuntu 23.04+ enforces PEP 668 (externally
  managed environment) and a root-owned system install of `ipmininet` would
  shadow the distro `mininet`. Create `.venv` as your user, never root.
- `mininet` comes from PyPI (explicit: ipmininet's setup.py does not declare it).
- `pyyaml` is declared explicitly for `src/net_topology_yaml.py` (a copy was
  already present transitively; the entrypoint should not depend on that). It
  has no `py.typed`, so a minimal stub lives in `typings/yaml/__init__.pyi`.
- `pyright[nodejs]` bundles Node (`nodejs-wheel-binaries`) so no system nodejs
  is needed; Ubuntu 22.04 ships nodejs 12, which is too old.
- `ipmininet` is **not installed from PyPI**. PyPI only has 1.0, whose sdist
  fails to build with modern setuptools (`setup.py` imports `pkg_resources`) and
  pins `mininet==2.3.0`, which does not exist on PyPI. A locally patched wheel
  built from [cnp3/ipmininet](https://github.com/cnp3/ipmininet) master (v1.1)
  lives in `vendor/` and is referenced by path from `requirements.txt`
  (`ipmininet @ file:./vendor/...`; pip resolves it relative to the
  requirements file). `vendor/` is tracked by git — do not gitignore it, and
  do not delete the wheel.
- To rebuild the wheel: take the upstream source, replace `setup.py` with a
  minimal one (drop `pkg_resources`, the mininet pin, `setup_requires`, and the
  `install`/`develop` cmdclass hooks that write to `/opt`; keep
  `install_requires = ["setuptools", "mako>=1.1,<1.2"]` and
  `include_package_data=True`), then `python -m build --wheel` and put the
  wheel in `vendor/`.

## Type checking (source of truth: `pyrightconfig.json`)

- Strict mode is enforced by both `pyrightconfig.json` and
  `.vscode/settings.json` (Pylance). Keep them in sync.
- pyright does **not** auto-detect `.venv`: `pyrightconfig.json` sets
  `venvPath`/`venv` explicitly. Without that, pyright analyses against the
  system interpreter and reports bogus `reportMissingImports` for
  `jons_mcp_pyright`.
- `ipmininet` ships no stubs. Hand-written stubs live in `typings/`
  (`ipmininet/`, subpackages included, plus `mako/` and `yaml/` — neither ships
  `py.typed`) and are wired in via `stubPath`. Never delete them; when you use
  an ipmininet API not yet covered, add it to the matching stub file instead of
  adding type ignores.
- The ipmininet stubs cover `enable_srv6`, `SRv6Encap`, the SID endpoint
  functions, `IPNet.routers`/`hosts`, and `RouterConfig.daemons`.
- `reportMissingModuleSource` is set to `none` (ipmininet/mininet source is
  present but untyped in places).
- `.vscode/settings.json` also sets `python.analysis.stubPath: "typings"` and
  `python.defaultInterpreterPath` — required for Pylance.

## Runtime gotchas

- Running a topology needs root: `make run` runs
  `sudo <repo>/.venv/bin/python <repo>/src/net_topology_yaml.py` (absolute
  paths, no `-E`: a matching `NOPASSWD` line in `/etc/sudoers.d/net_topology`
  lets it run passwordless; `-E` would require a `SETENV` sudoers tag). The rule
  must be a single command line (`python` *and* the script) and it matches the
  exact argv, so any extra argument needs a password:
  `make run ARGS="topologies/srv6_lab2.yaml"` selects another topology but
  prompts on a host whose rule covers only the argument-free command and
  `topologies/srv6_lab1.yaml`. `make check` never needs root
  (`make check ARGS=<topology>` validates another file). `scripts/setup.sh`
  generates the rule for the current checkout.
- FRR must be installed system-wide (`apt-get install frr` / `dnf install frr`).
  The daemons live in `/usr/lib/frr` on Debian/Ubuntu and `/usr/libexec/frr` on
  Fedora/RHEL, neither of which is on PATH; the entrypoint probes both (plus
  `/usr/local/lib/frr`) and prepends the one that contains
  `zebra`/`ospfd`/`ospf6d` — ipmininet does
  `require_cmd("zebra"/"ospfd"/"ospf6d")` on PATH and fails at `net.start()`
  otherwise. Run `sudo systemctl disable --now frr` if the system FRR service
  is running (the topology starts its own instances).
- One-time host setup: `sudo usermod -aG frrvty root`. ipmininet validates
  daemon configs with `-Cf ... -u root` and FRR aborts with
  `user(root) is not part of vty group specified(frrvty)` when root is not in
  that group (Debian/Ubuntu's `frr.postinst` only adds the `frr` user; Fedora's
  `frrvty` group only contains `frr`), killing every router at `net.start()`.
- The FRR vty socket directory is `/run/frr` (`/var/run/frr`) on both
  Debian/Ubuntu and Fedora, so ipmininet's private tmpfs mount and its `vtysh`
  commands work unchanged.
- ipmininet's stock `templates/ospf6d.mako` assigns areas with the Quagga-era
  `interface X area Y` line under `router ospf6`, which FRR 10 rejects as
  `Unknown command`: interfaces never join an area, so OSPFv3 forms no
  adjacencies and SRv6 outer packets are unroutable. The repo ships a fixed
  copy in `src/templates/ospf6d.mako` (`ipv6 ospf6 area` inside each interface
  stanza), wired in via `YamlRouterConfig`, which registers OSPFv3 with
  `template_lookup=OSPF6_TEMPLATES` only when the router has `ospf6: true`. A
  router with `ospf6: false` therefore really loses the OSPFv3 daemon instead
  of silently falling back to the stock template. The patched template is valid
  on FRR 8.1 (Ubuntu 22.04), 8.4 (24.04) and 10.x, so no FRR pin is needed.
  Rebase that file if the wheel is ever rebuilt from newer ipmininet.
- iproute2 6.17 colorizes `ip addr` when stdout is a tty, and Mininet shells
  are ptys, which breaks ipmininet's address parser (`AddressValueError: Only
  decimal digits permitted in '\x1b[1;35m127'...`). The entrypoint sets
  `NO_COLOR=1` at import time — do not drop that line (harmless on older
  iproute2).
- The current topologies use no OVS switches, so `openvswitch` is not required
  (older topologies did; `sudo systemctl start openvswitch`).
- SRv6 needs kernel `seg6` support (`net.ipv6.conf.*.seg6_enabled`); Ubuntu has
  `CONFIG_IPV6_SEG6_LWTUNNEL=y` since 18.04. ipmininet sets the sysctls when an
  SRv6 route is installed.
- Interactive: `__main__` drops into `IPCLI(net)` (Mininet's `Mininet` class has
  no `.cli()` method); exit it to stop the network.

## OpenCode

- `opencode.json` starts the pyright LSP and the `pyright` MCP server from
  `.venv/bin/` — both need the venv to exist (`make setup`). Use relative paths
  so the config survives moving the checkout; OpenCode resolves them from the
  workspace root, so a missing `.venv` fails the spawn with
  `NotFound: ChildProcess.spawn (.venv/bin/python …)`.
- A failed local MCP server is **not** retried: the status stays `failed` after
  `.venv` appears. Recover with `/mcps` → reconnect, a real config save, or
  `opencode service restart`. V2 needs no restart for config edits, but reloads
  fire on content changes — editing only the mtime does not trigger one.
- V2 shape: servers live under `mcp.servers.<name>`; `enabled` is not a V2
  field (use `disabled` to keep one configured but disconnected). Do not
  reintroduce `mcp.pyright`.
- The MCP server is launched via `scripts/run_jons_mcp_pyright.py`, a wrapper
  that injects the LSP `workspaceFolders` initialize param missing from
  `jons-mcp-pyright 0.0.2`. Without it pyright registers no workspace (it falls
  back to `rootPath`, never `rootUri`) and ignores `pyrightconfig.json` —
  including `stubPath` — so `src/net_topology_yaml.py` goes from 0 to 16 bogus
  `Stub file not found for "ipmininet.*"` diagnostics while the server still
  shows `connected`. Upstream `master` and the latest PyPI release (0.0.2) both
  still omit the param; the patch monkeypatches `PyrightClient.request`, so
  re-validate it on any version bump and drop it once upstream sends
  `workspaceFolders`.
