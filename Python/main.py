"""CyberWar - mock prototype. Run: python main.py [levels/mission_1.json]"""
import sys, arcade
from models import Mission, GameState, BG
from terminal import Terminal
from renderer import Renderer

class MissionView(arcade.View):
    def __init__(self, path):
        super().__init__(); self.path = path; self.reset()
    def reset(self):
        self.state = GameState(Mission.load(self.path)); self.term = Terminal(self.state)
        self.renderer = Renderer(self.window)
    def on_update(self, dt): self.state.update(dt)            # frame-rate independent
    def on_draw(self):
        self.clear(color=BG)
        self.renderer.draw(self.state, self.term, self.window.delta_draw)
    def on_text(self, text):
        for ch in text:
            if ch.isprintable(): self.term.type(ch)
    def on_key_press(self, key, mods):
        K, t = arcade.key, self.term
        if key in (K.RETURN, K.ENTER):
            if not t.buf.strip() and self.state.status != "playing":
                if self.state.status == "won" and self.state.m.next_path: self.path = self.state.m.next_path
                self.reset()
            else: t.submit(); t.scroll = 0
        elif key == K.BACKSPACE: t.backspace()
        elif key == K.TAB: t.autocomplete()
        elif key == K.UP: t.hist(-1)
        elif key == K.DOWN: t.hist(1)
        elif key == K.PAGEUP: t.scroll += 5
        elif key == K.PAGEDOWN: t.scroll = max(0, t.scroll - 5)
        elif key == K.ESCAPE: arcade.exit()
    def on_mouse_press(self, x, y, b, m):
        for lbl, cmd, bx, by, bw, bh in self.renderer.quickbar_buttons(self.state):
            if bx <= x <= bx + bw and by <= y <= by + bh:
                self.term.buf = cmd
                if cmd.endswith("shop"): self.term.submit()

class CyberWarWindow(arcade.Window):
    delta_draw = 1 / 60
    def __init__(self):
        super().__init__(1280, 720, "CyberWar", resizable=True)
    def on_update(self, dt): self.delta_draw = dt

def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "levels/mission_1.json"
    win = CyberWarWindow(); win.show_view(MissionView(path)); arcade.run()

if __name__ == "__main__":
    main()
