from storyvid import scene2d as s

spec = {"palette": "day", "elements": [
    {"type": "glasses", "sentence": 0, "x": 0.5, "y": 0.8, "shapes": [
        {"pts": [[0.02, 0.35], [0.44, 0.30], [0.46, 0.70], [0.04, 0.72]], "fill": "#cfe6f5", "outline": "#2b3a4a", "curve": True},
        {"pts": [[0.56, 0.30], [0.98, 0.35], [0.96, 0.72], [0.54, 0.70]], "fill": "#cfe6f5", "outline": "#2b3a4a", "curve": True},
        {"pts": [[0.46, 0.46], [0.54, 0.46]], "line": "#2b3a4a", "lw": 0.05}]},
    {"type": "tree", "sentence": 1, "x": 0.2, "y": 0.9,
     "shapes": [{"pts": [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]], "fill": "#3a7d44"}]},
]}
n = s.normalize_spec(spec, 2)
for e in n["elements"]:
    print(e["type"], len(e["shapes"] or []), e["shapes"][0]["fill"] if e["shapes"] else None)
items, pal = s.layout(n, 1280, 720)
print([(i["type"], i["w"], i["h"]) for i in items])
sc = s.Scene2D(n, 1280, 720, [0, 2.0])
img = sc.frame(3.0)
print(img.size, img.mode)
