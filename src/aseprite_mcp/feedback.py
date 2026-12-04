"""Bounded observations and explicitly fallible pixel-art heuristics, no edits."""

import heapq
import itertools
from array import array
from collections import Counter

from PIL import Image, ImageDraw

from .animation import compare


def checked(image, alpha_threshold=1):
    if not 1 <= alpha_threshold <= 255 or image.width * image.height > 262144:
        raise ValueError("Analysis limit: 262144 pixels; alpha_threshold 1..255")
    return image.convert("RGBA")


def rgba_hex(p):
    return "#" + "".join(f"{v:02x}" for v in p)


def flat(image):
    return getattr(image, "get_flattened_data", image.getdata)()


def luminance(rgb):
    linear = [
        v / 255 / 12.92 if v / 255 <= 0.04045 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in rgb
    ]
    return sum(a * b for a, b in zip(linear, (0.2126, 0.7152, 0.0722), strict=True))


def groups(pixels, width, height, threshold, exact=False):
    seen = bytearray(len(pixels))
    count = small_count = 0
    largest = []
    small = []
    for start, p in enumerate(pixels):
        if seen[start] or p[3] < threshold:
            continue
        queue = array("I", [start])
        seen[start] = 1
        head = 0
        left = right = start % width
        top = bottom = start // width
        while head < len(queue):
            at = queue[head]
            head += 1
            x, y = at % width, at // width
            left = min(left, x)
            right = max(right, x)
            top = min(top, y)
            bottom = max(bottom, y)
            neighbors = []
            if x:
                neighbors.append(at - 1)
            if x + 1 < width:
                neighbors.append(at + 1)
            if y:
                neighbors.append(at - width)
            if y + 1 < height:
                neighbors.append(at + width)
            for other in neighbors:
                if (
                    not seen[other]
                    and pixels[other][3] >= threshold
                    and (not exact or pixels[other] == p)
                ):
                    seen[other] = 1
                    queue.append(other)
        count += 1
        record = {"pixels": len(queue), "bounds": [left, top, right + 1, bottom + 1]}
        if exact:
            record["color"] = rgba_hex(p)
        heapq.heappush(largest, (len(queue), count, record))
        if len(largest) > 64:
            heapq.heappop(largest)
        if len(queue) <= 2:
            small_count += 1
            if len(small) < 128:
                small.append(record)
    return {
        "count": count,
        "largest": [r for _, _, r in sorted(largest, reverse=True)],
        "largest_limit": 64,
        "small_candidates": small,
        "small_count": small_count,
    }


def analyze(image, alpha_threshold=1):
    image = checked(image, alpha_threshold)
    pixels = list(flat(image))
    width, height = image.size
    occupied = [i for i, p in enumerate(pixels) if p[3] >= alpha_threshold]
    palette = Counter(p for p in pixels if p[3] >= alpha_threshold)
    bounds = None
    centroid = None
    perimeter = 0
    if occupied:
        xs = [i % width for i in occupied]
        ys = [i // width for i in occupied]
        bounds = [min(xs), min(ys), max(xs) + 1, max(ys) + 1]
        centroid = {"x": sum(xs) / len(xs) + 0.5, "y": sum(ys) / len(ys) + 0.5}
        for i in occupied:
            x, y = i % width, i // width
            perimeter += x == 0 or pixels[i - 1][3] < alpha_threshold
            perimeter += x + 1 == width or pixels[i + 1][3] < alpha_threshold
            perimeter += y == 0 or pixels[i - width][3] < alpha_threshold
            perimeter += y + 1 == height or pixels[i + width][3] < alpha_threshold
    frequent = palette.most_common(32)
    ls = [luminance(c[:3]) for c, _ in frequent]
    ratios = [
        (max(a, b) + 0.05) / (min(a, b) + 0.05) for i, a in enumerate(ls) for b in ls[i + 1 :]
    ]
    components = groups(pixels, width, height, alpha_threshold)
    clusters = groups(pixels, width, height, alpha_threshold, True)
    for group in (components, clusters):
        group.pop("small_candidates")
        group.pop("small_count")
    return {
        "classification": "observation",
        "width": width,
        "height": height,
        "alpha_threshold": alpha_threshold,
        "alpha": {
            "transparent": sum(p[3] == 0 for p in pixels),
            "partial": sum(0 < p[3] < 255 for p in pixels),
            "opaque": sum(p[3] == 255 for p in pixels),
        },
        "silhouette": {
            "pixels": len(occupied),
            "coverage": len(occupied) / len(pixels),
            "bounds": bounds,
            "centroid": centroid,
            "perimeter_4_edges": perimeter,
        },
        "palette": {
            "unique_rgba": len(palette),
            "frequent": [{"color": rgba_hex(c), "pixels": n} for c, n in frequent],
            "limit": 32,
            "truncated": len(palette) > 32,
        },
        "components": components,
        "clusters": clusters,
        "contrast": {
            "method": "sRGB relative luminance ratio, RGB channels of top 32 threshold-visible swatches; alpha not composited; not an accessibility verdict",
            "minimum": min(ratios) if ratios else None,
            "maximum": max(ratios) if ratios else None,
            "pairs": len(ratios),
        },
        "connectivity": 4,
        "cluster_definition": "exact RGBA 4-connected pixels",
    }


def detect(image, alpha_threshold=1):
    image = checked(image, alpha_threshold)
    pixels = list(flat(image))
    width, height = image.size
    candidates = []
    total = 0

    def add(kind, bounds, caveat, **more):
        nonlocal total
        total += 1
        if len(candidates) < 128:
            candidates.append(
                {
                    "kind": kind,
                    "bounds": bounds,
                    "classification": "heuristic_candidate",
                    "confidence": "low",
                    "caveat": caveat,
                    **more,
                }
            )

    for exact, kind in ((False, "disconnected_component"), (True, "small_color_cluster")):
        found = groups(pixels, width, height, alpha_threshold, exact)
        for record in found["small_candidates"]:
            add(
                kind,
                record["bounds"],
                "May be a deliberate highlight, texture, particle or detached shape; inspect before editing.",
                pixels=record["pixels"],
            )
        total += found["small_count"] - len(found["small_candidates"])
    for transpose in (False, True):
        w, h = (height, width) if transpose else (width, height)
        previous = set()
        for y in range(h):
            runs = []
            x = 0
            while x < w:
                color = pixels[x * width + y] if transpose else pixels[y * width + x]
                first = x
                x += 1
                while (
                    x < w
                    and (pixels[x * width + y] if transpose else pixels[y * width + x]) == color
                ):
                    x += 1
                runs.append((first, x, color))
            current = set()
            for a, b in itertools.pairwise(runs):
                if (
                    a[2][3] < alpha_threshold
                    or b[2][3] < alpha_threshold
                    or a[1] - a[0] < 2
                    or b[1] - b[0] < 2
                ):
                    continue
                key = (a[1] - a[0], b[1] - b[0], a[2], b[2])
                for start in (a[0] - 1, a[0] + 1):
                    if (*key, start) in previous:
                        box = [min(start, a[0]), y - 1, max(start, a[0]) + (b[1] - a[0]), y + 1]
                        if transpose:
                            box = [box[1], box[0], box[3], box[2]]
                        add(
                            "aligned_color_boundaries",
                            box,
                            "Aligned stair-step color runs can be intentional geometry or texture; this does not prove banding.",
                            orientation="vertical" if transpose else "horizontal",
                        )
                current.add((*key, a[0]))
            previous = current
    return {
        "classification": "heuristic_report",
        "automatic_correction": False,
        "candidates": candidates,
        "candidate_count": total,
        "limit": 128,
        "truncated": total > 128,
        "limitations": "Only small 4-connected components/clusters (1..2 pixels) and aligned stair-step adjacent color runs are examined. False positives and missed defects are expected.",
    }


def decorate(image, background="alpha", scale=1):
    if background not in ("alpha", "checker", "contrast") or not 1 <= scale <= 16:
        raise ValueError("Invalid background or scale")
    w, h = image.width * scale, image.height * scale
    if max(w, h) > 2048 or w * h > 4194304:
        raise ValueError("Preview output exceeds 2048/side or 4M pixels")
    image = image.convert("RGBA").resize((w, h), Image.Resampling.NEAREST)
    if background == "alpha":
        return image
    if background == "contrast":
        sample = image.copy()
        sample.thumbnail((128, 128))
        colors = flat(sample)
        weight = sum(p[3] for p in colors)
        mean = sum(luminance(p[:3]) * p[3] for p in flat(sample)) / weight if weight else 0
        canvas = Image.new("RGBA", (w, h), "black" if mean > 0.179 else "white")
    else:
        canvas = Image.new("RGBA", (w, h), "#b0b0b0")
        draw = ImageDraw.Draw(canvas)
        for y in range(0, h, 8):
            for x in range(0, w, 8):
                if (x // 8 + y // 8) % 2:
                    draw.rectangle((x, y, min(x + 7, w - 1), min(y + 7, h - 1)), fill="#808080")
    canvas.alpha_composite(image)
    return canvas


def image_diff(a, b):
    size = (max(a.width, b.width), max(a.height, b.height))
    if size[0] * size[1] > 1048576:
        raise ValueError("Diff limited to 1M pixels")
    pair = []
    for source in (a, b):
        image = Image.new("RGBA", size)
        image.paste(source.convert("RGBA"), (0, 0))
        pair.append(image)
    return compare(pair)
