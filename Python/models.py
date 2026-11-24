"""Data models + game simulation state (no arcade imports; unit-testable)."""
from __future__ import annotations
import json, random
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

# ---- Palette -------------------------------------------------------------
def hexc(h):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
BG = hexc("070B14"); MAP_LINE = hexc("113847"); GRID = hexc("0D1B2A")
FOG = hexc("1E293B"); OWNED = hexc("00FF66"); OBJECTIVE = hexc("FF2A55")
ENEMY = hexc("FF0033"); SUPPORT = hexc("00CCFF"); AMBER = hexc("FFB020")
TEXT = hexc("C8D6E5"); DIM = hexc("6B7C93")

# ---- Models --------------------------------------------------------------
@dataclass
class Node:
    id: str; ip: str; hostname: str; lon: float; lat: float
    ports: dict; vuln_port: int; difficulty: float = 0.1
    files: dict = field(default_factory=dict)
    discovered: bool = False
    state: str = "locked"      # locked -> rooted -> bridged
    scanned: bool = False
    loot: int = 0

@dataclass
class Bridge:
    a: str; b: str

@dataclass
class Script:
    name: str; kind: str; price: int; desc: str
    port: int = 0; base_time: float = 3.0; trace: float = 0.0; cooldown: float = 2.0

@dataclass
class Agent:
    kind: str; node: str; speed: float = 1.0   # "enemy" | "support"
    dest: str = ""; t: float = 0.0; dwell: float = 0.0; stun: float = 0.0; timer: float = 0.0

@dataclass
class Rig:
    cpu: int = 1; ram: int = 1; nic: int = 0; miner: int = 0
    @property
    def speed(self): return 1.0 + 0.35 * (self.cpu - 1)
    @property
    def threads(self): return self.ram
    @property
    def masking(self): return min(0.6, 0.15 * self.nic)

UPGRADES = {"cpu": (200, "CPU clock +35% script speed"), "ram": (250, "RAM +1 concurrent thread"),
            "nic": (180, "NIC/Proxy -15% trace gain"), "miner": (300, "Crypto-miner +2 $CR/s per bridged node")}

CATALOG = {s.name: s for s in [
    Script("ping_sweep.sh", "recon", 60, "Sweep a subnet/host, reveals neighbours", base_time=2.5),
    Script("deep_traceroute.bin", "recon", 90, "Reveal hops to a target", base_time=3.0),
    Script("dns_enum.py", "recon", 80, "Enumerate hostnames from DNS", base_time=3.0),
    Script("ssh_crack.exe", "exploit", 0, "Exploit Port 22 (SSH)", port=22, base_time=4.0, trace=6.0),
    Script("sql_inject.py", "exploit", 120, "Exploit Port 80/443 (web)", port=80, base_time=5.0, trace=9.0),
    Script("zero_day_payload.bin", "exploit", 300, "Bypasses any firewall, loud", port=-1, base_time=6.0, trace=25.0),
    Script("proxy_bounce.sh", "defense", 100, "Lower trace by 15%", base_time=2.0, cooldown=8.0),
    Script("ice_breaker.exe", "defense", 140, "Stun an enemy SysAdmin on a node", base_time=2.0, cooldown=6.0),
]}

@dataclass
class Job:
    label: str; duration: float; on_done: callable; elapsed: float = 0.0
    @property
    def progress(self): return min(1.0, self.elapsed / self.duration)

@dataclass
class Mission:
    id: int; title: str; briefing: str; time_limit: float; start_credits: int
    start_trace: float; trace_passive_rate: float; view: list
    allowed: list; start_scripts: list; origin: str; objective: str
    dns: dict; nodes: dict; bridges: list; agents: list
    next_path: str = ""

    @staticmethod
    def load(path):
        d = json.loads(Path(path).read_text())
        nodes = {}
        for n in d["nodes"]:
            nodes[n["id"]] = Node(n["id"], n["ip"], n["hostname"], n["lon"], n["lat"],
                                  {int(k): v for k, v in n["ports"].items()}, n["vuln_port"],
                                  n.get("difficulty", 0.1), n.get("files", {}),
                                  n.get("discovered", False), n.get("state", "locked"), False, n.get("loot", 0))
        return Mission(d["id"], d["title"], d["briefing"], d["time_limit"], d["start_credits"],
                       d["start_trace"], d["trace_passive_rate"], d["view"], d["allowed_commands"],
                       d["start_scripts"], d["origin"], d["objective"], d.get("dns", {}), nodes,
                       [Bridge(*b) for b in d["bridges"]], [Agent(**a) for a in d.get("agents", [])], d.get("next", ""))

# ---- Simulation ----------------------------------------------------------
class GameState:
    def __init__(self, mission: Mission):
        self.m = mission
        self.agents = mission.agents
        self.nodes = mission.nodes
        self.time_left = mission.time_limit
        self.trace = mission.start_trace
        self.credits = mission.start_credits
        self.rig = Rig()
        self.scripts = set(mission.start_scripts)
        self.cooldowns = {}
        self.jobs: list[Job] = []
        self.status = "playing"            # playing | won | lost
        self.end_reason = ""
        self.log_lines: list[tuple[str, tuple]] = []
        self.miner_acc = 0.0
        self.log_version = 0
        self.log(f"=== MISSION {mission.id}: {mission.title} ===", AMBER)
        for line in mission.briefing.split("\n"): self.log(line, TEXT)

    # logging
    def log(self, text, color=TEXT):
        self.log_lines.append((text, color)); self.log_version += 1

    # graph helpers
    def by_ip(self, ip): return next((n for n in self.nodes.values() if n.ip == ip), None)
    def neighbors(self, nid):
        out = []
        for b in self.m.bridges:
            if b.a == nid: out.append(b.b)
            elif b.b == nid: out.append(b.a)
        return out
    def bridged(self): return [n for n in self.nodes.values() if n.state == "bridged"]
    def reachable(self, node):
        """A node can be touched only if adjacent to a bridged node."""
        conn = self.connected()
        return any(o in conn for o in self.neighbors(node.id))
    def connected(self):
        """Bridged nodes linked to the origin by an unbroken chain."""
        seen, q = {self.m.origin}, deque([self.m.origin])
        while q:
            for nb in self.neighbors(q.popleft()):
                if nb not in seen and self.nodes[nb].state == "bridged": seen.add(nb); q.append(nb)
        return seen
    def path(self, src, dst):
        q, prev = deque([src]), {src: None}
        while q:
            c = q.popleft()
            if c == dst: break
            for nb in self.neighbors(c):
                if nb not in prev: prev[nb] = c; q.append(nb)
        if dst not in prev: return []
        p, c = [], dst
        while c: p.append(c); c = prev[c]
        return p[::-1]
    def discover(self, node):
        new = not node.discovered; node.discovered = True; return new

    # actions
    def add_trace(self, amount):
        self.trace = min(100.0, self.trace + amount * (1 - self.rig.masking))

    def start_job(self, label, base_time, on_done):
        if len(self.jobs) >= self.rig.threads:
            self.log(f"[!] No free threads ({self.rig.threads} max). Wait or buy RAM.", ENEMY); return False
        dur = base_time / self.rig.speed
        self.jobs.append(Job(label, dur, on_done)); self.log(f"[*] Started: {label} ({dur:.1f}s)", DIM); return True

    def update(self, dt):
        if self.status != "playing": return
        self.time_left -= dt
        self.trace = min(100.0, self.trace + self.m.trace_passive_rate * dt * (1 - self.rig.masking))
        for k in list(self.cooldowns):
            self.cooldowns[k] -= dt
            if self.cooldowns[k] <= 0: del self.cooldowns[k]
        if self.rig.miner:
            self.miner_acc += dt * 2 * self.rig.miner * len(self.bridged())
            whole = int(self.miner_acc); self.credits += whole; self.miner_acc -= whole
        for j in self.jobs[:]:
            j.elapsed += dt
            if j.elapsed >= j.duration:
                self.jobs.remove(j); j.on_done()
        self.update_agents(dt)
        obj = self.nodes[self.m.objective]
        if obj.state == "bridged":
            self.status, self.end_reason = "won", "Objective bridged."
            self.log(">>> OBJECTIVE COMPROMISED. MISSION COMPLETE <<<", OWNED)
        elif self.trace >= 100:
            self.status, self.end_reason = "lost", "Trace reached 100% - disconnected."
            self.log(">>> TRACE COMPLETE. CONNECTION SEVERED <<<", ENEMY)
        elif self.time_left <= 0:
            self.time_left = 0; self.status, self.end_reason = "lost", "Mission timer expired."
            self.log(">>> TIME EXPIRED <<<", ENEMY)

    def exploit(self, script: Script, node: Node):
        """Skill/luck roll modified by rig speed; returns after job completes."""
        def done():
            zero_day = random.random() < 0.05
            chance = min(0.95, 0.85 - node.difficulty + 0.05 * (self.rig.cpu - 1) + (0.4 if script.port == -1 else 0))
            ok = zero_day or random.random() < chance
            self.add_trace(script.trace * (1 if ok else 1.5))
            if ok:
                node.state = "rooted" if node.state == "locked" else node.state
                self.log(f"[+] {script.name} succeeded on {node.ip}" + (" (ZERO-DAY BONUS!)" if zero_day else "") +
                         f". Root shell. Use: connect {node.ip}", OWNED)
            else:
                self.log(f"[-] {script.name} failed on {node.ip}. Trace +{script.trace * 1.5 * (1 - self.rig.masking):.0f}%", ENEMY)
        self.start_job(f"{script.name} -> {node.ip}", script.base_time, done)
        self.cooldowns[script.name] = script.cooldown

    # ---- agents (Mission 4+) ----
    def agent_at(self, nid, kind="enemy"):
        return next((a for a in self.agents if a.kind == kind and a.dest == "" and a.node == nid), None)

    def update_agents(self, dt):
        for a in self.agents:
            if a.stun > 0: a.stun -= dt; continue
            if a.dest:                                   # travelling along a bridge
                a.t += dt * a.speed / 4.0
                if a.t >= 1.0:
                    a.node, a.dest, a.t, a.dwell = a.dest, "", 0.0, 0.0
                    n = self.nodes[a.node]
                    if a.kind == "enemy" and n.state == "bridged" and n.id != self.m.origin:
                        self.log(f"[!] ALERT: SysAdmin on {n.ip} - bridge severed in 5s! (run ice_breaker.exe {n.ip})", ENEMY)
                continue
            (self._enemy_think if a.kind == "enemy" else self._support_think)(a, dt)

    def _enemy_think(self, a, dt):
        n = self.nodes[a.node]; a.dwell += dt
        if n.state == "bridged" and n.id != self.m.origin:
            if a.dwell >= 5.0: a.dwell = 0.0; self.sever(n)
            return
        if a.dwell < 1.5: return
        nbrs = [x for x in self.neighbors(a.node) if x != self.m.origin] or self.neighbors(a.node)
        prey = [x for x in nbrs if self.nodes[x].state == "bridged"]
        a.dest = random.choice(prey or nbrs); a.t = 0.0; a.dwell = 0.0

    def _support_think(self, a, dt):
        a.dwell += dt; a.timer += dt; n = self.nodes[a.node]
        if a.timer >= 10.0:
            a.timer = 0.0; self.trace = max(0.0, self.trace - 4)
            self.log("[SUPPORT] daemon injected a trace-reduction packet (-4%)", SUPPORT)
            for nb in self.neighbors(a.node):
                if self.discover(self.nodes[nb]): self.log(f"[SUPPORT] daemon auto-pinged {self.nodes[nb].ip}", SUPPORT); break
        if a.dwell >= 6.0:
            a.dwell = 0.0
            opts = [x for x in self.neighbors(a.node) if self.nodes[x].state == "bridged"]
            if opts: a.dest = random.choice(opts); a.t = 0.0

    def sever(self, n):
        n.state = "locked"; self.add_trace(5)
        self.log(f"[!] SysAdmin severed the bridge to {n.ip}! Trace +5%", ENEMY)
        conn = self.connected()
        for o in self.nodes.values():
            if o.state == "bridged" and o.id not in conn:
                o.state = "rooted"; self.log(f"[!] Chain broken: {o.ip} orphaned (re-bridge it)", AMBER)
