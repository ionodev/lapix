# -- Movements: how objects move by themselves, as their properties say. After behind.py -----------------------------
_movements, _movers = {}, {}                    # {name: [settings, ...]}, and {the number of a thing: its movement}
_MOVES = {"static": {}, "ball": {"speed": 40, "ways": [], "up": 0, "gravity": 0, "keeps": 1}, "path": {"speed": 30, "nodes": [], "loop": True, "turns_back": False}, "mouse": {"smooth": 0},
          "eight": {"speed": 40, "gain": 160, "loss": 240, "turns": True, "camera": True}, "race": {"speed": 60, "gain": 40, "loss": 30, "turning": 120},
          "platform": {"speed": 40, "gain": 200, "loss": 300, "gravity": 150, "jump": 60}, "circle": {"speed": 90, "radius": 20}, "vector": {"speed": 60, "yaw": 0, "up": 0, "gravity": 0},
          "chase": {"speed": 25, "goal": "Player", "near": 8}}
_MOVE_KEYS = {"up": ("up",), "down": ("down",), "left": ("left",), "right": ("right",), "jump": ("space",)}     # Settings of the application can change them
_STEP = 1 / 60


class _Mover:
    """How a thing moves: lapix.movement(thing). speed is what it has now, top the most it reaches, in units per second. gain and loss: how much faster and
    slower it gets each second. number: which of its movements, from 0. running: False after stop()."""

    def __init__(self, thing, kinds):
        self.thing, self.kinds, self.number = thing, kinds or [{"kind": "static"}], 0
        self.bounced = self.reached = self.ended = -9           # In which tick that happened last
        self.node = ""
        self.choose(0)

    def choose(self, number):
        """Another of its movements."""
        self.number = number = int(number) % len(self.kinds)
        given = self.kinds[number]
        self.kind = given.get("kind", "static")
        for name, usual in {"speed": 0, "gain": 0, "loss": 0, "turning": 0, "gravity": 0, "player": 1, **_MOVES[self.kind], **given}.items():
            setattr(self, name, usual)
        self.top, self.running, self.falling, self.start, self.at, self.waits, self.back = float(self.speed), given.get("running", True), 0.0, self.thing.position, 0, 0.0, False
        self.goal_node, self.round, self.way, self.nodes = None, 0.0, None, list(getattr(self, "nodes", ()))
        if self.kind in ("eight", "race", "platform"):
            self.speed = 0.0
        if self.kind in ("ball", "vector"):
            import random
            yaw = math.radians(random.choice(self.ways) if getattr(self, "ways", None) else getattr(self, "yaw", None) if self.kind == "vector" else random.uniform(0, 360))
            up = math.radians(self.up)
            self.way = [math.sin(yaw) * math.cos(up), math.sin(up), math.cos(yaw) * math.cos(up)]

    def next(self): self.choose(self.number + 1)
    def previous(self): self.choose(self.number - 1)
    def stop(self): self.running = False
    def go(self): self.running = True

    @property
    def stopped(self):
        return not self.running or self.kind == "static" or self.kind != "circle" and abs(self.speed) < 0.01 and not self.falling

    def set_speed(self, speed):
        self.speed = float(speed)
        self.top = max(self.top, abs(self.speed)) if self.kind in ("eight", "race", "platform") else self.speed

    def set_direction(self, yaw):
        """Where it goes: 0 is along z, 90 along x."""
        if self.way:
            flat = math.hypot(self.way[0], self.way[2]) or 1
            self.way[0], self.way[2] = math.sin(math.radians(yaw)) * flat, math.cos(math.radians(yaw)) * flat
        self.thing.yaw = yaw

    def reverse(self):
        """Back the way it came."""
        self.back = not self.back
        if self.way:
            self.way = [-part for part in self.way]
        elif self.kind == "path":
            self.at += 1 if self.back else -1
        else:
            self.speed = -self.speed

    def bounce(self, facing=None):
        """As from a wall. facing: the way the wall looks; without it, straight back."""
        self.bounced = _ticks
        if self.way:
            dot = sum(a * b for a, b in zip(self.way, facing)) if facing else 0
            self.way = [a - 2 * dot * b for a, b in zip(self.way, facing)] if facing else [-part for part in self.way]
        else:
            self.speed = -self.speed

    def go_to_node(self, name):
        """Along its path until the node of this name, and stops there."""
        self.goal_node, self.running = str(name), True

    def branch(self, name):
        """Goes on from the node of this name, as if it stood there."""
        for number, node in enumerate(self.nodes):
            if node.get("name") == name:
                self.start, self.at = tuple(a - b for a, b in zip(self.thing.position, node["at"])), number + 1

    # -- Each kind
    def _size(self):
        return max(self.thing.box[0], self.thing.box[2]) / 2

    def _free(self, way, far):
        """How far it can go: something solid stops it."""
        met = lapix.ray(self.thing.position, way, far + self._size(), ignore=self.thing)
        return (met, max(0.0, met.far - self._size())) if met else (None, far)

    def _walk(self, across, along, turns):
        """Over the ground with keys. across, along: from -1 to 1."""
        long = math.hypot(across, along)
        self.speed = min(self.top * min(1, long), self.speed + self.gain * _STEP) if long else max(0.0, self.speed - self.loss * _STEP)
        if long:
            turn = lapix.player.heading[0] if getattr(self, "camera", True) and lapix.player and not lapix.player.figure else _camera_turn() if getattr(self, "camera", True) else 0
            angle = math.atan2(across, along) + math.radians(turn)
            self.way = [math.sin(angle), 0, math.cos(angle)]
            if turns:
                self.thing.yaw = math.degrees(angle)
        if self.speed and self.way:
            met, far = self._free(self.way, self.speed * _STEP)
            if met:
                self.bounced = _ticks
            x, y, z = self.thing.position
            self.thing.position = x + self.way[0] * far, y, z + self.way[2] * far

    def _fall(self):
        x, y, z = self.thing.position
        half = self.thing.box[1] / 2 if self.thing.box else 0
        met = lapix.ray((x, y, z), (0, -1, 0), 1000, ignore=self.thing)
        self.on_ground = bool(met) and met.far <= half + 0.05 and self.falling <= 0
        if self.on_ground:
            self.falling = 0.0
            if _pressing("jump", True, player=self.player):
                self.falling, self.on_ground = float(self.jump), False
        else:
            self.falling -= self.gravity * _STEP
        fall = self.falling * _STEP
        if fall < 0 and met:
            fall = max(fall, half - met.far)
        self.thing.y = y + fall

    def _tick(self):
        if not self.running or self.kind == "static":
            return
        thing, kind = self.thing, self.kind
        if kind in ("ball", "vector"):
            if self.gravity:                                    # It falls in a curve
                move = [part * self.speed for part in self.way]
                move[1] -= self.gravity * _STEP
                self.speed = math.sqrt(sum(part * part for part in move)) or 1e-6
                self.way = [part / self.speed for part in move]
            met, far = self._free(self.way, self.speed * _STEP) if kind == "ball" else (None, self.speed * _STEP)
            thing.position = tuple(a + b * far for a, b in zip(thing.position, self.way))
            if met:
                self.bounce(met.facing)
                self.speed *= self.keeps
                self.hit_thing = met.thing
        elif kind == "path":
            self._along()
        elif kind == "mouse":
            met = lapix.under_mouse(ignore=thing)
            if met:
                x, _, z = met.place
                part = 1 if not self.smooth else min(1, _STEP * 60 / (1 + self.smooth))
                thing.position = thing.x + (x - thing.x) * part, thing.y, thing.z + (z - thing.z) * part
        elif kind == "eight":
            self._walk(_pressing("right", player=self.player) - _pressing("left", player=self.player), _pressing("up", player=self.player) - _pressing("down", player=self.player), self.turns)
        elif kind == "platform":
            self._walk(_pressing("right", player=self.player) - _pressing("left", player=self.player), _pressing("up", player=self.player) - _pressing("down", player=self.player), True)
            self._fall()
        elif kind == "race":
            gas = _pressing("up", player=self.player) - _pressing("down", player=self.player)
            self.speed = max(-self.top / 3, min(self.top, self.speed + (self.gain if gas > 0 else -self.gain * 2 if gas < 0 else 0) * _STEP))
            if not gas:
                self.speed = math.copysign(max(0.0, abs(self.speed) - self.loss * _STEP), self.speed)
            thing.yaw += (_pressing("right", player=self.player) - _pressing("left", player=self.player)) * self.turning * _STEP * max(-1, min(1, self.speed / (self.top * 0.3 or 1)))
            turn, sign = math.radians(thing.yaw), 1 if self.speed >= 0 else -1
            way = math.sin(turn) * sign, 0, math.cos(turn) * sign
            met, far = self._free(way, abs(self.speed) * _STEP)
            if met:
                self.speed, self.bounced = 0.0, _ticks
            thing.position = thing.x + way[0] * far, thing.y, thing.z + way[2] * far
        elif kind == "circle":
            self.round += math.radians(self.speed) * _STEP * (-1 if self.back else 1)
            x, y, z = self.start
            thing.position = x + math.sin(self.round) * self.radius, y, z + (math.cos(self.round) - 1) * self.radius
        elif kind == "chase":
            goal = lapix.player if self.goal == "Player" else next(iter(Things(self.goal)), None)
            if goal and goal is not thing:
                gx, gy, gz = goal.position
                far = math.hypot(gx - thing.x, gz - thing.z)
                if far > self.near:
                    thing.face(gx, gz)
                    way = (gx - thing.x) / far, 0, (gz - thing.z) / far
                    met, step = self._free(way, min(self.speed * _STEP, far - self.near))
                    thing.position = thing.x + way[0] * step, thing.y, thing.z + way[2] * step

    def _along(self):
        if self.waits > 0:
            self.waits -= _STEP
            return
        places = [(0, 0, 0), *(node["at"] for node in self.nodes)]          # From where it began
        if not 0 <= self.at < len(places):
            self.ended = _ticks
            if self.reverse_at_end():
                return
            if not self.loop:
                self.running = False
                return
            self.at = len(places) - 1 if self.back else 0
        goal = tuple(a + b for a, b in zip(self.start, places[self.at]))
        node = self.nodes[self.at - 1] if self.at else {}
        speed = float(node.get("speed") or self.speed)
        now = self.thing.position
        far, step = math.dist(now, goal), speed * _STEP
        if far > step:
            self.thing.position = tuple(a + (b - a) * step / far for a, b in zip(now, goal))
            return
        self.thing.position = goal
        if self.at:
            self.reached, self.node, self.waits = _ticks, node.get("name", ""), float(node.get("pause") or 0)
            if self.goal_node and self.node == self.goal_node:
                self.running, self.goal_node = False, None
        self.at += -1 if self.back else 1

    def reverse_at_end(self):
        turn = self.kinds[self.number].get("turns_back", False)
        if turn:
            self.back = not self.back
            self.at += -2 if self.back else 2
        return turn


def _camera_turn():
    camera = Things("Camera")[0]
    (x, _, z), (a, _, b) = camera.position, camera.target
    return math.degrees(math.atan2(a - x, b - z))


def _pressing(way, once=False):
    """Whether a key of the player, or the same on a gamepad, is held."""
    if lapix.players[1].ignored:
        return 0
    keys = _MOVE_KEYS[way]
    if once:
        return int(any(_key_pressed(key) for key in keys) or way == "jump" and _pad_pressed("a"))
    return int(any(_key_down(key) for key in keys) or lapix.pad.down(way if way != "jump" else "a"))


def _movement(thing):
    """How this thing moves, see _Mover: .speed, .stop(), .go(), .reverse(), .bounce(), .choose(1), .stopped, ..."""
    found = _movers.get(thing.id)
    if found is None:
        found = _movers[thing.id] = _Mover(thing, _movements.get(thing.name))
    return found


def _start_movements(all_, keys=None):
    """After the rules were read: {name: [settings, ...]}"""
    _movements.update(all_)
    _MOVE_KEYS.update({way: (key,) if isinstance(key, str) else tuple(key) for way, key in (keys or {}).items() if key})


def _move_all():
    here = set()
    for name in _movements:
        for thing in Things(name):
            here.add(thing.id)
            _movement(thing)._tick()
    if len(_movers) > 2 * len(here) + 50:                       # Those that are gone
        for number in [n for n, mover in _movers.items() if n not in here and not mover.thing.exists]:
            del _movers[number]


lapix.movement, lapix._start_movements = _movement, _start_movements
