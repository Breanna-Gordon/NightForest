"""world.py: the rules of the game (movement, sprinting, lanterns, shadow, health, ending).
Positions are in tiles. The renderer reads this object; it never changes it."""
import math
import random
from . import config as C

TAU = math.tau


class World:
    def __init__(self, forest, hud_key, practice=False):
        self.f = forest
        self.hud_key = hud_key
        self.flags = C.HUD_MODES[hud_key]
        self.practice = practice                      # practice: one lantern and a harmless shadow (you cannot lose), not recorded
        lanterns = forest.lanterns[:1] if practice else forest.lanterns
        self.items = [list(l) for l in lanterns]
        self.total = len(self.items)
        self.found = 0
        self.px, self.py = forest.start
        self.pa = 0.0
        self.vf = self.vs = self.vt = 0.0             # smoothed velocities (forward, sideways, turning)
        self.shadow_on = True
        self.shadow_speed = min(C.SHADOW_SPEED, C.WALK_SPEED * C.SHADOW_MAX_RATIO)
        self.sx, self.sy = self._free_near(forest.w * C.SHADOW_START[0], forest.h * C.SHADOW_START[1])
        if practice:                                  # in practice the shadow starts close, so you meet it quickly
            self.sx, self.sy = self._free_near(min(forest.w - 2.5, self.px + 7.0), min(forest.h - 2.5, self.py + 5.0))
        self.s_freeze = 0.0
        self.trail = []
        self.health = 100.0
        self.stamina, self.exhausted, self.sprinting = 1.0, False, False
        self.slow_until = 0.0
        self.t = 0.0                                  # seconds since the round began
        self.phase = "play"                           # play | won | lost
        self.result = ""
        # stats that are logged
        self.dist = self.sprint_time = 0.0
        self.pauses = self.exhaustions = self.hits = 0
        self.idle = 0.0
        self.idle_counted = False
        self.seen = set()
        self.route = []                               # where you walked (shown on the end screen)
        self.prints = []                              # (x, y, time, heading): glowing footprints (diegetic "where I have been")
        self._print_d = 0.0
        self._print_side = 1
        self.pitch = 0.0                              # looking up (+) or down (-): -1..1, used only by the renderer
        self.explored = set()                         # tiles lit by your torch so far (drawn on the mini-map)
        self.collected = []                           # positions of lanterns already relit (marked on the mini-map)
        self.first_found = None                       # seconds until the first lantern
        self.close_time = 0.0                         # seconds the shadow was close (danger exposure)
        # effects used by the renderer
        self.flash = self.shake = self.beat = 0.0
        self.nearest = None
        self.nearest_d = 99.0
        self.channel = 0.0                            # 0..1 progress of relighting the lantern you stand beside
        self.channeling = False
        self.hint = False                             # a lantern is within reach: show "Hold F"
        self.lit = []                                 # shrines you have lit: (x, y). Each is a safe pool of light.
        self.stage = "lanterns"                       # lanterns -> altar (carry them to the Heart) -> won
        self.altar_p = 0.0
        self.msg, self.msg_t = "", -99.0              # a short story line shown on screen (same in both conditions)
        self.surge = 0.0                              # 0..1: the fog surges in and your light shrinks
        self._surged = set()
        self.done_lanterns_t = None
        self.fin_t = 0.0                              # seconds since the round ended (the forest lights up on a win)
        self.relight = 0.0                            # flash when a lantern is found
        self.shadow_close = 0.0
        self.near = 0.0                               # 0..1 "warmth": how close the nearest lantern is (smoothed). No direction.
        self.view_range = C.VIEW_RANGE
        self.bob = 0.0
        self.step_timer = 0.0
        self.next_ping = 0.0
        self.events = []                              # sounds to play: (name, volume, pan)
        self.notes = [list(n) for n in forest.notes] if C.EXTRAS else []     # optional extras: only exist when C.EXTRAS is on
        self.flasks = [list(n) for n in forest.flasks] if C.EXTRAS else []
        self.notes_read = 0
        self.flasks_used = 0
        self.flask_t = 0.0
        self.well_used = False
        self.bramble_msg = False

    # ------------------------------------------------------------------ one frame of game time
    def update(self, dt, ctl):
        """ctl: dict with fwd (-1..1), strafe (-1..1), turn (rad/s wanted), sprint (bool), mouse_turn (radians this frame)."""
        if self.phase != "play":
            self.fin_t += dt
            if self.phase == "won":                   # the forest lights up
                self.view_range = C.VIEW_RANGE * (1 + 1.4 * min(1.0, self.fin_t / 2.0))
                self.relight = max(0.0, 1.0 - self.fin_t / 2.5)
            return
        self.t += dt
        if self.t < dt * 2 and not self.practice:
            self.say("Find the lost lanterns.")
        self.surge = 0.0
        if not self.practice and C.SURGES_ON:      # act two: the fog surges in at set times
            for k, (a0, b0) in enumerate(C.SURGES):
                if a0 <= self.t <= b0:
                    self.surge = max(self.surge, min(1.0, (self.t - a0) / 2.5, (b0 - self.t) / 2.5))
                    if k not in self._surged:
                        self._surged.add(k)
                        self.events.append(("surge", 0.8, 0.0))
                        if k == 0:
                            self.say("The fog is rolling in...")
        ease = min(1.0, dt * 10)
        want_fwd, want_str = ctl["fwd"], ctl["strafe"]
        intent = bool(want_fwd or want_str)

        # sprint uses stamina; when it runs out you must walk until you have recovered
        sprinting = ctl["sprint"] and intent and self.stamina > 0 and not self.exhausted
        top = C.WALK_SPEED
        if sprinting:
            top = C.SPRINT_SPEED
            self.stamina = max(0.0, self.stamina - dt / C.SPRINT_SECONDS)
            self.sprint_time += dt
            if self.stamina <= 0:
                self.exhausted = True
                self.exhaustions += 1
                self.events.append(("gasp", 0.8, 0.0))
        else:
            self.stamina = min(1.0, self.stamina + dt / C.SPRINT_RECOVER * (0.5 if intent else 1.0))
            if self.exhausted and self.stamina > 0.3:
                self.exhausted = False
        self.sprinting = sprinting
        if self.channeling:
            top *= 0.35                               # relighting is slow, careful work
        if self.t < self.slow_until:
            top *= 0.6                                # slowed for a moment after a hit
        if C.EXTRAS and self.f.in_brambles(self.px, self.py):
            top *= C.BRAMBLE_SLOW                     # brambles drag at you
            if not self.bramble_msg and not self.practice:
                self.bramble_msg = True
                self.say("Brambles slow you down. Go round them.")

        # smooth turning and movement
        self.vt += (ctl["turn"] - self.vt) * ease
        self.pa = (self.pa + self.vt * dt + ctl["mouse_turn"]) % TAU
        if ctl.get("mouse_pitch") is None:                                       # mouse look off: the view settles back to level
            self.pitch *= max(0.0, 1 - 6 * dt)
        else:
            self.pitch = max(-1.0, min(1.0, self.pitch + ctl["mouse_pitch"]))
        self.vf += (want_fwd * (top if want_fwd > 0 else top * 0.6) - self.vf) * ease
        self.vs += (want_str * top * 0.8 - self.vs) * ease
        ox, oy = self.px, self.py
        c, s = math.cos(self.pa), math.sin(self.pa)
        nx = self.px + (c * self.vf - s * self.vs) * dt
        ny = self.py + (s * self.vf + c * self.vs) * dt
        self.px, self.py = self.f.resolve_move(nx, ny)
        moved = math.hypot(self.px - ox, self.py - oy)
        self.dist += moved
        self._print_d += moved
        if not self.route or math.hypot(self.px - self.route[-1][0], self.py - self.route[-1][1]) > 0.6:
            self.route.append((self.px, self.py))
        if self._print_d >= 0.8:
            self._print_d = 0.0
            self._print_side = -self._print_side
            sx_, sy_ = -math.sin(self.pa) * 0.18 * self._print_side, math.cos(self.pa) * 0.18 * self._print_side
            self.prints.append((self.px + sx_, self.py + sy_, self.t, self.pa))
            self.prints = self.prints[-90:]

        # stats: pauses (standing still for a second) and tiles visited
        if moved < dt * 0.15 and abs(self.vt) < 0.05 and self.channel <= 0:
            self.idle += dt
            if self.idle >= 1.0 and not self.idle_counted:
                self.pauses += 1
                self.idle_counted = True
        else:
            self.idle, self.idle_counted = 0.0, False
        self.seen.add((int(self.px), int(self.py)))
        cx, cy = int(self.px), int(self.py)
        for ddx in range(-2, 3):
            for ddy in range(-2, 3):
                if ddx * ddx + ddy * ddy <= 5 and 0 <= cx + ddx < self.f.w and 0 <= cy + ddy < self.f.h:
                    self.explored.add((cx + ddx, cy + ddy))

        # footsteps and head bob
        speed = moved / dt if dt > 0 else 0.0
        if speed > 0.3:
            self.bob += dt * (6.5 + speed * 1.6)
            self.step_timer -= dt
            if self.step_timer <= 0:
                self.step_timer = 0.5 if not sprinting else 0.29
                self.events.append(("step1" if int(self.bob) % 2 else "step2", 0.35 if not sprinting else 0.5, 0.0))

        # lanterns: stand beside one and hold F to relight it (or, if RELIGHT_HOLD is 0, just walk into it)
        for (gx, gy, kind) in self.f.glades:                  # side task: walk up to a shrine to light it
            if C.SHRINES and self.stage == "lanterns" and (gx, gy) not in self.lit and math.hypot(gx - self.px, gy - self.py) < 1.8:
                self.lit.append((gx, gy))
                self.events.append(("shrine", 1.0, 0.0))
                self.relight = max(self.relight, 0.7)
        if not self.practice and C.EXTRAS:                    # optional extras: pages, oil, the well
            for n in self.notes[:]:
                if math.hypot(n[0] - self.px, n[1] - self.py) < 0.9:
                    self.notes.remove(n)
                    self.say(C.NOTE_TEXT[min(self.notes_read, len(C.NOTE_TEXT) - 1)])
                    self.notes_read += 1
                    self.health = min(100.0, self.health + C.NOTE_HEAL)
                    self.events.append(("pickup", 0.6, 0.0))
            for n in self.flasks[:]:
                if math.hypot(n[0] - self.px, n[1] - self.py) < 0.9:
                    self.flasks.remove(n)
                    self.flasks_used += 1
                    self.flask_t = C.FLASK_SECONDS
                    self.stamina, self.exhausted = 1.0, False
                    self.say("Oil flask: your light burns brighter for a while.")
                    self.events.append(("pickup", 0.9, 0.0))
            if self.f.well and not self.well_used and math.hypot(self.f.well[0] - self.px, self.f.well[1] - self.py) < 1.6:
                self.well_used = True
                self.health = min(100.0, self.health + C.WELL_HEAL)
                self.stamina, self.exhausted = 1.0, False
                self.say("The old well: cold, clean water. You feel stronger.")
                self.events.append(("shrine", 0.8, 0.0))
        self.flask_t = max(0.0, self.flask_t - dt)
        self.hint, holding = False, False
        for it in self.items[:]:
            d = math.hypot(it[0] - self.px, it[1] - self.py)
            if C.RELIGHT_HOLD <= 0:
                if d < 0.6:
                    self._collect(it)
                continue
            if d < 1.1:
                self.hint = True
                if ctl.get("interact"):
                    holding = True
                    if self.channel <= 0:
                        self.events.append(("hum", 0.5, 0.0))
                    self.channel += dt / C.RELIGHT_HOLD
                    if self.channel >= 1.0:
                        self.channel = 0.0
                        self._collect(it)
                        holding = False
                break
        self.channeling = holding
        if not holding:
            self.channel = max(0.0, self.channel - dt * 1.5)
        self.nearest, self.nearest_d = None, 99.0
        for it in self.items:
            d = math.hypot(it[0] - self.px, it[1] - self.py)
            if d < self.nearest_d:
                self.nearest, self.nearest_d = it, d
        if C.ALTAR and not self.items and not self.practice and self.f.altar and self.stage == "lanterns":       # act three: carry the lanterns to the Heart
            self.stage = "altar"
            self.done_lanterns_t = self.t
            self.say("All lanterns found. Carry them to the Heart of the forest.")
            self.events.append(("surge", 0.8, 0.0))
        if self.stage == "altar":
            ax, ay = self.f.altar
            self.nearest, self.nearest_d = [ax, ay], math.hypot(ax - self.px, ay - self.py)
            if self.nearest_d < 2.2:                                                                  # stand in its light until it is lit
                self.altar_p += dt / C.ALTAR_HOLD
                if not getattr(self, "_hum", False):
                    self._hum = True
                    self.events.append(("hum", 0.6, 0.0))
            else:
                self.altar_p, self._hum = max(0.0, self.altar_p - dt * 0.5), False
            self.channel = self.altar_p

        target = max(0.0, 1.0 - self.nearest_d / C.NEAR_RANGE) if self.nearest else 0.0
        if self.stage == "altar":                                  # the Heart calls: the cue is always on, stronger as you near it
            target = max(0.5, 1.0 - self.nearest_d / (C.NEAR_RANGE * 2.5))
        self.near += (target - self.near) * min(1.0, dt * 3)
        # effects fade
        if any(math.hypot(gx - self.px, gy - self.py) < C.SHRINE_SAFE for gx, gy in self.lit):      # ...and you heal while you rest in it
            self.health = min(100.0, self.health + C.SHRINE_HEAL * dt)
        self.shadow_speed = min(C.SHADOW_SPEED + C.SHADOW_RAMP * self.found, C.WALK_SPEED * C.SHADOW_MAX_RATIO)
        self.relight = max(0.0, self.relight - dt * 1.2)
        self.flash = max(0.0, self.flash - dt * 2.5)
        self.shake = max(0.0, self.shake - dt * 3.0)
        self.beat = max(0.0, self.beat - dt * 4.0)

        # the shadow: slow, swaying, drains your light as it nears
        self.shadow_close = 0.0
        if self.shadow_on:
            ex, ey = self.px - self.sx, self.py - self.sy
            d = math.hypot(ex, ey) or 1.0
            if self.s_freeze > 0:
                self.s_freeze -= dt
            else:
                vx, vy, sway = ex / d, ey / d, math.sin(self.t * 1.1) * 0.5
                self.sx += (vx - vy * sway) * self.shadow_speed * dt
                self.sy += (vy + vx * sway) * self.shadow_speed * dt
            for (gx, gy) in (self.lit if self.stage == "lanterns" else ()):          # a lit shrine keeps the shadow out (not during the finale)...
                ddx, ddy = self.sx - gx, self.sy - gy
                dd = math.hypot(ddx, ddy)
                if dd < C.SHRINE_SAFE:
                    dd = dd or 0.01
                    self.sx, self.sy = gx + ddx / dd * C.SHRINE_SAFE, gy + ddy / dd * C.SHRINE_SAFE
            if int(self.t * 8) != int((self.t - dt) * 8):
                self.trail.append((self.sx, self.sy))
                self.trail = self.trail[-9:]
            if d < 0.6 and self.s_freeze <= 0:
                self.health = max(40.0 if self.practice else 0.0, self.health - C.SHADOW_DAMAGE)     # practice: the damage shows but you cannot lose
                self.hits += 1
                self.flash = self.shake = 1.0
                self.slow_until = self.t + 1.5
                self.events.append(("hit", 1.0, 0.0))
                self.px, self.py = self.f.resolve_move(self.px + ex / d * 1.3, self.py + ey / d * 1.3)
                self.sx, self.sy = self._far_spot()
                self.s_freeze, self.trail = C.SHADOW_FREEZE, []
                if self.health <= 0:
                    self.phase, self.result = "lost", "caught"
                    return
            self.shadow_close = max(0.0, 1.0 - d / 7.0)
            if self.shadow_close > 0.35:
                self.close_time += dt
        edge = min(self.px, self.f.w - self.px, self.py, self.f.h - self.py)
        fog = 0.6 + 0.4 * min(1.0, edge / 5.0)                          # the forest edge fades into thick fog, so it does not feel like a wall
        self.view_range = C.VIEW_RANGE * fog * (1 - 0.35 * self.shadow_close) * (1 + 0.03 * math.sin(self.t * 11)) * (1 + 0.5 * self.relight) * (1 - 0.35 * self.surge) * (1 + 0.4 * min(1.0, self.flask_t / 3.0))   # your light shrinks and flickers

        # heartbeat (world HUD condition): faster when the shadow is near, comes from the shadow's side
        if "ping" in self.flags and self.shadow_close > 0.1 and self.t > self.next_ping:
            rel = math.atan2(self.sy - self.py, self.sx - self.px) - self.pa
            pan = math.sin(rel)
            self.events.append(("heart", 0.35 + 0.65 * self.shadow_close, pan))
            self.beat = 1.0
            self.next_ping = self.t + 1.4 - 1.1 * self.shadow_close

        # ending
        if self.stage == "altar" and self.altar_p >= 1.0:
            self.phase, self.result = "won", "completed"
            self.events.append(("finale", 1.0, 0.0))
        elif not self.items and (self.practice or not (C.ALTAR and self.f.altar)):
            self.phase, self.result = "won", "completed"
        elif self.t > (90 if self.practice else C.TIME_LIMIT):
            self.phase, self.result = "lost", "timeUp"

    def _free_near(self, x, y):                       # a spot close to (x, y) that is not inside a tree
        f = self.f
        r = random.Random(1)                          # fixed, so the shadow starts in the same place every time
        for k in range(300):
            px, py = x + r.uniform(-1, 1) * k * 0.05, y + r.uniform(-1, 1) * k * 0.05
            if not any(math.hypot(t.x - px, t.y - py) < 0.8 for t in f.trees_near(px, py)):
                return px, py
        return x, y

    def say(self, text):
        if not C.MESSAGES:
            return
        self.msg, self.msg_t = text, self.t

    def _collect(self, it):
        self.items.remove(it)
        self.collected.append((it[0], it[1]))
        self.found += 1
        if self.first_found is None:
            self.first_found = self.t
        self.events.append(("chime%d" % min(self.found, 6), 0.9, 0.0))
        self.health = min(100.0, self.health + C.RELIGHT_HEAL)          # each lantern restores some health...
        self.sx, self.sy = self._far_spot()                              # ...and drives the shadow away for a moment
        self.s_freeze, self.trail = max(self.s_freeze, C.RELIGHT_FREEZE), []
        self.relight = 1.0
        if len(self.items) == 0 and (self.practice or not (C.ALTAR and self.f.altar)):
            self.events.append(("finale", 1.0, 0.0))
        elif self.found == 2 and not self.practice:
            self.say("The fog is thickening. Stay in the light.")
        elif self.found == 4 and not self.practice:
            self.say("The shadow is growing bolder.")

    def _far_spot(self):                              # where the shadow reappears: far away, not inside a tree
        f = self.f
        for _ in range(200):
            x, y = 2 + random.random() * (f.w - 4), 2 + random.random() * (f.h - 4)
            if math.hypot(x - self.px, y - self.py) > min(14, f.w * 0.5) and not any(math.hypot(t.x - x, t.y - y) < 0.8 for t in f.trees_near(x, y)):
                return x, y
        return f.w - 2.5, f.h - 2.5

    def log_row(self, participant):
        """Only what the study needs: which condition, how long, did they finish, how many lanterns (a check that the two
        conditions were equally hard). The questionnaires carry the real results."""
        return dict(participant=participant, build=C.BUILD, hudCondition=self.hud_key, startedAt="",
                    durationSec=round(self.t, 1), result=self.result, lanternsFound=self.found, lanternsTotal=self.total)
