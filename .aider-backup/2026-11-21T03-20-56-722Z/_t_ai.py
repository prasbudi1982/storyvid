from storyvid import scene2d as s

spec = {"palette": "day", "elements": [
    {"type": "glasses", "sentence": 0, "x": 0.5, "y": 0.8, "shapes": [
        {"pts": [[0.02, 0.35], [0.44, 0.30], [0.46, 0.70], [0.04, 0.72]], "fill": "#cfe6f5", "outline": "#2b3a4a", "curve": True},
        {"pts": [[0.56, 0.30], [0.98, 0.35], [0.96, 0.72], [0.54, 0.70]], "fill": "#cfe6f5", "outline": "#2b3a4a", "curve": True},
        {"pts": [[0.46, 0.46], [0.54, 0.46]], "line": "#2b3a4a", "lw": 0.05}]},
]}
n = s.normalize_spec(spec, 1)
el = n["elements"][0]
print("shapes:", len(el["shapes"]))
for sh in el["shapes"]:
    print(" fill", sh["fill"], "line", sh["line"], "emit", sh["emit"], "pts", len(sh["pts"]))
items, pal = s.layout(n, 1280, 720)
it = [i for i in items if i["type"] == "glasses"][0]
print("item", it["x"], it["y"], it["w"], it["h"])
spr = s.render_shapes(el["shapes"], it["w"], it["h"], pal, p=None)
print("sprite", spr.size, "alpha max", spr.getchannel("A").getextrema())
spr.save("_t_spr.png")
