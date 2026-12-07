<div align="center">

```
 ██╗███╗  ██╗ ██████╗ ██████╗ ███████╗██████╗ ██╗███████╗███╗  ██╗████████╗    ███████╗██╗ ██████╗ ██╗  ██╗████████╗
 ██║████╗ ██║██╔════╝ ██╔══██╗██╔════╝██╔══██╗██║██╔════╝████╗ ██║╚══██╔══╝    ██╔════╝██║██╔════╝ ██║  ██║╚══██╔══╝
 ██║██╔██╗██║██║  ███╗██████╔╝█████╗  ██║  ██║██║█████╗  ██╔██╗██║   ██║       ███████╗██║██║  ███╗███████║   ██║   
 ██║██║╚████║██║   ██║██╔══██╗██╔══╝  ██║  ██║██║██╔══╝  ██║╚████║   ██║       ╚════██║██║██║   ██║██╔══██║   ██║   
 ██║██║ ╚███║╚██████╔╝██║  ██║███████╗██████╔╝██║███████╗██║ ╚███║   ██║       ███████║██║╚██████╔╝██║  ██║   ██║   
 ╚═╝╚═╝  ╚══╝ ╚═════╝ ╚═╝  ╚═╝╚══════╝╚═════╝ ╚═╝╚══════╝╚═╝  ╚══╝   ╚═╝       ╚══════╝╚═╝ ╚═════╝ ╚═╝  ╚═╝   ╚═╝
```

**Evidence-informed cosmetic ingredient research, powered by Gemini Vision, PubChem & PubMed.**

A FastAPI + LangGraph backend reads a product label (photo or text), extracts the
ingredients, researches each one against public chemical and literature databases,
and returns a sourced, cited, **not-scored** report.

<p>
  <img alt="Python" src="https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white" />
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white" />
  <img alt="LangGraph" src="https://img.shields.io/badge/LangGraph-1C3C3C?logo=langchain&logoColor=white" />
  <img alt="Gemini" src="https://img.shields.io/badge/Gemini-Vision%20OCR-4285F4?logo=google&logoColor=white" />
  <img alt="React" src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=white" />
  <img alt="Vite" src="https://img.shields.io/badge/Vite-6-646CFF?logo=vite&logoColor=white" />
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-5.7-3178C6?logo=typescript&logoColor=white" />
  <img alt="Tailwind CSS" src="https://img.shields.io/badge/Tailwind-4-06B6D4?logo=tailwindcss&logoColor=white" />
</p>

</div>

---

## 🧬 What is IngredientSight AI?

IngredientSight AI turns a cosmetic product label into an evidence-linked ingredient
report. You can **paste the INCI list** or **upload a photo of the ingredient panel**.
A multimodal model reads the label, the ingredients are normalized, and a LangGraph
pipeline researches every name against **PubChem** (compound data) and **PubMed**
(literature metadata) before a single batched Gemini call produces a structured,
source-backed assessment.

> It reports what the public data says — with the source printed next to each fact.
> It does not score, grade, or equate hazard with risk.

---

## ✨ Feature Highlights

- 📷 **Gemini Vision OCR** — read a JPG / JPEG / PNG / WEBP label with one multimodal request; no local OCR engine required.
- 🧾 **Faithful extraction** — returns the ingredient list with original spelling, punctuation and ordering; never invents names.
- 🧪 **Direct-database research** — batched **PubChem** compound lookup and **PubMed** literature search over plain HTTP (no LLM).
- 🧠 **One Gemini call per analysis** — a single batched safety assessment for a normal-sized label (plus one OCR call for an image).
- 🔗 **Sourced output** — every finding carries the compound record and paper it came from.
- 🖼️ **Product-overview UI** — shows the uploaded image, extracted product name, ingredient list and OCR warnings.
- ⚡ **Async jobs** — submit, poll a status endpoint, then fetch the finished report.
- 🚦 **Rate-limit aware** — one process-wide sliding-window limiter, a concurrency cap and bounded retries with backoff.
- 🖨️ **Deterministic reports** — template-based generation with print-friendly styling; no extra LLM call.

---

## 🏗️ Architecture

The workflow researches the whole label with direct APIs, then asks the model to
interpret everything at once.

```
Gemini Vision OCR / Text Input
      │
      ▼
Ingredient Normalizer            (normalize, remove duplicates, keep order)
      │
      ▼
Research Agent                   (Python + HTTP; NO Gemini)
      │  PubChem + PubMed APIs — batch research of ALL ingredients
      ▼
Evidence Agent                   (Python only; NO Gemini)
      │
      ▼
Combined Research Data           (one object covering every ingredient)
      │
      ▼
Safety Agent                     (ONE Gemini call for the whole list)
      │
      ▼
Structured Safety Assessment     (validated JSON, batched only if oversized)
      │
      ▼
Report Agent                     (Python templates; NO Gemini)
      │
      ▼
Final Report
```

### Agent responsibilities

| Agent | Engine | Responsibility |
| --- | --- | --- |
| **Research Agent** | Python + HTTP | PubChem compound metadata and PubMed literature metadata for every ingredient; derives clearly-labelled hazard *signals*; records missing data. |
| **Evidence Agent** | Python | Associates evidence and source URLs with the correct ingredient, separates facts from possible concerns, grades data availability. |
| **Safety Agent** | Gemini (1 call) | Receives the combined research object, returns structured JSON analysing every ingredient plus a product summary, notable findings and limitations. |
| **Report Agent** | Python templates | Merges the safety output with research data into the consumer report. No Gemini call. |

---

## ⚙️ Gemini API optimization

- Product-label images are read with **one** Gemini Vision request (configurable via `OCR_MODEL`) that returns validated JSON: `product_name`, `ingredients`, `ingredients_text`, `other_detected_text`, `ocr_confidence`, `warnings`. Malformed JSON degrades gracefully instead of crashing.
- The whole label is assessed in **one** Gemini request — there is no per-ingredient LLM loop.
- Payload size is estimated before the call. Genuinely oversized labels are split into controlled batches (bounded by `SAFETY_BATCH_MAX_INGREDIENTS` and `SAFETY_BATCH_MAX_CHARS`) and merged deterministically, preserving ingredient order. PubMed abstracts are dropped and *flagged* (`abstracts_omitted_for_payload`) rather than silently truncated.
- Retries cover `429 RESOURCE_EXHAUSTED`, transient `5xx` and network errors with exponential backoff + jitter that honours Google's suggested `Retry-After`. Retries are bounded by `GEMINI_MAX_RETRIES`.
- A process-wide sliding-window rate limit and concurrency cap protect against simultaneous jobs exceeding API limits.
- Research, Evidence and Report add **zero** Gemini calls.

### Gemini calls: before vs after

For a label with **N unique ingredients**:

| Stage | Before | After |
| --- | --- | --- |
| Research | 1 Gemini call per ingredient | 0 (direct PubChem / PubMed HTTP) |
| Evidence | 1 Gemini call per ingredient | 0 (Python) |
| Safety | 1 Gemini call per ingredient | **1 Gemini call for the whole list** |
| Report | 1 Gemini call | 0 (Python templates) |
| **Total** | **≈ 2N + 1** | **1** (or `ceil(N / batch_size)` for very large labels) |

A 20-ingredient label goes from **41 calls → 1 call** (~98% fewer). An image upload
adds **one** Gemini Vision OCR call (so **2** total for a normal-sized label). Every
analysis logs its Gemini call count, surfaced in the report as `gemini_calls`.

---

## 🛠️ Tech Stack

**Backend**
- 🐍 Python 3.11 · 🚀 FastAPI · ⚡ Uvicorn
- 🔗 LangGraph (pipeline orchestration) · 🦜 LangChain
- 🤖 `google-genai` + `langchain-google-genai` (Gemini Vision OCR & Safety Agent)
- 🌐 `httpx` · 🖼️ Pillow · ⚙️ pydantic / pydantic-settings

**Frontend**
- ⚛️ React 19 · 🟦 TypeScript 5.7 · 🎨 Tailwind CSS v4
- ⚡ Vite 6 · 🎞️ framer-motion · 🔷 lucide-react

---

## 🚀 Getting Started

### 1. Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Put your Gemini API key in `backend/.env`, then run:

```powershell
uvicorn main:app --reload
```

> ⚠️ Run Uvicorn **from the `backend` folder** so `main:app` resolves. API docs are at
> <http://127.0.0.1:8000/docs>.

### 2. Frontend

```powershell
cd frontend
npm install
npm run dev
```

The dev server runs on <http://localhost:5173> and proxies `/api` to
`http://localhost:8000`. Make sure the backend is running first.

---

## ☁️ Deployment

Deploy the **backend on Render** and the **frontend on Vercel**. Push the repository to
GitHub first — both platforms import it directly.

### Backend → Render

1. **New → Web Service**, connect the repository.
2. Configure:

   | Setting | Value |
   | --- | --- |
   | Root Directory | `backend` |
   | Runtime | `Python 3` |
   | Build Command | `pip install -r requirements.txt` |
   | Start Command | `uvicorn main:app --host 0.0.0.0 --port $PORT` |

3. Add environment variables:

   | Key | Value |
   | --- | --- |
   | `GOOGLE_API_KEY` | your Gemini API key |
   | `PUBMED_EMAIL` | your contact email |
   | `PYTHON_VERSION` | `3.11.9` |
   | `CORS_ORIGINS` | your Vercel URL (fill in after the frontend step) |

4. Deploy, then copy the service URL, e.g. `https://ingredientsight-api.onrender.com`.

### Frontend → Vercel

1. **Add New → Project**, import the same repository.
2. Configure:

   | Setting | Value |
   | --- | --- |
   | Root Directory | `frontend` |
   | Framework Preset | `Vite` |
   | Build Command | `npm run build` |
   | Output Directory | `dist` |

3. Add an environment variable **before building** (Vite inlines it at build time):

   | Key | Value |
   | --- | --- |
   | `VITE_API_BASE` | your Render URL, e.g. `https://ingredientsight-api.onrender.com` |

4. Deploy, then copy the URL, e.g. `https://ingredientsight.vercel.app`.

### Finish CORS

Set the backend's `CORS_ORIGINS` to the exact Vercel URL from the previous step
(e.g. `https://ingredientsight.vercel.app`) and redeploy the Render service. The two
deployments are now wired together.

> Jobs are held in memory, so run a **single** Render instance. Scaling to multiple
> instances needs a shared job store (see Limitations).

---

## 🔬 How the Pipeline Works

1. **Upload or paste** — send an image (multipart) or a text ingredient list.
2. **OCR** — for images, Gemini Vision returns validated JSON with the product name, the ingredient list and a confidence level (`high` / `medium` / `low`) plus warnings.
3. **Normalize** — names are cleaned, deduplicated and kept in original order.
4. **Research** — PubChem and PubMed are queried in parallel (bounded by `RESEARCH_MAX_WORKERS`); missing data is recorded, never fabricated.
5. **Evidence** — sources are attached to the correct ingredient and graded for data availability.
6. **Safety** — one Gemini call interprets the whole list into structured JSON.
7. **Report** — deterministic templates assemble the final, sourced report.

---

## 📁 Project Structure

```
IND/
├── backend/                     # FastAPI + LangGraph service
│   ├── agents/                  # research · evidence · safety · report
│   ├── api/                     # routes.py, schemas.py
│   ├── core/                    # config.py (env-driven settings)
│   ├── graph/                   # product_graph.py, state.py
│   ├── services/                # gemini_limiter · ocr · llm · pubchem · pubmed · normalizer
│   ├── tests/                   # stdlib unittest (no network, no real Gemini)
│   ├── workers/                 # analysis_worker.py
│   ├── main.py                  # FastAPI app + CORS + /api router
│   ├── requirements.txt
│   └── .env.example
├── frontend/                    # React 19 + Vite 6 + Tailwind v4
│   ├── public/assets/           # background artwork
│   └── src/
│       ├── components/          # Analyzer · NovaLandingPage · report/ReportCard · …
│       │   └── core/            # spotlight · text-roll
│       ├── lib/api.ts           # typed API client
│       ├── App.tsx · main.tsx · index.css
├── docs/                        # landing + home design reference
└── README.md
```

---

## 🌐 API Reference

Base URL: `http://127.0.0.1:8000`

| Method | Endpoint | Description |
| --- | --- | --- |
| `POST` | `/api/analyze` | Submit a text ingredient list. Body: `{"ingredients":["Glycerin","Niacinamide"],"product_name":"Sample","product_type":"face serum"}`. Returns a `job_id`. |
| `POST` | `/api/analyze-image` | Multipart image upload (JPG / JPEG / PNG / WEBP). The `job_id` response also carries the structured `ocr` block (`product_name`, `ingredients`, `ocr_confidence`, `warnings`, …). |
| `GET` | `/api/jobs/{job_id}` | Job status. |
| `GET` | `/api/jobs/{job_id}/report` | Final report once the job is completed. |
| `GET` | `/` | Health check. |

**Example**

```bash
curl -X POST http://127.0.0.1:8000/api/analyze \
  -H "Content-Type: application/json" \
  -d '{"ingredients":["Glycerin","Niacinamide"],"product_name":"Sample","product_type":"face serum"}'
```

---

## 🔧 Configuration

All settings are read from environment variables / `backend/.env`
(see [config.py](file:///d:/IND/backend/core/config.py)):

| Variable | Default | Purpose |
| --- | --- | --- |
| `GOOGLE_API_KEY` | — | Gemini API key (required) |
| `GEMINI_API_KEY` | — | Optional alias for the Gemini key (preferred by OCR when set) |
| `GOOGLE_MODEL` | `gemini-2.5-flash` | Model used by the Safety Agent |
| `OCR_MODEL` | `gemini-2.5-flash` | Gemini Vision model for image OCR |
| `PUBMED_EMAIL` | — | Contact email for PubMed E-utilities |
| `MAX_INGREDIENTS` | `50` | Upper bound on ingredient list length |
| `GEMINI_MAX_REQUESTS_PER_MINUTE` | `12` | Shared sliding-window rate limit |
| `GEMINI_MAX_CONCURRENT_REQUESTS` | `2` | Max simultaneous Gemini requests |
| `GEMINI_MAX_RETRIES` | `5` | Bounded retry attempts for transient errors |
| `GEMINI_RETRY_BASE_DELAY` | `2.0` | Exponential backoff base (seconds) |
| `GEMINI_RETRY_MAX_DELAY` | `60.0` | Backoff cap (seconds) |
| `SAFETY_BATCH_MAX_INGREDIENTS` | `25` | Max ingredients per Gemini batch |
| `SAFETY_BATCH_MAX_CHARS` | `60000` | Char budget per Gemini batch |
| `CHARS_PER_TOKEN` | `4` | Rough chars-per-token ratio for size checks |
| `RESEARCH_MAX_WORKERS` | `6` | Parallel PubChem / PubMed workers |
| `PUBMED_MAX_RESULTS` | `5` | PubMed results retrieved per ingredient |
| `PUBMED_FETCH_ABSTRACTS` | `True` | Fetch abstracts via batched efetch |
| `CORS_ORIGINS` | `*` | Comma-separated browser origins allowed to call the API (set to your Vercel URL in production) |

---

## 🧪 Tests

The workflow is covered by `backend/tests/` using the stdlib `unittest` — no network,
no real Gemini calls. A fake model runs through the real shared limiter so call counts
are truthful.

```powershell
cd backend
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -t .
```

The suite verifies: one Gemini call for a normal-sized list, zero Gemini calls in
Research / Evidence / Report, batching with order preservation, graceful degradation on
malformed JSON or an unavailable model, retry classification and backoff, and that the
final report keeps the frontend contract with sources and limitations.

Gemini Vision OCR (`test_ocr.py`) additionally covers: structured JSON parsing in a
single call, graceful handling of malformed JSON, acceptance of JPG / PNG / WEBP,
rejection of unsupported or empty uploads, no-hallucination behaviour, and that
extracted ingredients reach the Research and Safety agents in order.

---

## ⚠️ Important limitations

- **OCR can misread.** Gemini Vision may still misread ingredient lists (glare, blur, cut-off text). The result carries `ocr_confidence` and `warnings`, which the UI surfaces; extracted names should still be reviewed.
- **Research is metadata.** It uses PubChem and PubMed records; abstracts are best-effort and may be missing.
- **Interpretation, not regulation.** The Safety Agent output is interpretive and must be checked against the linked sources — it is not a regulatory safety determination.
- **A label is not the whole story.** Ingredient-list analysis alone cannot establish the complete safety of a finished product. Concentration, formulation, exposure and personal sensitivity matter.
- **In-memory jobs.** Jobs are not durable and the single-process setup is not suitable for multi-instance deployment. A durable queue/store can be added later.

---

<div align="center">

**Built with FastAPI, LangGraph, Gemini, PubChem & PubMed.**
Sourced. Cited. Not scored.

</div>
