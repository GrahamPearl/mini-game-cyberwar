"""All drawing: procedural map, nodes, bridges, packets, HUD, terminal panel. Arcade 3.x API."""
import math, arcade
from models import *

# crude continent outlines (lon, lat)
CONTINENTS = [
    [(-168,66),(-140,70),(-95,72),(-65,60),(-55,48),(-70,42),(-80,30),(-97,26),(-83,9),(-105,20),(-125,40),(-135,58)],  # N. America
    [(-80,10),(-60,10),(-35,-6),(-40,-22),(-58,-38),(-68,-55),(-75,-40),(-71,-18),(-81,-5)],                          # S. America
    [(-10,36),(-9,44),(-2,48),(-5,54),(5,62),(20,70),(30,70),(40,56),(30,46),(26,38),(12,38),(3,40)],                  # Europe
    [(-17,21),(-5,36),(10,37),(32,31),(43,12),(51,11),(40,-15),(32,-29),(18,-35),(12,-17),(9,4),(-17,14)],            # Africa
    [(30,46),(40,56),(60,70),(110,76),(170,68),(142,46),(122,30),(110,18),(100,2),(80,8),(72,20),(58,24),(43,12),(35,32)],  # Asia
    [(114,-22),(130,-12),(152,-26),(146,-39),(116,-35)],                                                                  # Australia
]

class Renderer:
    def __init__(self, win):
        self.w = win; self.cache = {}; self.t = 0.0
        self.term_lines = []; self.term_ver = -1; self._tw = 0

    # ---- text cache (arcade.Text objects, mutated only when changed) ----
    def txt(self, key, text, x, y, color=TEXT, size=11, anchor_x="left", anchor_y="baseline", bold=False):
        t = self.cache.get(key)
        if t is None:
            t = self.cache[key] = arcade.Text(text, x, y, color, size, anchor_x=anchor_x, anchor_y=anchor_y,
                                              font_name=("Consolas", "DejaVu Sans Mono", "Courier New", "monospace"), bold=bold)
        if t.text != text: t.text = text
        if (t.x, t.y) != (x, y): t.position = (x, y)
        if tuple(t.color[:3]) != tuple(color[:3]): t.color = color
        t.draw()

    def layout(self):
        W, H = self.w.width, self.w.height
        self.term_w = int(W * 0.30); self.map_w = W - self.term_w
        return W, H

    def project(self, lon, lat):
        l0, l1, a0, a1 = self.view
        pad = 40
        x = pad + (lon - l0) / (l1 - l0) * (self.map_w - 2 * pad)
        y = pad + (lat - a0) / (a1 - a0) * (self.w.height - 2 * pad)
        return x, y

    # ---- main entry ----
    def draw(self, g, term, dt):
        self.t += dt; W, H = self.layout(); self.view = g.m.view
        self.draw_map(g, H); self.draw_bridges(g); self.draw_nodes(g); self.draw_agents(g)
        self.draw_hud(g, H); self.draw_quickbar(g); self.draw_terminal(g, term, W, H)
        if g.status != "playing": self.draw_end(g, H)

    def draw_map(self, g, H):
        # lat/lon grid
        l0, l1, a0, a1 = self.view
        for lon in range(int(l0 // 5) * 5, int(l1) + 5, 5):
            x, _ = self.project(lon, a0); arcade.draw_line(x, 0, x, H, GRID, 1)
        for lat in range(int(a0 // 5) * 5, int(a1) + 5, 5):
            _, y = self.project(l0, lat); arcade.draw_line(0, y, self.map_w, y, GRID, 1)
        for poly in CONTINENTS:
            pts = [self.project(lo, la) for lo, la in poly]
            arcade.draw_polygon_outline(pts, MAP_LINE, 2)

    def node_pos(self, n): return self.project(n.lon, n.lat)

    def draw_bridges(self, g):
        for b in g.m.bridges:
            a, c = g.nodes[b.a], g.nodes[b.b]
            if not (a.discovered and c.discovered): continue
            p1, p2 = self.node_pos(a), self.node_pos(c)
            live = a.state == "bridged" and c.state == "bridged"
            col = OWNED if live else FOG
            arcade.draw_line(*p1, *p2, (*col, 60 if live else 255), 6 if live else 2)   # glow
            arcade.draw_line(*p1, *p2, col, 2)
            if live:   # animated data packets (support-blue, one direction)
                for k in range(3):
                    f = (self.t * 0.4 + k / 3) % 1
                    arcade.draw_circle_filled(p1[0] + (p2[0] - p1[0]) * f, p1[1] + (p2[1] - p1[1]) * f, 3, SUPPORT)

    def draw_nodes(self, g):
        for n in g.nodes.values():
            if not n.discovered: continue
            x, y = self.node_pos(n)
            is_obj = n.id == g.m.objective
            if n.state == "bridged": col = OWNED
            elif n.state == "rooted": col = AMBER
            elif is_obj: col = OBJECTIVE
            else: col = FOG
            if is_obj and n.state != "bridged":
                pulse = 0.5 + 0.5 * math.sin(self.t * 4)
                arcade.draw_circle_outline(x, y, 16 + 6 * pulse, (*OBJECTIVE, int(80 + 120 * pulse)), 2)
            arcade.draw_circle_filled(x, y, 14, (*col, 50)); arcade.draw_circle_filled(x, y, 8, col)
            arcade.draw_circle_outline(x, y, 11, TEXT if n.scanned else DIM, 1)
            self.txt(("ip", n.id), n.ip, x, y - 28, col if col != FOG else DIM, 10, "center")
            self.txt(("host", n.id), n.hostname, x, y + 18, DIM, 9, "center")
            if n.scanned and n.state == "locked":
                self.txt(("ports", n.id), ",".join(map(str, n.ports)), x, y - 40, DIM, 8, "center")

    def draw_agents(self, g):
        for i, a in enumerate(g.agents):
            src = g.nodes[a.node]; dst = g.nodes[a.dest] if a.dest else src
            if not (src.discovered or dst.discovered): continue
            (x1, y1), (x2, y2) = self.node_pos(src), self.node_pos(dst)
            x, y = x1 + (x2 - x1) * a.t, y1 + (y2 - y1) * a.t
            if a.kind == "enemy":
                col = DIM if a.stun > 0 else ENEMY
                arcade.draw_polygon_filled([(x, y + 10), (x + 10, y), (x, y - 10), (x - 10, y)], col)
                self.txt(("ag", i), "SYSADMIN" + (" (stunned)" if a.stun > 0 else ""), x, y + 14, col, 8, "center")
            else:
                arcade.draw_circle_filled(x, y, 5, SUPPORT); arcade.draw_circle_outline(x, y, 9, SUPPORT, 1)
                self.txt(("ag", i), "daemon", x, y + 12, SUPPORT, 8, "center")

    def draw_hud(self, g, H):
        x, top = 16, H - 16
        arcade.draw_lrbt_rectangle_filled(x - 8, x + 290, top - 150, top + 8, (7, 11, 20, 215))
        arcade.draw_lrbt_rectangle_outline(x - 8, x + 290, top - 150, top + 8, MAP_LINE, 1)
        m, s = divmod(max(0, int(g.time_left)), 60)
        tcol = ENEMY if g.time_left < 30 else TEXT
        self.txt("hud_t", f"MISSION {m:02d}:{s:02d}", x, top - 24, tcol, 16, bold=True)
        self.txt("hud_cr", f"$CR {g.credits}", x + 190, top - 24, AMBER, 13)
        self.txt("hud_tr", f"TRACE {g.trace:5.1f}%", x, top - 48, ENEMY if g.trace > 66 else TEXT, 11)
        arcade.draw_lrbt_rectangle_outline(x, x + 270, top - 68, top - 56, DIM, 1)
        col = OWNED if g.trace < 40 else AMBER if g.trace < 75 else ENEMY
        if g.trace > 0: arcade.draw_lrbt_rectangle_filled(x + 1, x + 1 + 268 * g.trace / 100, top - 67, top - 57, col)
        r = g.rig
        self.txt("hud_rig", f"CPU x{r.speed:.2f}  RAM {len(g.jobs)}/{r.threads} thr  MASK {int(r.masking*100)}%", x, top - 90, SUPPORT, 10)
        for i, j in enumerate(g.jobs[:3]):
            yy = top - 108 - i * 14
            self.txt(("job", i), j.label[:30], x, yy, DIM, 8)
            arcade.draw_lrbt_rectangle_filled(x + 200, x + 200 + 70 * j.progress, yy - 1, yy + 8, SUPPORT)
            arcade.draw_lrbt_rectangle_outline(x + 200, x + 270, yy - 1, yy + 8, DIM, 1)

    def quickbar_buttons(self, g):
        btns = [("ping", "ping "), ("nmap", "nmap "), ("trace", "traceroute "), ("run", "run "), ("connect", "connect "), ("shop", "shop")]
        return [(lbl, cmd, 16 + i * 84, 14, 78, 28) for i, (lbl, cmd) in enumerate(btns) if cmd.strip() in g.m.allowed]

    def draw_quickbar(self, g):
        for lbl, cmd, x, y, w, h in self.quickbar_buttons(g):
            arcade.draw_lrbt_rectangle_filled(x, x + w, y, y + h, (7, 11, 20, 220))
            arcade.draw_lrbt_rectangle_outline(x, x + w, y, y + h, SUPPORT, 1)
            self.txt(("qb", lbl), lbl, x + w / 2, y + 9, SUPPORT, 10, "center")

    def draw_terminal(self, g, term, W, H):
        x0 = self.map_w
        arcade.draw_lrbt_rectangle_filled(x0, W, 0, H, (5, 8, 14, 245))
        arcade.draw_line(x0, 0, x0, H, SUPPORT, 2)
        lh, pad = 16, 10
        rows = (H - 60) // lh
        lines = g.log_lines
        chars = max(20, (self.term_w - 2 * pad) // 7)
        wrapped = []
        for text, col in lines[-300:]:
            while len(text) > chars:
                wrapped.append((text[:chars], col)); text = "  " + text[chars:]
            wrapped.append((text, col))
        end = len(wrapped) - term.scroll
        view = wrapped[max(0, end - rows):end]
        y = 44 + (len(view) - 1) * lh
        for i, (text, col) in enumerate(view):
            self.txt(("tl", i), text, x0 + pad, 44 + (len(view) - 1 - i) * lh, col, 9)
        cur = "_" if int(self.t * 2) % 2 == 0 else " "
        arcade.draw_line(x0, 36, W, 36, MAP_LINE, 1)
        self.txt("prompt", term.PROMPT + term.buf + cur, x0 + pad, 14, OWNED, 10, bold=True)
        # clear stale line cache entries beyond current view
        for i in range(len(view), rows + 2): self.cache.pop(("tl", i), None)

    def draw_end(self, g, H):
        win = g.status == "won"
        cx, cy = self.map_w / 2, H / 2
        arcade.draw_lrbt_rectangle_filled(cx - 260, cx + 260, cy - 70, cy + 70, (7, 11, 20, 235))
        arcade.draw_lrbt_rectangle_outline(cx - 260, cx + 260, cy - 70, cy + 70, OWNED if win else ENEMY, 2)
        self.txt("end1", "MISSION COMPLETE" if win else "DISCONNECTED", cx, cy + 12, OWNED if win else ENEMY, 24, "center", bold=True)
        self.txt("end2", g.end_reason + ("  [Enter = next mission]" if win and g.m.next_path else "  [Enter = " + ("replay]" if win else "retry]")), cx, cy - 30, TEXT, 10, "center")
