/**
 * Client for the IngredientSight AI FastAPI backend.
 *
 * Analysis is asynchronous: the backend accepts a request, runs it in a
 * background worker and exposes it through a job id. These helpers submit the
 * job, poll it to completion and then normalise the final report into the
 * `Analysis` shape the UI renders.
 */

export interface HealthInfo {
  web_context_enabled: boolean;
  ocr_available: boolean;
  evidence_enabled: boolean;
}

/** Structured result of the Gemini Vision OCR step (image uploads only). */
export interface OcrResult {
  product_name?: string | null;
  ingredients_text?: string | null;
  ingredients?: string[];
  other_detected_text?: string | null;
  ocr_confidence?: string | null;
  warnings?: string[];
}

export interface ImageAnalysisResult {
  analysis: Analysis;
  ocr: OcrResult | null;
}

export interface PubmedPaper {
  pmid?: string | null;
  title?: string | null;
  journal?: string | null;
  pubdate?: string | null;
  abstract?: string | null;
  url?: string | null;
}

export interface PubchemData {
  source?: string;
  query?: string;
  found?: boolean;
  cid?: number | string | null;
  title?: string | null;
  molecular_formula?: string | null;
  molecular_weight?: string | number | null;
  iupac_name?: string | null;
  canonical_smiles?: string | null;
  xlogp?: number | string | null;
  tpsa?: number | string | null;
  h_bond_donor_count?: number | null;
  h_bond_acceptor_count?: number | null;
  url?: string | null;
  error?: string;
}

export interface SourceLink {
  label?: string;
  url?: string;
}

export interface SourceRecord {
  type?: string;
  id?: string | number | null;
  title?: string | null;
  url?: string | null;
}

export interface EvidenceBlock {
  summary?: string;
  evidence_strength?: string;
  known_facts?: string[];
  possible_concerns?: string[];
  limitations?: string[];
  source_records?: SourceRecord[];
}

export interface SafetyBlock {
  ingredient?: string;
  overall_signal?: string;
  confidence?: string;
  irritation_or_sensitization?: string;
  toxicity_context?: string;
  usage_context?: string;
  what_is_unknown?: string[];
  consumer_note?: string;
}

export interface AnalysisIngredient {
  input_name: string;
  ingredient: string;
  research_status?: string | null;
  research?: {
    pubchem?: PubchemData;
    pubmed?: { papers?: PubmedPaper[]; url?: string | null };
  };
  evidence?: EvidenceBlock;
  safety?: SafetyBlock;
  sources?: SourceLink[];
}

export interface Analysis {
  product_name?: string | null;
  product_type?: string | null;
  ingredient_count?: number;
  product_overview?: string;
  overall_summary?: string;
  ingredients: AnalysisIngredient[];
  notable_findings?: string[];
  limitations?: string[];
  consumer_guidance?: string;
  disclaimer?: string;
  gemini_calls?: number;
  sources?: SourceLink[];
  research_summary?: Record<string, unknown>;
  evidence_summary?: Record<string, unknown>;
}

// Same-origin by default; the Vite dev server proxies /api to the backend.
const API_BASE = (import.meta.env.VITE_API_BASE ?? '').replace(/\/$/, '');

async function readError(response: Response): Promise<string> {
  try {
    const data = await response.json();
    if (data && typeof data === 'object' && 'detail' in data) {
      const detail = (data as { detail?: unknown }).detail;
      return typeof detail === 'string' ? detail : JSON.stringify(detail);
    }
  } catch {
    /* fall through to the status text */
  }
  return `${response.status} ${response.statusText}`.trim();
}

function toAnalysis(report: Record<string, unknown>): Analysis {
  const results = (report.ingredient_results as AnalysisIngredient[] | undefined) ?? [];
  return {
    ...(report as unknown as Analysis),
    ingredients: results.map((item) => ({ ...item, input_name: item.ingredient })),
  };
}

const sleep = (ms: number) => new Promise((resolve) => window.setTimeout(resolve, ms));

async function pollJob(jobId: string): Promise<void> {
  // Analysis runs in a background worker; poll until it finishes or fails.
  for (;;) {
    const response = await fetch(`${API_BASE}/api/jobs/${encodeURIComponent(jobId)}`);
    if (!response.ok) throw new Error(await readError(response));
    const status = (await response.json()) as { status?: string; error?: string | null };
    if (status.status === 'completed') return;
    if (status.status === 'failed') {
      throw new Error(status.error || 'The analysis could not be completed.');
    }
    await sleep(1500);
  }
}

async function fetchReport(jobId: string): Promise<Analysis> {
  const response = await fetch(`${API_BASE}/api/jobs/${encodeURIComponent(jobId)}/report`);
  if (!response.ok) throw new Error(await readError(response));
  const payload = (await response.json()) as {
    report?: Record<string, unknown> | null;
    error?: string | null;
  };
  if (!payload.report) throw new Error(payload.error || 'The report is not available.');
  return toAnalysis(payload.report);
}

async function runJobWithMeta(
  submit: () => Promise<Response>,
): Promise<{ analysis: Analysis; payload: Record<string, unknown> }> {
  const response = await submit();
  if (!response.ok) throw new Error(await readError(response));
  const payload = (await response.json()) as Record<string, unknown>;
  const jobId = payload.job_id as string | undefined;
  if (!jobId) throw new Error('The server did not return a job id.');
  await pollJob(jobId);
  return { analysis: await fetchReport(jobId), payload };
}

async function runJob(submit: () => Promise<Response>): Promise<Analysis> {
  return (await runJobWithMeta(submit)).analysis;
}

export async function analyzeText(
  input: string | string[],
  productName?: string,
  productType?: string,
): Promise<Analysis> {
  const ingredients = (Array.isArray(input) ? input : input.split(/[\n,;]+/))
    .map((name) => name.trim())
    .filter(Boolean);
  return runJob(() =>
    fetch(`${API_BASE}/api/analyze`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        ingredients,
        product_name: productName || null,
        product_type: productType || null,
      }),
    }),
  );
}

/** Re-run the analysis after the user edits one or more ingredient names. */
export const recheck = (names: string[], productName?: string) => analyzeText(names, productName);

export async function analyzeImage(
  file: File,
  productName?: string,
  productType?: string,
): Promise<ImageAnalysisResult> {
  const body = new FormData();
  body.append('file', file);
  if (productName) body.append('product_name', productName);
  if (productType) body.append('product_type', productType);
  const { analysis, payload } = await runJobWithMeta(() =>
    fetch(`${API_BASE}/api/analyze-image`, { method: 'POST', body }),
  );
  const ocr = (payload.ocr as OcrResult | null | undefined) ?? null;
  return { analysis, ocr };
}

export async function health(): Promise<HealthInfo> {
  const response = await fetch(`${API_BASE}/`);
  if (!response.ok) throw new Error(await readError(response));
  // OCR is available server-side; research is driven by API calls.
  return { web_context_enabled: false, ocr_available: true, evidence_enabled: true };
}
