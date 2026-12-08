import unittest

from PIL import Image, ImageDraw, ImageFont

from storyvid import keypop


class KeypopTest(unittest.TestCase):
    def test_normalize_item_invalid_falls_back(self):
        self.assertEqual(keypop.normalize_item({"style": "???"})["style"], "plain")
        it = keypop.normalize_item({"style": "stamp", "color": "nope", "tilt": 99})
        self.assertEqual((it["color"], it["tilt"]), ("red", keypop.TILT_MAX))

    def test_heuristic_plan_rules(self):
        plan = keypop.heuristic_plan([{"text": "tidak", "neg": True}, {"text": "3", "number": True},
                                      {"text": "x", "bold": True}])
        self.assertEqual([p["style"] for p in plan], ["stamp", "board", "marker"])

    def test_ai_plan_fills_missing_and_ignores_bad_entries(self):
        phrases = [{"text": "a"}, {"text": "b"}, {"text": "c"}]
        fake = lambda _p: {"items": [{"i": 1, "style": "neon", "color": "blue"}, {"i": 9, "style": "stamp"}, "x"]}
        plan = keypop.ai_plan(phrases, ai_json=fake)
        self.assertEqual(len(plan), 3)
        self.assertEqual(plan[1]["style"], "neon")
        self.assertIsNone(keypop.ai_plan(phrases, ai_json=lambda _p: None))

    def test_render_every_style(self):
        font = ImageFont.load_default(size=60)
        for st in keypop.STYLES:
            layer = keypop.render(["HALO", "DUNIA"], font, 60, keypop.normalize_item({"style": st, "tilt": 8}), seed=1)
            self.assertEqual(layer.mode, "RGBA")
            self.assertGreater(layer.getchannel("A").getbbox()[2], 0, st)

    def test_choose_slot_avoids_busy_center(self):
        W, H = 400, 800
        img = Image.new("RGB", (W, H), (240, 240, 240))
        d = ImageDraw.Draw(img)
        for y in range(300, 500, 8):                      # area tengah penuh garis (ramai)
            d.line((20, y, W - 20, y + 5), fill=(10, 10, 10), width=3)
        cx, cy = keypop.choose_slot([img], W, H, (300, 120))
        self.assertTrue(cy < 280 or cy > 520, cy)


if __name__ == "__main__":
    unittest.main()
