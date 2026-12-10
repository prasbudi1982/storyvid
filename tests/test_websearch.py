import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.pop("TAVILY_API_KEY", None)
from storyvid import websearch as w

blk = w.context_block({"answer": "a", "results": [{"title": "T", "url": "http://x", "content": "isi"}]})
assert "REFERENSI WEB" in blk and "[1] T" in blk
assert w.context_block({"results": []}) == ""
try:
    w.tavily_search("tes")
    raise SystemExit("harusnya error karena key kosong")
except RuntimeError as e:
    assert "TAVILY_API_KEY" in str(e)
assert len(w._query_from("x" * 1000)) <= 380
print("websearch OK")
