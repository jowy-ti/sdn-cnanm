"""
    mininet> py exec(open('scripts/srvtrace.py').read())
    mininet> py trace('h1', 'h2')
    mininet> py trace('h2', 'h1')
"""

from __future__ import annotations

from typing import Any

# `net` is injected by the Mininet CLI into the namespace where this file is
# exec'd; it does not exist when the file is imported or run as a script.
try:
    net = eval("net")
except NameError:
    raise SystemExit(
        "srvtrace: run this file from the Mininet CLI, not as a script:\n"
        "    mininet> py exec(open('scripts/srvtrace.py').read())"
    ) from None


def _build(net: Any) -> Any:
    import ipaddress
    import re

    def sh(node: str, cmd: str) -> str:
        return str(net[node].cmd(cmd)).strip()

    def route_get(node: str, dst: str) -> str:
        return sh(node, "ip -6 route get %s" % dst)

    def dev(node: str, dst: str) -> str | None:
        match = re.search(r"\bdev\s+(\S+)", route_get(node, dst))
        return match.group(1) if match else None

    def is_local(node: str, dst: str) -> bool:
        out = route_get(node, dst)
        if (
            "seg6local" in out
            or out.startswith("local")
            or " local " in out
            or " unreachable " in out
        ):
            return True
        # Local SIDs are installed in a dedicated table selected by an ip rule.
        # `ip -6 route get <SID>` on the owner only reports `dev ... table N`,
        # without the seg6local keyword, so match the seg6local route directly.
        # Without this, a walk leaving the owner follows the route's device
        # (ipmininet sets it to the node's first interface) back to a neighbor.
        try:
            target = ipaddress.ip_address(dst)
        except ValueError:
            return False
        for line in sh(node, "ip -6 route show table all").splitlines():
            if "seg6local" not in line:
                continue
            fields = line.split()
            if not fields:
                continue
            try:
                prefix = ipaddress.ip_network(fields[0], strict=False)
            except ValueError:
                continue
            if target in prefix:
                return True
        return False

    def segments(node: str, dst: str) -> list[str] | None:
        match = re.search(r"encap seg6[^\[]*\[([^\]]*)\]", route_get(node, dst))
        if match:
            return match.group(1).split()
        # Not every iproute2 build prints the encap attribute on `route get`;
        # fall back to matching the destination against the route table.
        for line in sh(node, "ip -6 route show").splitlines():
            if "encap seg6" not in line:
                continue
            try:
                prefix = ipaddress.ip_network(line.split()[0], strict=False)
                if ipaddress.ip_address(dst) not in prefix:
                    continue
            except ValueError:
                continue
            match = re.search(r"\[([^\]]*)\]", line)
            return match.group(1).split() if match else None
        return None

    def owner(sid: str) -> tuple[str | None, str | None]:
        """Router that owns the local SID, and the SID behavior."""
        for router in net.routers:
            name = str(router.name)
            # ipmininet installs the local SIDs in a dedicated routing table
            # (LocalSIDTable adds `ip -6 rule to <locator> table N`), so the
            # main table never lists them.
            for line in sh(name, "ip -6 route show table all").splitlines():
                fields = line.split()
                if not fields or fields[0].split("/")[0] != sid:
                    continue
                if "seg6local" not in line:
                    continue
                match = re.search(r"action\s+(\S+)", line)
                return name, (match.group(1) if match else "?")
        return None, None

    def walk(
        node: str,
        dst: str,
        peers: dict[tuple[str, str], str],
        stop: str | None = None,
    ) -> list[str]:
        """Node chain from ``node`` to whoever owns or localises ``dst``."""
        chain = [node]
        while len(chain) < 16:
            current = chain[-1]
            if current == stop or is_local(current, dst):
                break
            out = dev(current, dst)
            nxt = peers.get((current, out)) if out else None
            if not nxt or nxt in chain:
                break
            chain.append(nxt)
        return chain

    def global6(node: str) -> str | None:
        """First usable global IPv6 address of a node (what its name maps to)."""
        for line in sh(node, "ip -6 addr show").splitlines():
            match = re.match(r"\s*inet6\s+([0-9a-fA-F:]+)/", line)
            if not match:
                continue
            address = match.group(1)
            if address.startswith("fe80") or address == "::1":
                continue
            return address
        return None

    def peers_of() -> dict[tuple[str, str], str]:
        """(node, interface) -> peer node, for every veth in the lab."""
        peers: dict[tuple[str, str], str] = {}
        for link in net.links:
            first, second = link.intf1, link.intf2
            peers[(first.node.name, first.name)] = second.node.name
            peers[(second.node.name, second.name)] = first.node.name
        return peers

    def trace(src: str, dst: str) -> None:
        """Print the forwarding path from ``src`` to ``dst`` (name or address)."""
        dst_addr = dst if ":" in dst else (global6(dst) or dst)
        peers = peers_of()
        print("\n%s -> %s (%s)" % (src, dst, dst_addr))

        node = src
        seen: set[str] = set()
        for _ in range(64):
            segs = segments(node, dst_addr)
            if segs:
                print("  %s: SRv6 encap" % node)
                decapsulated = False
                for sid in segs:
                    sid_owner, action = owner(sid)
                    chain = walk(node, sid, peers, stop=sid_owner)
                    if sid_owner and sid_owner != chain[-1]:
                        chain = chain + [sid_owner]
                    print(
                        "    seg %s [%s on %s]: %s"
                        % (sid, action or "?", sid_owner or "?", " -> ".join(chain))
                    )
                    node = sid_owner or chain[-1]
                    if action and "DX6" in action.upper():
                        # End.DX6 decapsulates and hands the packet over:
                        # the SRH ends here, the remaining segments are unused
                        # and ordinary routing to the original destination must
                        # not be followed from the egress router.
                        decapsulated = True
                        break
                if decapsulated:
                    print("  %s: delivered (End.DX6)" % node)
                    return
                continue

            if node == dst or is_local(node, dst_addr):
                print("  %s: delivered" % node)
                return

            out = dev(node, dst_addr)
            nxt = peers.get((node, out)) if out else None
            print("  %s -> %s" % (node, nxt or out or "?"))
            if not nxt or nxt in seen:
                return
            seen.add(nxt)
            node = nxt
        print("  (gave up: too many hops)")

    return trace


trace = _build(net)
trace("h1", "h2")
