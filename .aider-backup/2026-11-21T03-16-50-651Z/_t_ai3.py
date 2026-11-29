from PIL import Image

im = Image.open("_t_ai.png").convert("RGB")
# area kacamata: x 500-780, y 500-620 (dari layout: x0=510, y0=~500, w=259, h=109)
crop = im.crop((500, 490, 780, 620))
crop = crop.resize((crop.width * 2, crop.height * 2), Image.NEAREST)
crop.save("_t_ai_crop.png")
print("ok", crop.size)
