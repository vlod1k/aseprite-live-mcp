"""Authored pixel-art tool arguments. No raster files are generated here."""

import math

TRIALS = {
    "sword": (32, 32, 1),
    "knight": (64, 64, 1),
    "walk": (64, 64, 8),
    "attack": (64, 64, 6),
    "dungeon": (64, 64, 1),
    "items": (100, 40, 1),
    "fire": (32, 32, 8),
}
P = {
    "ink": "#171d32ff",
    "shadow": "#35425eff",
    "steel": "#7289a3ff",
    "light": "#b8d5dfff",
    "white": "#f5eedbff",
    "wine": "#623242ff",
    "red": "#a14b51ff",
    "rose": "#de7a64ff",
    "brown": "#714b3cff",
    "goldshade": "#9b6039ff",
    "gold": "#dfae62ff",
    "paper": "#f1d9a0ff",
    "green": "#52806aff",
    "leaf": "#97b56cff",
    "blue": "#4da6b1ff",
    "stone": "#626878ff",
    "stone_light": "#87909aff",
    "mortar": "#343b4bff",
    "orange": "#ed7139ff",
    "flame": "#ffbf57ff",
    "core": "#fff0a0ff",
    "purple": "#8570a7ff",
    "clear": "#00000000",
    "ember": "#a83f2dff",
}


class Brush:
    def __init__(self, x=0, y=0):
        self.ops = []
        self.x = x
        self.y = y

    def rect(self, x, y, w, h, c):
        self.ops.append(
            {
                "kind": "rectangle",
                "x": x + self.x,
                "y": y + self.y,
                "width": w,
                "height": h,
                "color": P[c],
            }
        )

    def ellipse(self, x, y, w, h, c):
        self.ops.append(
            {
                "kind": "ellipse",
                "x": x + self.x,
                "y": y + self.y,
                "width": w,
                "height": h,
                "color": P[c],
            }
        )

    def poly(self, points, c):
        self.ops.append(
            {
                "kind": "polygon",
                "x": 0,
                "y": 0,
                "points": [[round(x + self.x), round(y + self.y)] for x, y in points],
                "color": P[c],
            }
        )

    def line(self, x, y, x2, y2, c):
        self.ops.append(
            {
                "kind": "line",
                "x": round(x + self.x),
                "y": round(y + self.y),
                "x2": round(x2 + self.x),
                "y2": round(y2 + self.y),
                "color": P[c],
            }
        )


def sword(b, stage):
    b.poly([(8, 22), (10, 24), (26, 8), (28, 3), (23, 5), (7, 21)], "ink")
    b.poly([(10, 21), (11, 22), (25, 8), (26, 5), (24, 6), (9, 20)], "steel")
    b.poly([(3, 27), (5, 29), (12, 22), (10, 20)], "ink")
    b.line(5, 27, 10, 22, "wine")
    b.poly([(6, 18), (8, 17), (16, 25), (15, 27), (12, 24), (9, 21)], "ink")
    b.poly([(7, 18), (8, 18), (15, 25), (14, 25)], "gold")
    b.ellipse(2, 27, 4, 4, "goldshade")
    if stage >= 1:
        b.poly([(10, 20), (11, 21), (25, 7), (26, 5), (24, 6)], "light")
        b.line(12, 21, 24, 9, "shadow")
        b.line(5, 27, 9, 23, "red")
    if stage >= 2:
        b.line(12, 18, 22, 8, "steel")
        b.line(7, 18, 14, 25, "paper")
        b.line(4, 26, 6, 28, "goldshade")
        b.line(7, 23, 9, 25, "goldshade")


def knight(b, stage, frame=0, mode="idle"):
    stride = 0
    llift = rlift = bob = 0
    if mode == "walk" and stage >= 1:
        stride = [-5, -3, 0, 3, 5, 3, 0, -3][frame]
        llift = [0, 0, 0, 0, 0, 2, 4, 2][frame]
        rlift = [0, 2, 4, 2, 0, 0, 0, 0][frame]
    if mode == "walk" and stage >= 2:
        bob = [0, 1, 0, -1, 0, 1, 0, -1][frame]
    if mode == "attack" and stage >= 2:
        bob = [0, 0, 1, 2, 1, 0][frame]
    b.poly([(25, 24), (39, 25), (46, 49), (19, 49)], "ink")
    b.poly([(26, 26), (38, 26), (43, 47), (21, 47)], "wine")
    for x, shift, lift in ((27, stride, llift), (36, -stride, rlift)):
        foot = x + shift
        front = 27 if mode != "walk" or frame < 4 else 36
        b.poly([(x - 3, 41), (x + 5, 41), (foot + 4, 54 - lift), (foot - 4, 54 - lift)], "ink")
        b.poly(
            [(x - 1, 43), (x + 3, 43), (foot + 2, 53 - lift), (foot - 2, 53 - lift)],
            "shadow" if stage >= 3 and x != front else "steel",
        )
        b.poly(
            [
                (foot - 4, 52 - lift),
                (foot + 4, 52 - lift),
                (foot + 6, 57 - lift),
                (foot - 5, 57 - lift),
            ],
            "ink",
        )
        b.rect(foot - 3, 53 - lift, 7, 3, "shadow")
        if stage >= 1:
            b.line(x, 44, foot, 51 - lift, "steel" if stage >= 3 and x != front else "light")
        if stage >= 3 and x == front:
            b.line(foot - 2, 53 - lift, foot + 3, 53 - lift, "steel")
    b.poly(
        [
            (25, 27 + bob),
            (39, 27 + bob),
            (44, 36 + bob),
            (40, 44 + bob),
            (24, 44 + bob),
            (21, 36 + bob),
        ],
        "ink",
    )
    b.poly(
        [
            (26, 28 + bob),
            (38, 28 + bob),
            (41, 36 + bob),
            (37, 42 + bob),
            (26, 42 + bob),
            (24, 35 + bob),
        ],
        "steel",
    )
    b.rect(25, 41 + bob, 15, 4, "brown")
    b.ellipse(19, 27 + bob, 11, 12, "ink")
    b.ellipse(20, 28 + bob, 9, 9, "steel")
    b.ellipse(36, 27 + bob, 11, 12, "ink")
    b.ellipse(37, 28 + bob, 9, 9, "steel")
    b.poly(
        [
            (26, 11 + bob),
            (31, 8 + bob),
            (38, 10 + bob),
            (42, 15 + bob),
            (41, 25 + bob),
            (35, 29 + bob),
            (26, 25 + bob),
            (24, 18 + bob),
        ],
        "ink",
    )
    b.poly(
        [
            (27, 12 + bob),
            (32, 10 + bob),
            (37, 12 + bob),
            (40, 16 + bob),
            (39, 24 + bob),
            (34, 26 + bob),
            (27, 23 + bob),
            (26, 17 + bob),
        ],
        "steel",
    )
    b.rect(27, 18 + bob, 13, 3, "ink")
    if stage >= 1:
        b.poly(
            [(34, 12 + bob), (39, 16 + bob), (39, 24 + bob), (35, 26 + bob), (35, 21 + bob)],
            "shadow",
        )
        b.poly(
            [(27, 13 + bob), (31, 11 + bob), (34, 13 + bob), (32, 16 + bob), (27, 16 + bob)],
            "light",
        )
        b.rect(27, 18 + bob, 13, 3, "ink")
        b.poly(
            [(27, 29 + bob), (32, 30 + bob), (32, 39 + bob), (27, 41 + bob), (25, 35 + bob)],
            "light",
        )
        b.poly(
            [(34, 30 + bob), (38, 29 + bob), (40, 35 + bob), (37, 40 + bob), (34, 39 + bob)],
            "shadow",
        )
        b.ellipse(21, 29 + bob, 6, 3, "light")
        b.line(23, 39 + bob, 22, 46, "red")
    weapon_start = len(b.ops)
    hand = (44, 36 + bob)
    tip = (51, 13 + bob)
    if mode == "attack" and stage >= 1:
        hand, tip = [
            ((43, 35), (50, 13)),
            ((37, 25), (23, 7)),
            ((39, 24), (30, 4)),
            ((45, 34), (61, 30)),
            ((43, 41), (56, 53)),
            ((43, 36), (49, 20)),
        ][frame]
    b.poly(
        [(40, 31 + bob), (44, 31 + bob), (hand[0] + 2, hand[1] + 2), (hand[0] - 2, hand[1] + 3)],
        "ink",
    )
    dx, dy = tip[0] - hand[0], tip[1] - hand[1]
    length = math.hypot(dx, dy)
    nx, ny = -dy / length, dx / length
    b.poly(
        [
            (hand[0] - nx * 3, hand[1] - ny * 3),
            (hand[0] + nx * 3, hand[1] + ny * 3),
            (tip[0] + nx, tip[1] + ny),
            tip,
            (tip[0] - nx, tip[1] - ny),
        ],
        "ink",
    )
    b.poly([(hand[0] - nx, hand[1] - ny), (hand[0] + nx, hand[1] + ny), tip], "light")
    b.line(hand[0] - nx * 4, hand[1] - ny * 4, hand[0] + nx * 4, hand[1] + ny * 4, "gold")
    b.ellipse(hand[0] - 2, hand[1], 5, 5, "brown")
    if stage >= 3 and mode == "attack" and frame in (1, 2):
        weapon = b.ops[weapon_start:]
        # Insert weapon behind helmet, leaving the face and its volume unobscured.
        head_start = next(
            i for i, op in enumerate(b.ops) if op.get("points", [None])[0] == [26, 11 + bob]
        )
        b.ops[head_start:] = weapon + b.ops[head_start:weapon_start]
    b.poly(
        [
            (13, 31 + bob),
            (20, 28 + bob),
            (27, 31 + bob),
            (26, 43 + bob),
            (20, 49 + bob),
            (14, 43 + bob),
        ],
        "ink",
    )
    b.poly(
        [
            (15, 32 + bob),
            (20, 30 + bob),
            (25, 32 + bob),
            (24, 42 + bob),
            (20, 46 + bob),
            (16, 42 + bob),
        ],
        "red",
    )
    if stage >= 1:
        b.poly([(20, 31 + bob), (24, 33 + bob), (23, 42 + bob), (20, 45 + bob)], "wine")
        b.line(16, 33 + bob, 16, 40 + bob, "rose")
    if stage >= 2:
        # Visor is drawn over a wind-up blade, making the weapon pass behind the head.
        b.rect(27, 18 + bob, 13, 3, "ink")
        b.rect(32, 18 + bob, 2, 7, "light")
        b.line(28, 19 + bob, 30, 19 + bob, "gold")
        b.line(35, 19 + bob, 37, 19 + bob, "gold")
        b.line(28, 23 + bob, 30, 23 + bob, "shadow")
        b.line(36, 23 + bob, 37, 23 + bob, "shadow")
        b.poly(
            [
                (31, 10 + bob),
                (31, 5 + bob),
                (34, 4 + bob),
                (37, 6 + bob),
                (34, 7 + bob),
                (34, 10 + bob),
            ],
            "red",
        )
        b.line(31, 5 + bob, 33, 5 + bob, "rose")
        b.line(27, 28 + bob, 31, 29 + bob, "gold")
        b.line(34, 29 + bob, 38, 28 + bob, "goldshade")
        b.rect(31, 42 + bob, 4, 3, "gold")
        b.rect(32, 43 + bob, 2, 1, "ink")
        b.poly(
            [
                (19, 34 + bob),
                (21, 34 + bob),
                (21, 37 + bob),
                (23, 37 + bob),
                (20, 43 + bob),
                (17, 37 + bob),
                (19, 37 + bob),
            ],
            "gold",
        )


def tiles(b, stage):
    for tile in range(16):
        x, y = tile % 4 * 16, tile // 4 * 16
        b.rect(x, y, 16, 16, "mortar")
        if tile < 4:
            b.rect(x + 1, y + 1, 14, 14, "stone")
        elif tile < 8:
            b.rect(x + 1, y + 1, 14, 14, "stone")
            b.rect(x, y, 16, 7, "shadow")
        elif tile < 12:
            b.rect(x + 1, y + 1, 14, 14, "stone")
            b.rect(x, y, 16, 6, "shadow")
            b.rect(x, y, 6, 16, "shadow")
        elif tile == 12:
            b.ellipse(x + 3, y + 1, 10, 14, "ink")
            b.ellipse(x + 4, y + 2, 8, 11, "steel")
        elif tile == 13:
            b.rect(x + 1, y + 1, 14, 14, "stone")
            b.line(x + 3, y + 2, x + 10, y + 13, "mortar")
        elif tile == 14:
            b.rect(x + 1, y + 1, 14, 14, "stone")
            b.ellipse(x + 3, y + 5, 5, 4, "shadow")
            b.ellipse(x + 8, y + 9, 4, 3, "shadow")
        else:
            b.rect(x + 1, y + 1, 14, 14, "stone")
            b.rect(x + 3, y, 10, 14, "ink")
            b.rect(x + 4, y + 1, 8, 13, "brown")
        if stage >= 1 and tile < 12:
            if tile < 4:
                b.line(x, y + 8, x + 15, y + 8, "mortar")
                b.line(x + 8, y, x + 8, y + 7, "mortar")
                b.line(x + 4, y + 9, x + 4, y + 15, "mortar")
                b.line(x + 2, y + 2, x + 6, y + 2, "stone_light")
                b.line(x + 10, y + 2, x + 13, y + 2, "stone_light")
                b.line(x + 6, y + 10, x + 12, y + 10, "stone_light")
            else:
                b.line(x + 1, y + 1, x + 14, y + 1, "light")
                b.line(x + 8, y, x + 8, y + 5, "mortar")
                b.line(x + 1, y + 5, x + 14, y + 5, "ink")
        if stage >= 2 and tile < 4:
            if tile == 1:
                b.line(x + 10, y + 4, x + 12, y + 6, "mortar")
                b.line(x + 12, y + 6, x + 11, y + 7, "mortar")
            if tile == 2:
                b.rect(x + 10, y + 12, 3, 2, "stone_light")
            if tile == 3:
                b.line(x + 6, y + 11, x + 8, y + 13, "mortar")
        if stage >= 2 and 4 <= tile < 12:
            edges = {4: "n", 5: "s", 6: "w", 7: "e", 8: "nw", 9: "ne", 10: "sw", 11: "se"}[tile]
            b.rect(x, y, 16, 16, "mortar")
            b.rect(x + 1, y + 1, 14, 14, "stone")
            for edge in edges:
                if edge in "ns":
                    yy = y + (0 if edge == "n" else 10)
                    b.rect(x, yy, 16, 6, "shadow")
                    b.line(x + 1, yy + 1, x + 14, yy + 1, "light")
                    b.line(x + 1, yy + 4, x + 14, yy + 4, "steel")
                    b.line(x + 8, yy, x + 8, yy + 5, "mortar")
                else:
                    xx = x + (0 if edge == "w" else 10)
                    b.rect(xx, y, 6, 16, "shadow")
                    b.line(xx + 1, y + 1, xx + 1, y + 14, "light")
                    b.line(xx + 4, y + 1, xx + 4, y + 14, "steel")
                    b.line(xx, y + 8, xx + 5, y + 8, "mortar")


def items(b, stage):
    for item in range(10):
        q = Brush(item % 5 * 20, item // 5 * 20)
        if item == 0:
            q.rect(7, 3, 6, 6, "ink")
            q.ellipse(3, 7, 14, 12, "ink")
            q.ellipse(5, 8, 10, 9, "red")
            q.rect(8, 3, 4, 3, "brown")
        elif item == 1:
            q.ellipse(2, 2, 10, 10, "ink")
            q.ellipse(3, 3, 8, 8, "gold")
            q.ellipse(5, 5, 4, 4, "clear")
            q.poly([(9, 9), (11, 8), (17, 15), (15, 18)], "gold")
            q.rect(12, 14, 3, 3, "gold")
        elif item == 2:
            q.ellipse(3, 11, 14, 7, "ink")
            q.ellipse(4, 11, 12, 5, "gold")
            q.ellipse(3, 7, 14, 7, "ink")
            q.ellipse(4, 7, 12, 5, "gold")
            q.ellipse(4, 3, 12, 7, "gold")
        elif item == 3:
            q.rect(4, 3, 12, 15, "goldshade")
            q.rect(5, 4, 10, 13, "paper")
            q.ellipse(2, 2, 7, 5, "paper")
            q.ellipse(11, 14, 7, 5, "paper")
        elif item == 4:
            q.poly([(4, 17), (6, 18), (15, 3), (13, 2)], "brown")
            q.poly([(5, 4), (12, 2), (17, 6), (15, 12), (9, 10), (10, 7)], "ink")
            q.poly([(6, 5), (12, 4), (15, 6), (14, 10), (10, 8)], "steel")
        elif item == 5:
            q.poly([(10, 1), (17, 7), (14, 16), (10, 19), (4, 15), (2, 7)], "ink")
            q.poly([(10, 3), (15, 7), (12, 15), (10, 17), (6, 14), (4, 7)], "blue")
        elif item == 6:
            q.poly([(3, 4), (13, 2), (17, 5), (17, 16), (7, 18), (3, 15)], "ink")
            q.poly([(5, 5), (13, 4), (15, 6), (15, 14), (7, 16), (5, 14)], "purple")
        elif item == 7:
            q.poly(
                [(6, 2), (14, 2), (13, 11), (18, 14), (17, 18), (5, 18), (3, 15), (6, 10)], "ink"
            )
            q.poly(
                [(7, 3), (12, 3), (11, 12), (16, 15), (15, 16), (6, 16), (5, 14), (8, 10)], "brown"
            )
        elif item == 8:
            q.ellipse(2, 8, 16, 10, "ink")
            q.poly([(4, 11), (5, 6), (8, 3), (13, 4), (16, 9), (16, 13)], "green")
            q.poly([(7, 11), (9, 6), (12, 5), (14, 10)], "leaf")
        else:
            q.poly([(5, 4), (10, 2), (15, 4), (15, 12), (10, 18), (5, 12)], "ink")
            q.poly([(6, 5), (10, 4), (14, 5), (13, 11), (10, 15), (7, 11)], "steel")
        if stage >= 1:
            if item == 0:
                q.ellipse(6, 9, 3, 4, "white")
                q.line(8, 15, 12, 15, "wine")
            elif item == 1:
                q.line(4, 4, 7, 4, "paper")
                q.line(11, 11, 15, 15, "goldshade")
            elif item == 2:
                q.ellipse(6, 4, 8, 2, "paper")
            elif item == 3:
                q.line(6, 5, 12, 5, "white")
            elif item == 4:
                q.poly([(7, 5), (12, 4), (14, 6), (12, 8)], "light")
            elif item == 5:
                q.poly([(10, 3), (4, 7), (9, 9)], "light")
                q.poly([(10, 17), (9, 9), (15, 7)], "shadow")
            elif item == 6:
                q.rect(6, 5, 2, 9, "blue")
            elif item == 7:
                q.line(7, 4, 7, 9, "goldshade")
            elif item == 8:
                q.line(7, 8, 9, 5, "paper")
            else:
                q.poly([(7, 6), (10, 5), (10, 13), (8, 11)], "light")
        if stage >= 2:
            if item == 0:
                q.line(7, 6, 12, 6, "gold")
                q.line(12, 10, 13, 12, "rose")
            elif item == 1:
                q.poly([(12, 13), (14, 12), (18, 15), (16, 18)], "gold")
                q.rect(14, 15, 2, 2, "clear")
            elif item == 2:
                q.line(9, 6, 11, 6, "goldshade")
                q.line(10, 5, 10, 8, "goldshade")
            elif item == 3:
                for yy, ww in ((8, 7), (10, 5), (12, 6)):
                    q.line(7, yy, 7 + ww, yy, "goldshade")
            elif item == 4:
                q.line(6, 5, 7, 8, "white")
                q.line(13, 10, 8, 17, "goldshade")
            elif item == 5:
                q.line(10, 3, 10, 8, "white")
                q.line(4, 7, 15, 7, "blue")
            elif item == 6:
                q.rect(11, 8, 5, 4, "gold")
                q.rect(12, 9, 2, 2, "goldshade")
                q.line(8, 15, 14, 13, "paper")
            elif item == 7:
                q.line(7, 5, 12, 5, "gold")
                q.line(6, 14, 14, 14, "goldshade")
            elif item == 8:
                q.poly([(8, 12), (3, 8), (3, 5), (7, 7), (10, 13)], "green")
                q.poly([(10, 13), (12, 6), (16, 4), (16, 9)], "leaf")
                q.line(10, 8, 10, 16, "goldshade")
            else:
                q.poly([(9, 7), (11, 7), (11, 9), (13, 9), (10, 13), (7, 9), (9, 9)], "gold")
        b.ops.extend(q.ops)


def fire(b, stage, frame):
    sway = [0, 1, 2, 1, 0, -1, -2, -1][frame]
    if stage >= 2:
        tip_y = [4, 5, 3, 4, 2, 4, 6, 5][frame]
        left_y = [10, 8, 11, 13, 12, 10, 9, 11][frame]
        right_y = [13, 15, 17, 14, 12, 11, 14, 15][frame]
    else:
        tip_y, left_y, right_y = 3, 10, 13
    b.poly(
        [
            (6, 27),
            (5, 22),
            (8, 17),
            (9, left_y),
            (13, 15),
            (16 + sway, tip_y),
            (20, 11),
            (21, 17),
            (25, right_y),
            (25, 22),
            (27, 26),
            (23, 30),
            (10, 30),
        ],
        "orange",
    )
    if stage >= 1:
        b.poly(
            [(9, 26), (11, 19), (14, 22), (17 + sway, 10), (19, 19), (22, 24), (21, 28), (12, 29)],
            "flame",
        )
    if stage >= 2:
        top = 19 + [1, 0, -1, -2, 0, 1, 2, 1][frame]
        b.poly([(12, 27), (14, 23), (15, top), (18, 23), (20, 27), (17, 29), (14, 29)], "core")


def finish(b, name, frame):
    if name == "sword":
        b.line(22, 9, 26, 5, "white")
        b.line(12, 21, 19, 14, "steel")
        b.rect(3, 28, 2, 2, "gold")
        b.rect(3, 28, 1, 1, "paper")
        b.line(6, 24, 8, 26, "wine")
    elif name in ("knight", "walk", "attack"):
        bob = (
            [0, 1, 0, -1, 0, 1, 0, -1][frame]
            if name == "walk"
            else ([0, 0, 1, 2, 1, 0][frame] if name == "attack" else 0)
        )
        b.poly([(28, 37 + bob), (32, 39 + bob), (31, 41 + bob), (28, 40 + bob)], "steel")
        b.line(27, 30 + bob, 27, 33 + bob, "white")
        b.line(25, 34 + bob, 25, 36 + bob, "light")
        b.line(16, 32 + bob, 19, 31 + bob, "gold")
        b.line(35, 12 + bob, 38, 15 + bob, "steel")
        if name == "attack" and frame == 3:
            b.ops.append(
                {
                    "kind": "path",
                    "x": 0,
                    "y": 0,
                    "points": [[54, 20], [59, 24], [62, 31], [60, 38]],
                    "color": P["gold"],
                }
            )
        if name == "attack" and frame == 4:
            b.line(59, 42, 57, 48, "goldshade")
    elif name == "dungeon":
        for tile in range(4):
            x = tile * 16
            y = 0
            b.line(x + 2, y + 2, x + 6, y + 2, "stone")
            b.line(x + 10, y + 2, x + 13, y + 2, "stone")
            b.line(x + 6, y + 10, x + 12, y + 10, "stone")
            b.line(x + 2 + tile, y + 3, x + 4 + tile, y + 3, "stone_light")
            b.line(x + 9, y + 10 + tile % 2, x + 11 + tile % 3, y + 10 + tile % 2, "stone_light")
        b.line(5, 52, 5, 58, "light")
        b.ellipse(4, 50, 8, 4, "light")
        b.line(7, 54, 8, 60, "shadow")
        b.line(55, 50, 55, 60, "goldshade")
        b.line(58, 50, 58, 60, "goldshade")
        b.rect(58, 56, 2, 2, "gold")
        b.line(52, 49, 59, 49, "gold")
    elif name == "items":
        for item in range(10):
            q = Brush(item % 5 * 20, item // 5 * 20)
            if item == 0:
                q.rect(8, 9, 2, 1, "white")
                q.line(7, 6, 7, 8, "shadow")
            elif item == 1:
                q.line(4, 3, 7, 3, "white")
                q.line(10, 11, 13, 14, "paper")
            elif item == 2:
                q.line(6, 12, 12, 12, "goldshade")
                q.line(5, 9, 6, 9, "paper")
            elif item == 3:
                q.ellipse(4, 3, 3, 2, "goldshade")
                q.line(12, 16, 15, 16, "goldshade")
            elif item == 4:
                q.poly([(12, 8), (14, 7), (14, 10), (11, 9)], "shadow")
                q.line(11, 7, 12, 7, "white")
            elif item == 5:
                q.line(10, 8, 12, 13, "blue")
                q.line(5, 7, 7, 5, "white")
            elif item == 6:
                q.line(8, 4, 12, 3, "paper")
                q.rect(12, 9, 1, 1, "white")
            elif item == 7:
                q.line(7, 16, 14, 16, "ink")
                q.line(13, 13, 15, 15, "goldshade")
            elif item == 8:
                q.line(8, 13, 12, 13, "gold")
                q.line(5, 7, 7, 9, "leaf")
            else:
                q.line(7, 5, 10, 4, "white")
                q.line(12, 10, 11, 13, "shadow")
            b.ops.extend(q.ops)
    elif name == "fire":
        b.poly([(7, 27), (10, 29), (14, 29), (12, 30), (10, 30)], "ember")
        b.poly([(21, 28), (25, 26), (24, 29), (22, 30), (19, 30)], "ember")
        b.line(11, 21, 12, 18 + (frame % 3), "flame")
        if frame in (2, 6):
            b.rect(6 + (frame % 3), 8 + (frame // 3), 1, 2, "flame")


def build(name, stage, frame=0):
    width, height, _ = TRIALS[name]
    b = Brush()
    b.rect(0, 0, width, height, "clear")
    if name == "sword":
        sword(b, stage)
    elif name in ("knight", "walk", "attack"):
        knight(b, stage, frame, {"knight": "idle", "walk": "walk", "attack": "attack"}[name])
    elif name == "dungeon":
        tiles(b, stage)
    elif name == "items":
        items(b, stage)
    else:
        fire(b, stage, frame)
    if stage >= 3:
        finish(b, name, frame)
    return b.ops
