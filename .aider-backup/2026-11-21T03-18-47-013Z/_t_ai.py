from storyvid import scene2d as s

spec = {"palette": "day", "elements": [
    {"type": "glasses", "sentence": 0, "x": 0.5, "y": 0.8, "shapes": [
        {"pts": [[0.02, 0.35], [0.44, 0.30], [0.46, 0.70], [0.04, 0.72]], "fill": "#cfe6f5", "outline": "#2b3a4a", "curve": True},
        {"pts": [[0.56, 0.30], [0.98, 0.35], [0.96, 0.72], [0.54, 0.70]], "fill": "#cfe6f5", "outline": "#2b3a4a", "curve": True},
        {"pts": [[0.46, 0.46], [0.54, 0.46]], "line": "#2b3a4a", "lw": 0.05}]},
]}
n = s.normalize_spec(spec, 1)
items, pal = s.layout(n, 1280, 720)
for it in items:
    print(it["type"], it["x"], it["y"], it["w"], it["h"], it["z"], it["sentence"])
sc = s.Scene2D(n, 1280, 720, [0])
for t in (0.3, 0.6, 1.0, 2.0):
    img = sc.frame(t)
    img.save("_t_ai_%s.png" % t)
print("saved")
