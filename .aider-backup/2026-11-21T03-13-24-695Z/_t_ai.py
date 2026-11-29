import os, sys
sys.path.insert(0, "/data/data/com.termux/files/home/storyvid")
from storyvid import story_gen, scene2d, assets

TEXT = ('Apakah toko kacamata masih relevan? Pemilik mengandalkan **keahlian khusus** untuk memberi layanan '
        'yang tak tergantikan. "Kami tidak hanya jual kaca, tapi beri kejelasan pandangan," ujarnya, toko tetap '
        'dipilih meski belanja online naik.')
sents = [x for x in assets.split_into_sentences(TEXT) if x.strip()]
print("KALIMAT:", sents)
story_gen._load_env()
print("GEMINI_API_KEY:", bool(os.environ.get("GEMINI_API_KEY")), "GROQ_API_KEY:", bool(os.environ.get("GROQ_API_KEY")))
spec = story_gen.scene2d_spec_for_scene(sents, os.environ.get("GEMINI_API_KEY"), tag="uji")
print("SPEC AI:", spec)
print("HEURISTIK:", scene2d.heuristic_spec(sents))
