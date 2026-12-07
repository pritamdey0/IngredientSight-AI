/**
 * Report sheet: renders the structured analysis returned by the backend.
 *
 * Design language matches the landing page (dark glass, hairline rules, mono
 * labels, status colour only on chips and rules). All content here comes from
 * the backend report — nothing is scored or invented client-side.
 */

import React, { useState } from 'react';
import {
  AlertTriangle,
  ChevronDown,
  ExternalLink,
  FlaskConical,
  Info,
  Printer,
} from 'lucide-react';
import type { Analysis, AnalysisIngredient, SourceLink, SourceRecord } from '../../lib/api';

interface ReportCardProps {
  result: Analysis;
  names: string[];
  webEnabled: boolean;
  evidenceEnabled: boolean;
  onNameChange: (index: number, value: string) => void;
  onRecheck: (index: number, value: string) => void;
}

interface StatusStyle {
  color: string;
  label: string;
}

function signalStyle(signal?: string): StatusStyle {
  switch (signal) {
    case 'No clear concern found':
      return { color: 'var(--status-permitted)', label: signal };
    case 'Potential concern':
      return { color: 'var(--status-restricted)', label: signal };
    case 'Insufficient evidence':
      return { color: 'var(--status-verify)', label: signal };
    default:
      return { color: 'var(--status-none)', label: signal || 'Not assessed' };
  }
}

function strengthColor(strength?: string): string {
  switch (strength) {
    case 'High':
      return 'var(--status-permitted)';
    case 'Moderate':
      return 'var(--status-verify)';
    case 'Low':
      return 'var(--status-restricted)';
    default:
      return 'var(--status-none)';
  }
}

const Chip: React.FC<{ label: string; color: string }> = ({ label, color }) => (
  <span
    className="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.12em]"
    style={{ color, borderColor: color }}
  >
    <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: color }} />
    {label}
  </span>
);

const Line: React.FC<{ label: string; children: React.ReactNode }> = ({ label, children }) => (
  <div className="grid grid-cols-1 gap-1 sm:grid-cols-[7.5rem_1fr] sm:gap-4">
    <span className="font-mono text-[10px] uppercase tracking-[0.15em] text-[var(--report-muted)]">
      {label}
    </span>
    <span className="text-sm leading-relaxed text-[var(--report-ink-strong)]">{children}</span>
  </div>
);

const ListBlock: React.FC<{ title: string; items?: string[] }> = ({ title, items }) => {
  if (!items || items.length === 0) return null;
  return (
    <div>
      <h4 className="font-mono text-[10px] uppercase tracking-[0.15em] text-[var(--report-muted)]">
        {title}
      </h4>
      <ul className="mt-2 space-y-1.5">
        {items.map((item, index) => (
          <li
            key={`${title}-${index}`}
            className="flex gap-2 text-sm leading-relaxed text-[var(--report-ink-strong)]"
          >
            <span className="mt-2 h-1 w-1 shrink-0 rounded-full bg-[var(--report-muted)]" />
            <span>{item}</span>
          </li>
        ))}
      </ul>
    </div>
  );
};

function SourceLinks({ links }: { links?: SourceLink[] }) {
  if (!links || links.length === 0) return null;
  return (
    <ul className="space-y-1">
      {links.map((link, index) => (
        <li key={`${link.url}-${index}`}>
          <a
            href={link.url || '#'}
            target="_blank"
            rel="noreferrer noopener"
            className="inline-flex items-center gap-1.5 text-sm text-[var(--web-link)] hover:underline"
          >
            <ExternalLink size={12} className="shrink-0" />
            {link.label || link.url}
          </a>
        </li>
      ))}
    </ul>
  );
}

function Records({ records }: { records?: SourceRecord[] }) {
  if (!records || records.length === 0) return null;
  return (
    <ul className="space-y-1">
      {records.map((record, index) => (
        <li key={`${record.url}-${index}`}>
          <a
            href={record.url || '#'}
            target="_blank"
            rel="noreferrer noopener"
            className="inline-flex items-center gap-1.5 text-sm text-[var(--web-link)] hover:underline"
          >
            <ExternalLink size={12} className="shrink-0" />
            {record.title || `${record.type || 'Source'} ${record.id ?? ''}`.trim()}
          </a>
        </li>
      ))}
    </ul>
  );
}

const IngredientRow: React.FC<{
  item: AnalysisIngredient;
  index: number;
  name: string;
  isOpen: boolean;
  onToggle: () => void;
  onNameChange: (index: number, value: string) => void;
  onRecheck: (index: number, value: string) => void;
}> = ({ item, index, name, isOpen, onToggle, onNameChange, onRecheck }) => {
  const signal = signalStyle(item.safety?.overall_signal);
  const strength = item.evidence?.evidence_strength || 'Insufficient';
  const pubchem = item.research?.pubchem;
  const papers = item.research?.pubmed?.papers ?? [];
  const unknown = item.safety?.what_is_unknown ?? [];

  return (
    <div className="report-block border-b border-[var(--report-rule)] last:border-b-0">
      <div className="flex flex-col gap-3 py-4 sm:flex-row sm:items-start">
        <span className="font-mono text-[11px] tracking-[0.15em] text-[var(--report-muted)] sm:pt-2">
          {String(index + 1).padStart(2, '0')}
        </span>

        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <input
              value={name}
              onChange={(event) => onNameChange(index, event.target.value)}
              aria-label={`Ingredient ${index + 1} name`}
              className="min-w-[10rem] flex-1 border-b border-transparent bg-transparent text-base font-medium text-[var(--report-ink)] outline-none transition-colors hover:border-[var(--report-border)] focus:border-[var(--report-focus)]"
            />
            <Chip label={signal.label} color={signal.color} />
            <Chip label={`Evidence: ${strength}`} color={strengthColor(strength)} />
            {item.research_status && (
              <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-[var(--report-muted)]">
                {item.research_status.replace(/_/g, ' ')}
              </span>
            )}
          </div>

          {item.safety?.consumer_note && (
            <p className="mt-2 text-sm leading-relaxed text-[var(--report-ink-strong)]">
              {item.safety.consumer_note}
            </p>
          )}

          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1">
            <button
              type="button"
              onClick={onToggle}
              className="inline-flex items-center gap-1 font-mono text-[10px] uppercase tracking-[0.15em] text-[var(--report-muted)] hover:text-[var(--report-ink)]"
            >
              <ChevronDown
                size={12}
                className={`transition-transform ${isOpen ? 'rotate-180' : ''}`}
              />
              {isOpen ? 'Hide detail' : 'Show detail'}
            </button>
            <button
              type="button"
              onClick={() => onRecheck(index, name)}
              className="font-mono text-[10px] uppercase tracking-[0.15em] text-[var(--report-muted)] hover:text-[var(--report-ink)]"
            >
              Re-check
            </button>
          </div>

          {isOpen && (
            <div className="mt-4 space-y-5 rounded-xl border border-[var(--report-border)] bg-[var(--report-glass)] p-4 sm:p-5">
              {item.evidence?.summary && (
                <p className="text-sm leading-relaxed text-[var(--report-ink-strong)]">
                  {item.evidence.summary}
                </p>
              )}

              <ListBlock title="Known facts" items={item.evidence?.known_facts} />
              <ListBlock title="Possible concerns" items={item.evidence?.possible_concerns} />
              <ListBlock title="What is unknown" items={unknown} />

              {(item.safety?.irritation_or_sensitization ||
                item.safety?.toxicity_context ||
                item.safety?.usage_context) && (
                <div className="space-y-3 border-t border-[var(--report-rule)] pt-4">
                  {item.safety?.irritation_or_sensitization && (
                    <Line label="Irritation">{item.safety.irritation_or_sensitization}</Line>
                  )}
                  {item.safety?.toxicity_context && (
                    <Line label="Toxicity">{item.safety.toxicity_context}</Line>
                  )}
                  {item.safety?.usage_context && (
                    <Line label="Use context">{item.safety.usage_context}</Line>
                  )}
                </div>
              )}

              {pubchem && (
                <div className="border-t border-[var(--report-rule)] pt-4">
                  <h4 className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-[0.15em] text-[var(--report-muted)]">
                    <FlaskConical size={12} />
                    PubChem
                  </h4>
                  {pubchem.found ? (
                    <div className="mt-2 space-y-1.5">
                      {pubchem.cid != null && <Line label="CID">{String(pubchem.cid)}</Line>}
                      {pubchem.molecular_formula && (
                        <Line label="Formula">{pubchem.molecular_formula}</Line>
                      )}
                      {pubchem.molecular_weight != null && (
                        <Line label="Weight">{`${pubchem.molecular_weight} g/mol`}</Line>
                      )}
                      {pubchem.iupac_name && <Line label="IUPAC">{pubchem.iupac_name}</Line>}
                      {pubchem.url && (
                        <a
                          href={pubchem.url}
                          target="_blank"
                          rel="noreferrer noopener"
                          className="inline-flex items-center gap-1.5 text-sm text-[var(--web-link)] hover:underline"
                        >
                          <ExternalLink size={12} />
                          View PubChem record
                        </a>
                      )}
                    </div>
                  ) : (
                    <p className="mt-2 text-sm text-[var(--report-muted)]">
                      No PubChem compound record was found for this name.
                    </p>
                  )}
                </div>
              )}

              {papers.length > 0 && (
                <div className="border-t border-[var(--report-rule)] pt-4">
                  <h4 className="font-mono text-[10px] uppercase tracking-[0.15em] text-[var(--report-muted)]">
                    PubMed records ({papers.length})
                  </h4>
                  <ul className="mt-2 space-y-2">
                    {papers.map((paper, paperIndex) => (
                      <li key={`${paper.pmid}-${paperIndex}`} className="text-sm">
                        <a
                          href={paper.url || '#'}
                          target="_blank"
                          rel="noreferrer noopener"
                          className="text-[var(--report-ink-strong)] hover:text-[var(--web-link)] hover:underline"
                        >
                          {paper.title || '(untitled record)'}
                        </a>
                        <span className="ml-2 font-mono text-[10px] text-[var(--report-muted)]">
                          {[paper.journal, paper.pubdate, paper.pmid && `PMID ${paper.pmid}`]
                            .filter(Boolean)
                            .join(' · ')}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {item.evidence?.source_records && item.evidence.source_records.length > 0 && (
                <div className="border-t border-[var(--report-rule)] pt-4">
                  <h4 className="font-mono text-[10px] uppercase tracking-[0.15em] text-[var(--report-muted)]">
                    Sources
                  </h4>
                  <div className="mt-2">
                    <Records records={item.evidence.source_records} />
                  </div>
                </div>
              )}

              <ListBlock title="Evidence limitations" items={item.evidence?.limitations} />
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export const ReportCard: React.FC<ReportCardProps> = ({
  result,
  names,
  webEnabled,
  evidenceEnabled,
  onNameChange,
  onRecheck,
}) => {
  const [openRows, setOpenRows] = useState<Record<number, boolean>>({});
  const ingredients = result.ingredients ?? [];
  const research = (result.research_summary ?? {}) as Record<string, unknown>;
  const evidence = (result.evidence_summary ?? {}) as Record<string, unknown>;

  const stats: Array<{ label: string; value: unknown }> = [
    { label: 'Researched', value: research.researched },
    { label: 'Partial', value: research.partially_researched },
    { label: 'Not found', value: research.not_found },
    { label: 'With literature', value: evidence.with_literature },
  ].filter((stat) => stat.value != null);

  const toggle = (index: number) =>
    setOpenRows((current) => ({ ...current, [index]: !current[index] }));

  return (
    <article className="report-card glass-panel rounded-2xl p-5 text-[var(--report-ink)] shadow-2xl sm:p-8">
      {/* Header */}
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-[var(--report-rule)] pb-5">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight text-[var(--report-ink)] sm:text-3xl">
            {result.product_name || 'Untitled product'}
          </h2>
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-[10px] uppercase tracking-[0.15em] text-[var(--report-muted)]">
            {result.product_type && <span>{result.product_type}</span>}
            <span>{ingredients.length} ingredients</span>
            {typeof result.gemini_calls === 'number' && (
              <span>{result.gemini_calls} Gemini call(s)</span>
            )}
            <span>{evidenceEnabled ? 'evidence on' : 'evidence off'}</span>
            <span>{webEnabled ? 'web on' : 'web off'}</span>
          </div>
        </div>
        <button
          type="button"
          onClick={() => window.print()}
          className="print:hidden inline-flex items-center gap-2 rounded-full border border-[var(--report-border)] px-4 py-2 font-mono text-[10px] uppercase tracking-[0.15em] text-[var(--report-ink-strong)] hover:bg-white/5"
        >
          <Printer size={13} />
          Print
        </button>
      </header>

      {/* Overview */}
      {result.product_overview && (
        <section className="report-block mt-5">
          <h3 className="font-mono text-[10px] uppercase tracking-[0.15em] text-[var(--report-muted)]">
            Product overview
          </h3>
          <p className="mt-2 text-sm leading-relaxed text-[var(--report-ink-strong)]">
            {result.product_overview}
          </p>
        </section>
      )}

      {/* Summary counts */}
      {stats.length > 0 && (
        <section className="report-block mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
          {stats.map((stat) => (
            <div
              key={stat.label}
              className="rounded-xl border border-[var(--report-border)] bg-[var(--report-glass)] px-3 py-2.5"
            >
              <div className="text-xl font-semibold text-[var(--report-ink)]">
                {String(stat.value)}
              </div>
              <div className="font-mono text-[10px] uppercase tracking-[0.15em] text-[var(--report-muted)]">
                {stat.label}
              </div>
            </div>
          ))}
        </section>
      )}

      {/* Notable findings */}
      {result.notable_findings && result.notable_findings.length > 0 && (
        <section className="report-block mt-5">
          <h3 className="font-mono text-[10px] uppercase tracking-[0.15em] text-[var(--report-muted)]">
            Notable findings
          </h3>
          <ListBlock title="" items={result.notable_findings} />
        </section>
      )}

      {/* Ingredients */}
      <section className="mt-6">
        <h3 className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.15em] text-[var(--report-muted)]">
          <Info size={12} />
          Ingredient by ingredient
        </h3>
        <div className="mt-2">
          {ingredients.map((item, index) => (
            <IngredientRow
              key={`${item.ingredient}-${index}`}
              item={item}
              index={index}
              name={names[index] ?? item.input_name ?? item.ingredient}
              isOpen={Boolean(openRows[index])}
              onToggle={() => toggle(index)}
              onNameChange={onNameChange}
              onRecheck={onRecheck}
            />
          ))}
        </div>
      </section>

      {/* Limitations */}
      {result.limitations && result.limitations.length > 0 && (
        <section className="report-block mt-6 border-t border-[var(--report-rule)] pt-5">
          <h3 className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.15em] text-[var(--report-muted)]">
            <AlertTriangle size={12} />
            Limitations
          </h3>
          <ListBlock title="" items={result.limitations} />
        </section>
      )}

      {/* Guidance */}
      {result.consumer_guidance && (
        <section className="report-block mt-6 flex gap-3 rounded-xl border border-[var(--notice-border)] px-4 py-3"
          style={{ backgroundColor: 'var(--notice-bg)' }}
        >
          <Info size={15} className="mt-0.5 shrink-0" style={{ color: 'var(--notice-ink)' }} />
          <div>
            <h3
              className="font-mono text-[10px] uppercase tracking-[0.15em]"
              style={{ color: 'var(--notice-ink)' }}
            >
              Consumer guidance
            </h3>
            <p className="mt-1 text-sm leading-relaxed" style={{ color: 'var(--notice-ink)' }}>
              {result.consumer_guidance}
            </p>
          </div>
        </section>
      )}

      {/* Sources */}
      {result.sources && result.sources.length > 0 && (
        <section className="report-block mt-6 border-t border-[var(--report-rule)] pt-5">
          <h3 className="font-mono text-[10px] uppercase tracking-[0.15em] text-[var(--report-muted)]">
            Sources ({result.sources.length})
          </h3>
          <div className="mt-2">
            <SourceLinks links={result.sources} />
          </div>
        </section>
      )}

      {/* Disclaimer */}
      {result.disclaimer && (
        <footer className="mt-6 border-t border-[var(--report-rule)] pt-4">
          <p className="font-mono text-[10px] leading-relaxed text-[var(--report-muted)]">
            {result.disclaimer}
          </p>
        </footer>
      )}
    </article>
  );
};

export default ReportCard;
