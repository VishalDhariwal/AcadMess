# Acadmess Benchmarks (Before & After Optimization)

Evaluated inside the production Docker CPU image (`vi5ha1/acadmess:latest`, `--cpus=2.0 --memory=4g`, offline cached models) connected to `pgvector/pgvector:pg16` over an academic corpus of **70 documents (2,293 pages, 3,102 chunks, 69 tables, 968 visual assets)** across 2 courses.

---

## Executive Summary (Before → After)

| Metric | Before | After | Improvement |
| --- | ---: | ---: | --- |
| **Digital PDF parse (`L08`, 26p, default fast + WebP render)** | 39.42s | **0.574s** | **68.7× faster** |
| **Digital PDF parse (`L08`, 26p, text-only)** | 39.42s | **0.016s** | **2,464× faster** |
| **Warm hybrid search latency (mean / p95)** | 5,715 ms / 8,250 ms | **2,969 ms / 4,238 ms** | **-48.0% / -48.6%** |
| **Retrieval quality (Recall@1 / @5 / @8 / MRR / NDCG@5)** | 66.7% / 95.8% / 100% / 0.799 / 0.834 | **66.7% / 95.8% / 100% / 0.799 / 0.834** | **0.0% loss (100% Top-1 match)** |
| **Out-of-syllabus gating pass rate (6 queries)** | 0.0% (0/6) | **100.0% (6/6)** | **+100.0 pp** |
| **`get_slide_image` — rendered `.webp` slides** | 84.3 ms encode / 215.4 KB b64 | **1.77 ms** end-to-end / **42.4 KB** b64 | **5.1× smaller** |
| **`get_slide_image` — cropped `.png` assets** | 0.35 ms / 690.7 KB b64 | **60.11 ms** end-to-end / **50.6 KB** b64 | **13.7× smaller** |
| **Token efficiency (MCP Top-8 vs full subject)** | — | **~671–706 tokens** vs **~97k–102k** | **99.3% token savings** |

---

## 1. Corpus Profile

- **Documents:** 70 ready (44 PDF, 26 PPTX)
- **Pages / Chunks:** 2,293 pages / 3,102 chunks (100% embedded, `BAAI/bge-base-en-v1.5`, 768-dim)
- **Tables / Visual Assets:** 69 structured tables / 968 visual assets (866 PNG, 96 JPG, 4 WMF, 2 GIF)
- **Rendered Slides:** 1,490 pages stored as `.webp`
- **OCR Need:** Only **16 / 2,293 pages (0.70%)** were `scanned_like`; **36 / 44 PDFs (81.8%)** had zero scanned pages.

### Historical Ingestion Latency (70 Completed Jobs)

| File Type | Jobs | Avg | p50 | p95 | Min | Max | Avg / Page |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **PDF** (`docling+pymupdf`) | 44 | 106.12s | 72.21s | 118.10s | 27.86s | 1,370.17s | 4.91s/p |
| **PPTX** (`python-pptx` + LibreOffice) | 26 | 10.06s | 10.56s | 18.79s | 2.32s | 21.46s | 0.31s/p |

---

## 2. PDF Ingestion Ablation (`L08`, 26 Pages, 0 Scanned, Docker 2 vCPU / 4 GB)

| Mode | Render | Parse | **Total** | Sec / Page | Notes |
| --- | ---: | ---: | ---: | ---: | --- |
| **Before:** Docling (`do_ocr=True`, `gen_pics=True`, render) | 0.55s | 38.87s | **39.42s** | 1.52s | Unconditional OCR + layout |
| **Deep + No-OCR:** Docling (`do_ocr=False`, `gen_pics=False`, render) | 0.56s | 36.06s | **36.62s** | 1.41s | Layout model is ~91% of CPU time |
| **After (Default Fast + Render):** PyMuPDF + WebP render | — | — | **0.574s** | 0.022s | **68.7× faster**; auto-falls back to OCR if scanned |
| **After (Text-only):** PyMuPDF, no render/crops | — | — | **0.016s** | 0.0006s | **2,464× faster** |

---

## 3. Hybrid Retrieval Quality & Latency (30 Queries: 24 In-Syllabus + 6 OOS)

| Configuration | R@1 | R@3 | R@5 | R@8 | Doc R@5 | MRR | NDCG@5 | OOS Pass | Mean Latency | p95 Latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Before (`rerank_25`, double-sigmoid bug)** | 66.7% | 87.5% | 95.8% | 100% | 100% | 0.7986 | 0.8340 | 0.0% (0/6) | 5,715 ms | 8,250 ms |
| **After (`rerank_13`, `Identity()` fix)** | **66.7%** | **87.5%** | **95.8%** | **100%** | **100%** | **0.7986** | **0.8340** | **100.0% (6/6)** | **2,969 ms** | **4,238 ms** |
| *Ablation: No Reranker (RRF only)* | 62.5% | 91.7% | 95.8% | 100% | 100% | 0.7726 | 0.8161 | 83.3% (5/6) | 130 ms | 189 ms |

### Warm Stage Latency Breakdown (Before)
- **Query embedding (`bge-base-en-v1.5`, CPU):** 32.3 ms mean (p95: 43.7 ms)
- **PostgreSQL hybrid SQL (pgvector HNSW + FTS + `pg_trgm` + hydration):** 97.8 ms mean (p95: 151.8 ms)
- **Cross-encoder reranker (`bge-reranker-base`, CPU):** 5,585 ms at `pool=25` → **2,826 ms** at `pool=13` (**-49.4%**)

### Double-Sigmoid Bug Fix
`sentence_transformers.CrossEncoder.predict()` on `BAAI/bge-reranker-base` already outputs sigmoid probabilities (`[0.00006, 0.967]`). Applying `_sigmoid()` a second time mapped irrelevant queries to `0.500` (`evidence_strength="medium"`), causing `0/6` OOS rejection. Passing `activation_fn=torch.nn.Identity()` in [`rerankers.py`](../src/acadmess/providers/rerankers.py) restored true `[0, 1]` probabilities (`≤ 0.0018` on all 6 OOS queries, `6/6` rejected as `evidence="none"`).

---

## 4. Token Efficiency & Memory Footprint

### Token Savings (`approx:chars/4`)

| Subject | Docs | Full Subject | Largest Single Deck | Avg MCP Top-8 | Savings vs Subject | Savings vs Deck |
| --- | ---: | ---: | --- | ---: | ---: | ---: |
| `CSET214` | 41 | 97,122 tok | 6,613 tok (113p) | **706 tok** | **99.27%** | **89.32%** |
| `LAB-MLOPS` | 29 | 101,893 tok | 4,896 tok (44p) | **671 tok** | **99.34%** | **86.29%** |

### Measured RSS Memory (Docker CPU)
- `postgres`: **97.6 MiB**
- Python process startup: **234.5 MB**
- + `bge-base-en-v1.5`: **982.5 MB** (+748 MB)
- + `bge-reranker-base`: **1,666.3 MB** (+684 MB)
- + Docling + RapidOCR peak (`L08`, 26p): **2,434.2 MB peak RSS**
