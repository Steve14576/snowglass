# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2", "numpy>=1.26"]
# ///
"""只读核对：真实工程上，前端 evaluate()（预览用）与 Python gray_eval（二级/导出用）的灰度逐位比较。

前提：8128 本机服务正在运行 qwen35_9b 工程。不写工程、不建任务。
用法：uv run --offline --script tests/check_gray_parity_live.py
期望：float64_mismatch=0 uint8_mismatch=0 meta_mismatch=0；cache_hits 为能复用的已有二级缓存数。
改动 data.js 的灰度映射或 gray_eval.py 后应重跑。
"""
import base64, sys
from pathlib import Path
import numpy as np
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import gray_eval, production_geometry as geom, secondary_cache as cache  # noqa: E402

PROJECT = ROOT / "projects/qwen35_9b.snowglass"
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True)
    page = b.new_page(); page.set_default_timeout(300000)
    page.goto("http://127.0.0.1:8128/", wait_until="domcontentloaded")
    page.wait_for_function("window.uxEditor && uxEditor.slicing.online", timeout=60000)
    rows = page.evaluate("""async () => {
      const u=uxEditor,M=new UXModel.Model(u.model.topo,u.model.provenance);M.restore(u.model.snapshot());
      const items=UXProduction.catalog(M,['work'],2).filter(i=>i.kind==='weight'),out=[];
      for(const it of items){
        const src=await UXProduction.source(M,u.data,it),r=await u.data.evaluate(it.id,M);
        const pieces=r.pieces.map(q=>{const f=new Float64Array(q.gray),bytes=new Uint8Array(f.buffer);let s='';
          for(let i=0;i<bytes.length;i+=8192)s+=String.fromCharCode(...bytes.subarray(i,i+8192));
          let m='';for(let i=0;i<q.mask.length;i+=8192)m+=String.fromCharCode(...q.mask.subarray(i,i+8192));
          return {tensor:q.key,name:q.name,region:q.region,channel:q.used,data_sha256:q.data_sha256,gray64:btoa(s),mask:btoa(m)};});
        out.push({source:src,pieces});
      }
      return out;}""")
    b.close()

files = gray_eval._Files(PROJECT); bad_float = bad_u8 = bad_meta = 0; hits = 0; pieces_total = 0
for row in rows:
    src = row["source"]; py = gray_eval.evaluate(PROJECT, src["recipe"], files)
    if len(py) != len(row["pieces"]):
        bad_meta += 1; print("piece count differs", src["id"]); continue
    for a, q in zip(py, row["pieces"]):
        pieces_total += 1
        js = np.frombuffer(base64.b64decode(q["gray64"]), "<f8"); jm = np.frombuffer(base64.b64decode(q["mask"]), np.uint8)
        if not np.array_equal(js, a["gray"]) or not np.array_equal(jm, a["mask"]): bad_float += 1
        if geom.gray_bytes(js, jm) != geom.gray_bytes(a["gray"], a["mask"]): bad_u8 += 1; print("uint8 differs", src["id"], q["tensor"], q["name"])
        if (q["tensor"], q["name"], q["channel"], q["data_sha256"], q["region"]) != (a["tensor"], a["name"], a["channel"], a["data_sha256"], a["region"]):
            bad_meta += 1; print("meta differs", src["id"], q["name"])
    if cache.matching_entry(PROJECT, gray_eval.materialize(PROJECT, src, files)): hits += 1
print(f"sources={len(rows)} pieces={pieces_total} float64_mismatch={bad_float} uint8_mismatch={bad_u8} meta_mismatch={bad_meta} cache_hits={hits}")
