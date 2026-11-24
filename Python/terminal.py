"""CLI parser: input line editing, history, autocomplete, educational commands."""
import random
from models import *

HELP = {
    "help": "help                     list commands",
    "ping": "ping <ip>               is the host reachable? latency/firewall",
    "nmap": "nmap <ip|subnet/24>     discover hosts, list open ports",
    "traceroute": "traceroute <ip>        show router hops from your bridgehead",
    "nslookup": "nslookup <domain>     resolve hostname -> IPv4",
    "cat": "cat <file>              read a file on a rooted/bridged node",
    "ls": "ls                       list files on rooted/bridged nodes",
    "notes": "notes                  read all intercepted notes",
    "connect": "connect <ip>           bridge to a rooted node",
    "bridge": "bridge <ip>            alias of connect",
    "run": "run <script> [ip]      execute an owned script",
    "shop": "shop                   list scripts & upgrades",
    "buy": "buy <item>             purchase script or cpu/ram/nic/miner",
    "scripts": "scripts                list owned scripts",
    "clear": "clear                  clear terminal",
}

class Terminal:
    PROMPT = "root@kali:~# "
    def __init__(self, state: GameState):
        self.s = state; self.buf = ""; self.history = []; self.hidx = 0; self.scroll = 0

    # --- line editing
    def type(self, ch): self.buf += ch
    def backspace(self): self.buf = self.buf[:-1]
    def hist(self, d):
        if not self.history: return
        self.hidx = max(0, min(len(self.history), self.hidx + d))
        self.buf = self.history[self.hidx] if self.hidx < len(self.history) else ""
    def autocomplete(self):
        parts = self.buf.split(" ")
        if len(parts) == 1:
            opts = [c for c in self.allowed() if c.startswith(parts[0])]
        elif parts[0] == "run" and len(parts) == 2:
            opts = [x for x in sorted(self.s.scripts) if x.startswith(parts[1])]
        elif parts[0] == "buy" and len(parts) == 2:
            opts = [x for x in list(CATALOG) + list(UPGRADES) if x.startswith(parts[1])]
        else:
            opts = [n.ip for n in self.s.nodes.values() if n.discovered and n.ip.startswith(parts[-1])]
        if len(opts) == 1: parts[-1] = opts[0]; self.buf = " ".join(parts) + " "
        elif opts: self.s.log("  ".join(opts), DIM)
    def allowed(self): return sorted(set(self.s.m.allowed) | {"help"})

    def submit(self):
        line = self.buf.strip(); self.buf = ""
        if not line: return
        self.history.append(line); self.hidx = len(self.history)
        self.s.log(self.PROMPT + line, TEXT)
        if self.s.status != "playing": self.s.log("Session ended. Press ENTER (empty prompt) to restart.", DIM); return
        cmd, *args = line.split()
        if cmd not in self.allowed():
            self.s.log(f"{cmd}: command not found (not available this mission)", ENEMY); return
        getattr(self, "c_" + cmd, self.c_missing)(args)

    def c_missing(self, a): self.s.log("Not implemented.", ENEMY)

    # --- helpers
    def target(self, a, need=True):
        if not a: self.s.log("Usage error: missing <ip>", ENEMY); return None
        n = self.s.by_ip(a[0])
        if not n: self.s.log(f"{a[0]}: Request timed out (unknown host).", ENEMY); return None
        return n

    # --- commands
    def c_help(self, a):
        for c in self.allowed(): self.s.log("  " + HELP[c], SUPPORT)
    def c_clear(self, a): self.s.log_lines.clear(); self.s.log_version += 1
    def c_scripts(self, a):
        for n in sorted(self.s.scripts): self.s.log(f"  {n:22} {CATALOG[n].desc}", SUPPORT)

    def c_ping(self, a):
        n = self.target(a)
        if not n: return
        if not (n.discovered or self.s.reachable(n)):
            self.s.log(f"Request timed out. {n.ip} not reachable from your bridgehead.", ENEMY); return
        lat = 8 + 14 * len(self.s.path(self.s.m.origin, n.id)) + random.randint(0, 9)
        fw = "OPEN" if n.difficulty < 0.3 else "FILTERED"
        n.discovered = True
        self.s.log(f"Reply from {n.ip}: time={lat}ms TTL=57 firewall={fw}", OWNED)

    def c_nmap(self, a):
        if not a: self.s.log("Usage: nmap <ip|a.b.c.0/24>", ENEMY); return
        t = a[0]
        if "/" in t:
            prefix = t.split("/")[0].rsplit(".", 1)[0]
            hosts = [n for n in self.s.nodes.values() if n.ip.startswith(prefix + ".") and self.s.reachable(n)]
            label = f"nmap sweep {t}"
            def done():
                self.s.log(f"Nmap scan report for {t}", AMBER)
                if not hosts: self.s.log("  0 hosts up (none reachable from bridgehead)", DIM)
                for h in hosts:
                    h.discovered = True; self.s.log(f"  host up: {h.ip} ({h.hostname})", OWNED)
            self.s.start_job(label, 2.5, done); return
        n = self.target(a)
        if not n: return
        if not (self.s.reachable(n) or n.state == "bridged"):
            self.s.log(f"nmap: {n.ip} is not adjacent to any bridged node. Bridge closer first.", ENEMY); return
        def done():
            n.discovered = n.scanned = True
            self.s.log(f"Nmap scan report for {n.ip} ({n.hostname})", AMBER)
            for p, svc in sorted(n.ports.items()): self.s.log(f"  Port {p}/tcp open  {svc}", OWNED)
            if self.s.agent_at(n.id): self.s.log("  !! SysAdmin process detected on this host", ENEMY)
        self.s.start_job(f"nmap {n.ip}", 2.0, done)

    def c_traceroute(self, a):
        n = self.target(a)
        if not n: return
        heads = self.s.bridged()
        paths = [self.s.path(h.id, n.id) for h in heads]; paths = [p for p in paths if p]
        if not paths: self.s.log("traceroute: no route.", ENEMY); return
        p = min(paths, key=len)
        def done():
            self.s.log(f"traceroute to {n.ip}, {len(p)-1} hops max", AMBER)
            for i, nid in enumerate(p[1:], 1):
                node = self.s.nodes[nid]; node.discovered = True
                self.s.log(f"  {i}  {node.ip:15} {node.hostname:14} {10*i+random.randint(1,9)} ms", OWNED)
        self.s.start_job(f"traceroute {n.ip}", 3.0, done)

    def c_nslookup(self, a):
        if not a: self.s.log("Usage: nslookup <domain>", ENEMY); return
        ip = self.s.m.dns.get(a[0])
        if not ip: self.s.log(f"** server can't find {a[0]}: NXDOMAIN", ENEMY); return
        n = self.s.by_ip(ip)
        if n: n.discovered = True
        self.s.log(f"Name: {a[0]}\nAddress: {ip}".replace("\n", "  "), OWNED)

    def _readable(self): return [n for n in self.s.nodes.values() if n.state in ("rooted", "bridged")]
    def c_ls(self, a):
        for n in self._readable():
            if n.files: self.s.log(f"{n.ip}: " + "  ".join(n.files), SUPPORT)
    def c_cat(self, a):
        if not a: self.s.log("Usage: cat <file>", ENEMY); return
        hits = [n for n in self._readable() if a[0] in n.files]
        if not hits: self.s.log(f"cat: {a[0]}: no such file on rooted nodes", ENEMY); return
        for n in hits:
            self.s.log(f"--- {n.ip}:{a[0]} ---", AMBER); self.s.log(n.files[a[0]], TEXT)
            self._learn(n.files[a[0]])
    def c_notes(self, a):
        found = False
        for n in self._readable():
            for f, txt in n.files.items():
                if f.startswith("notes"):
                    self.s.log(f"--- {n.ip}:{f} ---", AMBER); self.s.log(txt, TEXT); self._learn(txt); found = True
        if not found: self.s.log("No notes intercepted yet. Root a node first.", DIM)
    def _learn(self, text):
        """Reveal IPs mentioned in notes."""
        import re
        for ip in re.findall(r"\d+\.\d+\.\d+\.\d+", text):
            n = self.s.by_ip(ip)
            if n and not n.discovered: n.discovered = True; self.s.log(f"[+] New host logged: {ip}", OWNED)

    def c_connect(self, a):
        n = self.target(a)
        if not n: return
        if n.state == "bridged": self.s.log("Already bridged.", DIM); return
        if n.state != "rooted": self.s.log(f"connect: no root access on {n.ip}. Run an exploit first.", ENEMY); return
        if not self.s.reachable(n): self.s.log("connect: no bridged neighbour - chain would be broken.", ENEMY); return
        def done():
            n.state = "bridged"; self.s.log(f"[+] Bridge established to {n.ip} ({n.hostname}).", OWNED)
            if n.loot: self.s.credits += n.loot; self.s.log(f"[+] Looted ${n.loot} CR from {n.hostname}", AMBER); n.loot = 0
        self.s.start_job(f"bridge {n.ip}", 1.5, done)
    c_bridge = c_connect

    def c_run(self, a):
        if not a: self.s.log("Usage: run <script> [ip]", ENEMY); return
        name = a[0]
        if name not in self.s.scripts: self.s.log(f"{name}: not owned. Try 'shop'.", ENEMY); return
        sc = CATALOG[name]
        if name in self.s.cooldowns: self.s.log(f"{name} cooling down ({self.s.cooldowns[name]:.1f}s)", ENEMY); return
        if sc.kind == "defense" and name == "proxy_bounce.sh":
            def done(): self.s.trace = max(0, self.s.trace - 15); self.s.log("[+] Proxy bounce active: trace -15%", SUPPORT)
            if self.s.start_job(name, sc.base_time, done): self.s.cooldowns[name] = sc.cooldown
            return
        n = self.target(a[1:])
        if not n: return
        if sc.kind == "recon":
            if name == "ping_sweep.sh": return self.c_nmap([n.ip.rsplit(".", 1)[0] + ".0/24"])
            if name == "deep_traceroute.bin": return self.c_traceroute([n.ip])
            if name == "dns_enum.py":
                for h, ip in self.s.m.dns.items(): self.s.log(f"  {h} -> {ip}", OWNED)
                return
        if name == "ice_breaker.exe":
            if not self.s.agent_at(n.id): self.s.log("No enemy SysAdmin on that node.", DIM); return
            def stunned():
                ag = self.s.agent_at(n.id)
                if ag: ag.stun = 10.0; ag.dwell = 0.0; self.s.log(f"[+] SysAdmin on {n.ip} stunned for 10s", SUPPORT)
                else: self.s.log("[-] ice_breaker: target already left the node.", ENEMY)
            if self.s.start_job(name, sc.base_time, stunned): self.s.cooldowns[name] = sc.cooldown
            return
        if sc.kind == "defense": self.s.log("No enemy SysAdmin on that node.", DIM); return
        if not self.s.reachable(n): self.s.log(f"{n.ip} is not adjacent to a bridged node.", ENEMY); return
        if not n.scanned: self.s.log(f"Run 'nmap {n.ip}' first to learn its open ports.", ENEMY); return
        if sc.port != -1 and not (({80, 443} if sc.port == 80 else {sc.port}) & set(n.ports)):
            self.s.log(f"{name}: target port not open on {n.ip}.", ENEMY); return
        if n.state != "locked": self.s.log("Already rooted.", DIM); return
        self.s.exploit(sc, n)

    def c_shop(self, a):
        self.s.log(f"-- BLACK MARKET (you have ${self.s.credits} CR) --", AMBER)
        for n, sc in CATALOG.items():
            tag = "OWNED" if n in self.s.scripts else f"${sc.price}"
            self.s.log(f"  {n:22} {tag:>6}  {sc.desc}", SUPPORT)
        for n, (p, d) in UPGRADES.items(): self.s.log(f"  {n:22} ${p:>5}  {d}", SUPPORT)
    def c_buy(self, a):
        if not a: self.s.log("Usage: buy <item>", ENEMY); return
        item = a[0]
        if item in CATALOG:
            if item in self.s.scripts: self.s.log("Already owned.", DIM); return
            price = CATALOG[item].price
        elif item in UPGRADES: price = UPGRADES[item][0]
        else: self.s.log(f"buy: unknown item {item}", ENEMY); return
        if self.s.credits < price: self.s.log(f"Insufficient funds (${price} needed).", ENEMY); return
        self.s.credits -= price
        if item in CATALOG: self.s.scripts.add(item)
        else: setattr(self.s.rig, item, getattr(self.s.rig, item) + 1)
        self.s.log(f"[+] Purchased {item} for ${price}.", OWNED)
