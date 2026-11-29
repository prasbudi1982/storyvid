import sys
sys.path.insert(0, "/data/data/com.termux/files/home/storyvid")
from storyvid import scene2d

spec = {"palette": "day", "elements": [
    {"type": "custom", "sentence": 0, "x": 0.5, "y": 0.9,
     "shapes": [{"pts": [[0.1, 0.2], [0.9, 0.2], [0.8, 0.95]], "fill": "#e8e2d8"}]},
    {"type": "tree", "sentence": 1, "x": 0.2, "y": 0.85},
    {"type": "sun", "sentence": 0, "x": 0.8, "y": 0.2},
]}
sc = scene2d.Scene2D(spec, 540, 960, sent_starts=[0.0, 2.0])
for t in (0.0, 1.0, 3.0):
    im = sc.frame(t)
    im.save("/tmp/f_%s.png" % t)
    print(t, im.size, im.mode)
print("title", sc.title_frame().size)
