"""mapgen.py: builds the forest from config.MAP.

Trees are individual round objects placed so they are never closer together than
spacing_dense. That guarantees wide gaps to walk through (a wood, not a maze).
Density changes smoothly across the map, giving thicker woods and clearings.
A ring of dense trees round the edge keeps the player inside."""
import math
import random

PLAYER_R = 0.25


class Tree:
    __slots__ = ("x", "y", "r", "v", "kind")

    def __init__(self, x, y, r, v):
        self.x, self.y, self.r, self.v = x, y, r, v
        self.kind = "pine" if v < 0.28 else "dead"      # what it looks like


class Prop:
    __slots__ = ("x", "y", "v", "kind")

    def __init__(self, x, y, v, kind):
        self.x, self.y, self.v, self.kind = x, y, v, kind


class Forest:
    def __init__(self, w, h, trees, lanterns, props, start, grass=(), glades=(), ponds=(), trails=(), altar=None, solids=(), notes=(), flasks=(), well=None):
        self.w, self.h, self.trees, self.lanterns, self.props, self.start = w, h, trees, lanterns, props, start
        self.solids = list(solids)                        # (x, y, r): big set pieces (a broken truck, a well...) you walk round
        self.notes = list(notes)                          # (x, y): torn pages left by the last people who came here (optional, story)
        self.flasks = list(flasks)                        # (x, y): oil flasks (optional, a short burst of brighter light)
        self.well = well                                  # (x, y) or None: cold clean water, restores some health once
        self.bramble_cells = {}
        for p_ in props:
            if p_.kind == "bramble":
                self.bramble_cells.setdefault((int(p_.x), int(p_.y)), []).append(p_)
        self.altar = altar                                # (x, y): the Heart of the forest, near the middle. The finale happens here.
        self.trail_pts = [p for tr in trails for p in tr]   # points along the worn paths (scenery; trees keep clear of them)
        self.ponds = list(ponds)                          # (x, y, radius): still pools of water (scenery, you can wade through)
        self.glades = list(glades)                        # (x, y, kind): clearings, each with one landmark
        self.grass = list(grass)                          # ground cover: tufts of dead grass
        self._cells = {}                                  # grid of trees for fast collision tests
        for t in trees:
            self._cells.setdefault((int(t.x), int(t.y)), []).append(t)

    def trees_near(self, x, y):
        cx, cy = int(x), int(y)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                yield from self._cells.get((cx + dx, cy + dy), ())

    def resolve_move(self, x, y):
        """Slide the player (a circle) round tree trunks (circles): no invisible walls."""
        for _ in range(2):
            for t in self.trees_near(x, y):
                dx, dy = x - t.x, y - t.y
                d = math.hypot(dx, dy)
                m = t.r + PLAYER_R
                if d < m:
                    nx, ny = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)
                    x, y = t.x + nx * m, t.y + ny * m
        for _ in range(2):
            for sx, sy, sr in self.solids:
                dx, dy = x - sx, y - sy
                d = math.hypot(dx, dy)
                m = sr + PLAYER_R
                if d < m:
                    nx, ny = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)
                    x, y = sx + nx * m, sy + ny * m
        return min(max(x, 1.0), self.w - 1.0), min(max(y, 1.0), self.h - 1.0)

    def in_brambles(self, x, y):
        cx, cy = int(x), int(y)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for p_ in self.bramble_cells.get((cx + dx, cy + dy), ()):
                    if math.hypot(p_.x - x, p_.y - y) < 0.55:
                        return True
        return False


def build_forest(cfg, seed=None, attempt=0):
    seed = cfg["seed"] if seed is None else seed
    rnd = random.Random(seed)
    w, h = cfg["w"], cfg["h"]
    trees = []
    add = lambda x, y, r: trees.append(Tree(x, y, r, rnd.random()))

    for i in range(w):                                    # edge ring
        add(i + 0.5, 0.5, 0.35)
        add(i + 0.5, h - 0.5, 0.35)
    for j in range(1, h - 1):
        add(0.5, j + 0.5, 0.35)
        add(w - 0.5, j + 0.5, 0.35)
    ring = len(trees)

    ph = [rnd.random() * 6.28 for _ in range(3)]          # smooth "how dense is the wood here" field
    def density(x, y):
        v = 0.5 + 0.25 * math.sin(x * 0.35 + ph[0]) * math.cos(y * 0.3 + ph[1]) + 0.25 * math.sin((x + y) * 0.2 + ph[2])
        return min(1.0, max(0.0, v))

    start = (2.5, 2.5)
    grid = {}                                             # spatial hash so placing trees stays fast
    def near(x, y, rad):
        cx, cy = int(x), int(y)
        k = int(rad) + 1
        for gx in range(cx - k, cx + k + 1):
            for gy in range(cy - k, cy + k + 1):
                for t in grid.get((gx, gy), ()):
                    yield t
    for t in trees:
        grid.setdefault((int(t.x), int(t.y)), []).append(t)

    glades, gl = [], random.Random(seed + 31)             # clearings with a landmark each. Own random stream, so trees elsewhere are unaffected.
    for _ in range(600):
        if len(glades) >= cfg.get("glades", 3):
            break
        gx, gy = 6 + gl.random() * (w - 12), 6 + gl.random() * (h - 12)
        if math.hypot(gx - start[0], gy - start[1]) < 12 or any(math.hypot(gx - a, gy - b) < 12 for a, b, _ in glades):
            continue
        glades.append((gx, gy, ("shrine", "stones", "ring")[len(glades) % 3]))
    gr = cfg.get("glade_radius", 3.3)
    al, ar = None, random.Random(seed + 19)                # the Heart: near the middle, clear of the glades
    for _ in range(300):
        ax, ay = w / 2 + (ar.random() - 0.5) * 8, h / 2 + (ar.random() - 0.5) * 6
        if all(math.hypot(ax - a, ay - b) > 6.5 for a, b, _ in glades) and math.hypot(ax - start[0], ay - start[1]) > 14:
            al = (ax, ay)
            break
    if al is None:
        al = (w / 2, h / 2)
    glades_all = [(a, b) for a, b, _ in glades] + [al]

    trails, tr = [], random.Random(seed + 77)             # worn paths: start -> glade -> glade -> glade, winding gently. Trees keep clear.
    order, cur, left = [start], start, [(a, b) for a, b, _ in glades] + [al]
    while left:
        nxt = min(left, key=lambda p: math.hypot(p[0] - cur[0], p[1] - cur[1]))
        left.remove(nxt)
        order.append(nxt)
        cur = nxt
    for (x0, y0), (x1, y1) in zip(order, order[1:]):
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy) or 1.0
        px, py = -dy / ln, dx / ln
        off1, off2 = (tr.random() - 0.5) * ln * 0.5, (tr.random() - 0.5) * ln * 0.5
        c1 = (x0 + dx * 0.33 + px * off1, y0 + dy * 0.33 + py * off1)
        c2 = (x0 + dx * 0.66 + px * off2, y0 + dy * 0.66 + py * off2)
        pts = []
        for k in range(int(ln / 0.55) + 1):
            t = k / max(1, int(ln / 0.55))
            bx = (1 - t) ** 3 * x0 + 3 * (1 - t) ** 2 * t * c1[0] + 3 * (1 - t) * t * t * c2[0] + t ** 3 * x1
            by = (1 - t) ** 3 * y0 + 3 * (1 - t) ** 2 * t * c1[1] + 3 * (1 - t) * t * t * c2[1] + t ** 3 * y1
            pts.append((min(max(bx, 2.0), w - 2.0), min(max(by, 2.0), h - 2.0)))
        trails.append(pts)
    trail_flat = [p for t_ in trails for p in t_]

    tries = 0
    while len(trees) - ring < cfg["max_trees"] and tries < 30000:
        tries += 1
        x, y = 1.5 + rnd.random() * (w - 3), 1.5 + rnd.random() * (h - 3)
        if math.hypot(x - start[0], y - start[1]) < cfg["clear_radius"]:
            continue
        if any(math.hypot(x - a, y - b) < gr for a, b, _ in glades) or math.hypot(x - al[0], y - al[1]) < gr + 0.3:
            continue
        if any(abs(x - a) < 1.5 and abs(y - b) < 1.5 and math.hypot(x - a, y - b) < 1.45 for a, b in trail_flat):
            continue
        gap = cfg["spacing_open"] + (cfg["spacing_dense"] - cfg["spacing_open"]) * density(x, y)
        if all(math.hypot(t.x - x, t.y - y) >= gap for t in near(x, y, gap)):
            t = Tree(x, y, 0.2 + rnd.random() * 0.1, rnd.random())
            trees.append(t)
            grid.setdefault((int(x), int(y)), []).append(t)

    pick = random.Random(7 + seed)                        # lanterns: far from the start and from each other, clear of trees
    lanterns = []
    for _ in range(8000):
        if len(lanterns) >= cfg["lanterns"]:
            break
        x, y = 2 + pick.random() * (w - 4), 2 + pick.random() * (h - 4)
        if math.hypot(x - start[0], y - start[1]) < cfg["min_start_distance"]:
            continue
        if any(math.hypot(t.x - x, t.y - y) < t.r + 0.8 for t in near(x, y, 2)):
            continue
        if any(math.hypot(x - a, y - b) < 2.4 for a, b, _ in glades) or math.hypot(x - al[0], y - al[1]) < 3.4:
            continue
        if any(math.hypot(lx - x, ly - y) < cfg["min_spacing"] for lx, ly in lanterns):
            continue
        lanterns.append((x, y))
    if len(lanterns) < cfg["lanterns"]:
        if attempt > 20:
            raise RuntimeError("Could not place the lanterns. Reduce lanterns or distances in config.py.")
        return build_forest(cfg, seed + 1, attempt + 1)
    lanterns.sort(key=lambda p: math.hypot(p[0] - start[0], p[1] - start[1]))

    dec = random.Random(seed + 99)                        # scenery for atmosphere: gravestones, rocks, mushrooms
    props = []
    for _ in range(5000):
        if len(props) >= w * h * 0.07:
            break
        x, y, k = 1.5 + dec.random() * (w - 3), 1.5 + dec.random() * (h - 3), dec.random()
        if math.hypot(x - start[0], y - start[1]) < 2:
            continue
        if any(math.hypot(t.x - x, t.y - y) < t.r + 0.6 for t in near(x, y, 2)):
            continue
        if any(math.hypot(lx - x, ly - y) < 1.2 for lx, ly in lanterns):
            continue
        if any(math.hypot(x - a, y - b) < 1.8 for a, b, _ in glades):
            continue
        if any(abs(x - a) < 0.9 and abs(y - b) < 0.9 for a, b in trail_flat):
            continue
        props.append(Prop(x, y, dec.random(), "grave" if k < 0.22 else "rock" if k < 0.5 else "mush" if k < 0.72 else "log" if k < 0.88 else "stump"))

    grass = []                                            # dense dead grass, so the ground has texture and a sense of movement
    for _ in range(int(w * h * 3.2)):
        x, y = 1.2 + dec.random() * (w - 2.4), 1.2 + dec.random() * (h - 2.4)
        if any(math.hypot(t.x - x, t.y - y) < t.r + 0.1 for t in near(x, y, 1)):
            continue
        grass.append(Prop(x, y, dec.random(), "grass"))
    ponds, pr = [], random.Random(seed + 57)               # scenery only: pools placed where no tree stands, so trees and lanterns are unchanged
    for _ in range(3000):
        if len(ponds) >= cfg.get("ponds", 3):
            break
        x, y, rad = 4 + pr.random() * (w - 8), 4 + pr.random() * (h - 8), 1.0 + pr.random() * 0.7
        if math.hypot(x - start[0], y - start[1]) < 5 or any(math.hypot(x - a, y - b) < 4.5 for a, b, _ in glades):
            continue
        if any(math.hypot(x - a, y - b) < 5 for a, b, _ in ponds) or any(math.hypot(lx - x, ly - y) < rad + 1.5 for lx, ly in lanterns):
            continue
        if any(math.hypot(t.x - x, t.y - y) < rad + 0.7 for t in near(x, y, 3)):
            continue
        ponds.append((x, y, rad))
    props = [p for p in props if not any(math.hypot(p.x - a, p.y - b) < r + 0.5 for a, b, r in ponds)]
    un = random.Random(seed + 400)                        # undergrowth: bushes, ferns and brambles fill the forest floor (scenery only)
    for _ in range(9000):
        if len(props) >= w * h * 0.07 + w * h * 0.30:
            break
        x, y, k = 1.3 + un.random() * (w - 2.6), 1.3 + un.random() * (h - 2.6), un.random()
        if math.hypot(x - start[0], y - start[1]) < 1.6:
            continue
        if any(math.hypot(t.x - x, t.y - y) < t.r + 0.35 for t in near(x, y, 2)):
            continue
        if any(math.hypot(lx - x, ly - y) < 1.0 for lx, ly in lanterns) or any(math.hypot(x - a, y - b) < 1.4 for a, b, _ in glades):
            continue
        if any(math.hypot(x - a, y - b) < r + 0.3 for a, b, r in ponds):
            continue
        if any(abs(x - a) < 0.9 and abs(y - b) < 0.9 for a, b in trail_flat):
            continue
        props.append(Prop(x, y, un.random(), "bush" if k < 0.42 else "fern" if k < 0.78 else "bramble"))
    props.append(Prop(al[0], al[1], 0.5, "altar"))
    for a, b, kind in glades:
        props.append(Prop(a, b, 0.5, kind))                # the landmark stands in the middle of its glade
    # set pieces: signs that people were here. Placed last, with their own random stream, so trees and lanterns never move.
    sp, pieces, solids = random.Random(seed + 211), [], []
    plan = ["truck", "tent", "well", "truck", "scarecrow", "signpost", "crates", "scarecrow", "signpost", "crates"]
    rad = {"truck": 0.85, "tent": 0.6, "well": 0.5, "scarecrow": 0.22, "signpost": 0.2, "crates": 0.45}
    clear = {"truck": 1.5, "tent": 1.2, "well": 1.2, "scarecrow": 0.9, "signpost": 0.9, "crates": 1.0}
    for kind in plan:
        for _ in range(4000):
            x, y = 3 + sp.random() * (w - 6), 3 + sp.random() * (h - 6)
            if math.hypot(x - start[0], y - start[1]) < 6:
                continue
            if any(math.hypot(t.x - x, t.y - y) < clear[kind] + t.r for t in near(x, y, 3)):
                continue
            if any(math.hypot(x - a, y - b) < 3.6 for a, b, _ in glades) or math.hypot(x - al[0], y - al[1]) < 5:
                continue
            if any(math.hypot(lx - x, ly - y) < 2.6 for lx, ly in lanterns) or any(math.hypot(x - a, y - b) < r_ + 2.0 for a, b, r_ in ponds):
                continue
            if any(math.hypot(x - a, y - b) < 1.5 for a, b in trail_flat):
                continue
            if any(math.hypot(x - q[0], y - q[1]) < 7.0 for q in pieces):
                continue
            pieces.append((x, y, kind))
            break
    fires = []
    for x, y, kind in pieces:
        solids.append((x, y, rad[kind]))
        props.append(Prop(x, y, sp.random(), kind))
        if kind == "tent":                                 # a dead campfire beside the tent
            for _ in range(60):
                a = sp.random() * 6.283
                fx, fy = x + math.cos(a) * 1.6, y + math.sin(a) * 1.6
                if not any(math.hypot(t.x - fx, t.y - fy) < t.r + 0.5 for t in near(fx, fy, 2)):
                    props.append(Prop(fx, fy, 0.5, "campfire"))
                    fires.append((fx, fy))
                    break
    cleared = [(x, y, rad[k] + 0.7) for x, y, k in pieces] + [(a, b, 0.8) for a, b in fires]
    props = [p_ for p_ in props if p_.kind in ("truck", "tent", "well", "scarecrow", "signpost", "crates", "campfire", "altar") or not any(math.hypot(p_.x - a, p_.y - b) < r_ for a, b, r_ in cleared)]
    notes, flasks = [], []
    for _ in range(3000):                                  # six torn pages next to set pieces, four oil flasks scattered about
        if len(notes) >= 6:
            break
        if not pieces:
            break
        x0, y0, _k = pieces[len(notes) % len(pieces)]
        a = sp.random() * 6.283
        x, y = x0 + math.cos(a) * 1.5, y0 + math.sin(a) * 1.5
        if 2 < x < w - 2 and 2 < y < h - 2 and not any(math.hypot(t.x - x, t.y - y) < t.r + 0.5 for t in near(x, y, 2)) \
                and not any(math.hypot(x - sx_, y - sy_) < sr_ + 0.35 for sx_, sy_, sr_ in solids):
            notes.append((x, y))
    for _ in range(4000):
        if len(flasks) >= 4:
            break
        x, y = 3 + sp.random() * (w - 6), 3 + sp.random() * (h - 6)
        if math.hypot(x - start[0], y - start[1]) < 5 or any(math.hypot(t.x - x, t.y - y) < t.r + 0.6 for t in near(x, y, 2)):
            continue
        if any(math.hypot(x - sx_, y - sy_) < sr_ + 0.5 for sx_, sy_, sr_ in solids) or any(math.hypot(x - q[0], y - q[1]) < 9 for q in flasks):
            continue
        flasks.append((x, y))
    wellp = next(((x, y) for x, y, k in pieces if k == "well"), None)
    return Forest(w, h, trees, lanterns, props, start, grass, glades, ponds, trails, al, solids, notes, flasks, wellp)
