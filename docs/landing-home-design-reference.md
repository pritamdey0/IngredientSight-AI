# Landing Page + Home Page — Exact Design Reference

Copy-paste reference for re-creating the **same landing page and home page design**
in a new project (any backend/approach). Every block below is the **exact** code
currently used in this project.

---

## 0. Page map

| Page | File | Background |
| --- | --- | --- |
| **Landing** | `src/components/NovaLandingPage.tsx` | Scroll-scrubbed video (`ScrollVideoBackground.tsx`) |
| **Home / Analyzer** | `src/components/Analyzer.tsx` | Fixed `<img>` image (`/assets/ascii-magic-1.png`) + gradients |

The two pages are switched in `src/App.tsx` via a `landing | analyzer` view state
(no router — plain hash + `useState`).

Shared design primitives:
- `src/components/Reveal.tsx` — scroll/entrance fade-up wrapper
- `src/components/CustomCursor.tsx` — desktop-only custom cursor
- `src/components/core/spotlight.tsx` — decorative corner light leak
- `src/components/core/text-roll.tsx` — per-character rise animation

---

## 1. Dependencies & tooling

`package.json` (design-relevant parts):

```json
{
  "type": "module",
  "dependencies": {
    "framer-motion": "^14.12.0",
    "lucide-react": "^0.475.0",
    "react": "^19.0.0",
    "react-dom": "^19.0.0"
  },
  "devDependencies": {
    "@tailwindcss/vite": "^4.0.7",
    "@vitejs/plugin-react": "^4.3.4",
    "tailwindcss": "^4.0.7",
    "typescript": "^5.7.3",
    "vite": "^6.1.0"
  }
}
```

- **Tailwind v4** via the `@tailwindcss/vite` plugin — there is **no `tailwind.config.js`**.
  All config lives in `src/index.css` (`@import "tailwindcss";`).
- **Inter** font loaded from Google Fonts in `index.html`.
- Icons from `lucide-react`; animation from `framer-motion`.

`vite.config.ts`:

```ts
/// <reference types="vitest/config" />
import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import path from 'path';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const backendPort = Number(env.VITE_BACKEND_PORT || 8000);
  const backendHost = env.VITE_BACKEND_HOST || 'localhost';
  const target = `http://${backendHost}:${backendPort}`;

  return {
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: {
        '@': path.resolve(__dirname, './src'),
      },
    },
    server: {
      port: 5173,
      host: true,
      proxy: {
        '/api': {
          target,
          changeOrigin: true,
          secure: false,
          configure: (proxy) => {
            proxy.on('error', (err) => {
              console.error(`[proxy] ${err.message} - is the API running on ${target}?`);
            });
          },
        },
      },
    },
    preview: {
      port: 4173,
    },
    build: {
      outDir: 'dist',
      sourcemap: false,
      chunkSizeWarningLimit: 1200,
    },
  };
});
```

---

## 2. `index.html`

```html
<!DOCTYPE html>
<html lang="en" class="scroll-smooth">
  <head>
    <meta charset="UTF-8" />
    <link rel="icon" type="image/svg+xml" href="/favicon.svg" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>IngredientSight AI — EU cosmetic ingredient checker</title>
    <meta name="description" content="Check a cosmetic ingredient list against the EU CosIng annexes and ECHA CLP classifications. Sourced, cited, and not scored." />

    <!-- Google Fonts: Inter -->
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
  </head>
  <body class="bg-[#0a0a0a] text-white antialiased font-sans selection:bg-white/20 selection:text-white">
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

---

## 3. `src/main.tsx`

```tsx
import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import './index.css';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
```

---

## 4. `src/index.css`

Design tokens (dark glass + status colors), animations, and print rules.

```css
@import "tailwindcss";

@layer base {
  :root {
    --font-sans: 'Inter', system-ui, -apple-system, sans-serif;
    /* Real monospace for the technical labels that the landing page already uses. */
    --font-mono: ui-monospace, 'SFMono-Regular', 'Cascadia Mono', 'Segoe UI Mono', Menlo, Consolas,
      monospace;

    /* ── Report design tokens ────────────────────────────────────────────────
       One translucent sheet on the DNA background, same language as the landing
       page: hairline rules, mono labels, status colour only on rules and dots.
       ``--report-bg`` and the other fills are the opaque reference colours the
       contrast script uses; the sheet itself is ``--report-glass`` (85 %) over
       the brightest pixel of the asset, which still reaches AA. */
    --report-bg: #0b0c0f;
    --report-glass: rgba(11, 12, 15, 0.85);
    --report-border: #2a2f37;
    --report-rule: #21262d;
    --report-ink: #f2f4f7;
    --report-ink-strong: #dfe4ea;
    --report-muted: #9aa3ae;
    --report-focus: #93c5fd;

    /* One token per status: chips, 2 px rules and count dots all read from it.
       These are the tints that stay visible on the dark sheet; print redefines
       them as the dark values that belong on paper. */
    --status-prohibited: #fca5a5;
    --status-restricted: #fdba74;
    --status-permitted: #93c5fd;
    --status-verify: #fcd34d;
    --status-none: #94a3b8;
    --status-unidentified: #cbd5e1;
    --status-error: #fca5a5;

    --notice-bg: #2a2415;
    --notice-border: #fcd34d;
    --notice-ink: #fcd34d;

    --web-bg: #14161a;
    --web-border: #39404a;
    --web-ink: #c9cfd8;
    --web-muted: #9aa3ae;
    --web-link: #93c5fd;
  }

  body {
    font-family: var(--font-sans);
    background-color: #0a0a0a;
    color: #ffffff;
    overflow-x: hidden;
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
  }

  ::selection {
    background-color: rgba(255, 255, 255, 0.2);
    color: #ffffff;
  }

  /* Visible focus for every control in the report. */
  :where(button, a, input, summary, textarea):focus-visible {
    outline: 2px solid var(--report-focus);
    outline-offset: 2px;
  }
}

/* Custom scrollbar hiding */
::-webkit-scrollbar {
  display: none;
}
* {
  -ms-overflow-style: none;
  scrollbar-width: none;
}

/* Print: white paper, one card, no controls, no page break inside a block. */
@media print {
  :root {
    --report-bg: #ffffff;
    --report-border: #cbd5e1;
    --report-rule: #e2e8f0;
    --report-ink: #0f172a;
    --report-ink-strong: #1e293b;
    --report-muted: #475569;
    --report-focus: #1d4ed8;
    --status-verify: #b45309;
    --status-prohibited: #b91c1c;
    --status-restricted: #c2410c;
    --status-permitted: #1d4ed8;
    --status-none: #475569;
    --status-unidentified: #1e293b;
    --status-error: #b91c1c;
    --notice-bg: #fffbeb;
    --notice-border: #b45309;
    --notice-ink: #78350f;
    --web-bg: #f8fafc;
    --web-border: #cbd5e1;
    --web-ink: #334155;
    --web-muted: #475569;
    --web-link: #1d4ed8;
  }

  body,
  .report-page {
    background: #ffffff !important;
    color: #0f172a;
  }

  .print\:hidden {
    display: none !important;
  }

  .report-card {
    border: 1px solid #cbd5e1 !important;
    border-radius: 0 !important;
    box-shadow: none !important;
    background: #ffffff !important;
  }

  .report-block {
    break-inside: avoid;
    page-break-inside: avoid;
  }

  .report-card,
  .report-card * {
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }
}

.glass-panel {
  background: rgba(18, 18, 18, 0.75);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  border: 1px solid rgba(255, 255, 255, 0.08);
}

.glass-panel-light {
  background: rgba(255, 255, 255, 0.03);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border: 1px solid rgba(255, 255, 255, 0.1);
}

/* ── Entrance motion ────────────────────────────────────────────────────────
   Used by TextRoll and the analyzer's upload panel. Nothing here is required
   to read the page, so reduced-motion users simply get the final frame. */
@keyframes roll-char {
  from {
    opacity: 0;
    transform: translateY(0.45em);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

@keyframes rise-in {
  from {
    opacity: 0;
    transform: translateY(16px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.roll-char {
  display: inline-block;
  animation: roll-char 640ms cubic-bezier(0.22, 1, 0.36, 1) both;
}

.rise-in {
  animation: rise-in 700ms cubic-bezier(0.22, 1, 0.36, 1) both;
}

@media (prefers-reduced-motion: reduce) {
  .roll-char,
  .rise-in {
    animation: none;
  }
}
```

---

## 5. `src/App.tsx` — page switcher (landing ⇄ home)

```tsx
import React, { useEffect, useState } from 'react';
import { Analyzer } from './components/Analyzer';
import { CustomCursor } from './components/CustomCursor';
import { NovaLandingPage } from './components/NovaLandingPage';

type View = 'landing' | 'analyzer';

const viewFromHash = (): View => (window.location.hash === '#analyzer' ? 'analyzer' : 'landing');

export const App: React.FC = () => {
  const [view, setView] = useState<View>(viewFromHash);

  // The hash keeps the current page on reload and makes the browser back
  // button work without adding a router.
  useEffect(() => {
    const sync = () => setView(viewFromHash());
    window.addEventListener('hashchange', sync);
    return () => window.removeEventListener('hashchange', sync);
  }, []);

  const go = (next: View) => {
    window.location.hash = next === 'analyzer' ? 'analyzer' : '';
    setView(next);
    window.scrollTo({ top: 0 });
  };

  return (
    <div className="relative min-h-screen bg-[#0a0a0a] font-sans text-white selection:bg-white/20 selection:text-white">
      {view === 'landing' ? (
        <>
          <CustomCursor />
          <NovaLandingPage onOpenAnalyzer={() => go('analyzer')} />
        </>
      ) : (
        <Analyzer onBackToLanding={() => go('landing')} />
      )}
    </div>
  );
};

export default App;
```

---

## 6. LANDING PAGE — `src/components/NovaLandingPage.tsx`

Structure: fixed translucent navbar → hero section (service list / intro copy / badge / H1)
→ **`h-[80vh]` spacer** (required for video scroll-scrubbing) → capability section
(badge / copy / H2 / CTA / frosted 3-row panel). Background is the fixed video layer.

```tsx
import React from 'react';
import { Hexagon, ChevronRight } from 'lucide-react';
import { ScrollVideoBackground } from './ScrollVideoBackground';
import { Reveal } from './Reveal';

interface NovaLandingPageProps {
  onOpenAnalyzer: () => void;
}

export const NovaLandingPage: React.FC<NovaLandingPageProps> = ({ onOpenAnalyzer }) => {
  return (
    <div className="relative min-h-screen bg-[#0a0a0a] text-white selection:bg-white/20 selection:text-white font-sans overflow-x-hidden">
      {/* Scroll Video Background (Fixed z-0) */}
      <ScrollVideoBackground />

      {/* Content Layer (Relative z-10) */}
      <div className="relative z-10 w-full">
        {/* Fixed Navbar */}
        <nav className="fixed top-0 left-0 right-0 z-50 w-full border-b border-white/15 bg-black/30 backdrop-blur-md px-5 sm:px-8 md:px-12 py-4 flex items-center justify-between">
          {/* Brand Logo */}
          <Reveal delayMs={0}>
            <div
              className="flex items-center gap-2.5 cursor-pointer"

            >
              <Hexagon size={24} strokeWidth={1.5} className="text-white" />
              <span className="text-lg sm:text-xl font-medium tracking-tight text-white">
                IngredientSight AI
              </span>
            </div>
          </Reveal>
        </nav>

        {/* Main Sections */}
        <main className="px-5 sm:px-8 md:px-12 pt-24 sm:pt-28 pb-12 md:pb-16 max-w-7xl mx-auto">
          {/* SECTION ONE — HERO */}
          <section className="min-h-screen supports-[height:100svh]:min-h-[100svh] flex flex-col justify-between pt-8 pb-12">
            {/* Top Row */}
            <div className="flex flex-col gap-8 sm:flex-row sm:items-start justify-between">
              {/* Left Service List */}
              <div className="flex flex-col gap-2">
                <Reveal delayMs={150}>
                  <div className="font-mono text-xs uppercase tracking-[0.15em] text-white/90 drop-shadow-md">
                    / INCI LIST + LABEL OCR
                  </div>
                </Reveal>
                <Reveal delayMs={270}>
                  <div className="font-mono text-xs uppercase tracking-[0.15em] text-white/90 drop-shadow-md">
                    / EU COSING ANNEX LOOKUP
                  </div>
                </Reveal>
                <Reveal delayMs={390}>
                  <div className="font-mono text-xs uppercase tracking-[0.15em] text-white/90 drop-shadow-md">
                    / ECHA CLP HAZARD CODES
                  </div>
                </Reveal>
              </div>

              {/* Right Intro Copy */}
              <Reveal delayMs={300} className="max-w-sm sm:text-right">
                <p className="text-lg sm:text-xl leading-relaxed text-white drop-shadow-md font-sans">
                  Every name on the label, checked against the official EU annexes and ECHA CLP
                  classifications, with the source printed next to each fact.
                </p>
              </Reveal>
            </div>

            {/* Bottom Row */}
            <div className="flex flex-col gap-8 md:flex-row md:items-end justify-between mt-12">
              {/* Left Side */}
              <div>
                {/* Left-Accent Badge */}
                <Reveal delayMs={150}>
                  <div className="inline-block border-l-2 border-white bg-white/15 px-3 py-1.5 backdrop-blur-md mb-5">
                    <span className="font-mono text-[11px] uppercase tracking-[0.15em] text-white">
                      REGULATORY LOOKUP ENGINE
                    </span>
                  </div>
                </Reveal>

                {/* H1 Headline */}
                <Reveal delayMs={280}>
                  <h1 className="text-5xl sm:text-6xl lg:text-7xl font-normal leading-[1.05] tracking-tight text-white drop-shadow-lg max-w-2xl">
                    Sourced. Cited.
                    <br />
                    Not Scored.
                  </h1>
                </Reveal>
              </div>
            </div>
          </section>

          {/* MID SPACER DIV (Critical for Video Scroll-Scrubbing) */}
          <div className="h-[80vh]" aria-hidden="true" />

          {/* SECTION TWO — CAPABILITY */}
          <section className="min-h-screen supports-[height:100svh]:min-h-[100svh] flex flex-col justify-between pt-8 pb-12">
            {/* Top Row */}
            <div className="flex flex-col gap-6 sm:flex-row sm:items-start justify-between">
              {/* Left Badge */}
              <Reveal delayMs={120}>
                <div className="inline-block border-l-2 border-white bg-white/15 px-3 py-1.5 backdrop-blur-md">
                  <span className="font-mono text-[11px] uppercase tracking-[0.15em] text-white">
                    WHAT THE DATASET SAYS, NOTHING MORE
                  </span>
                </div>
              </Reveal>

              {/* Right Copy */}
              <Reveal delayMs={220} className="max-w-sm sm:text-right">
                <p className="text-lg sm:text-xl leading-relaxed text-white drop-shadow-md">
                  One deterministic lookup per ingredient. No risk score, no grade, and the same
                  result every time you run it.
                </p>
              </Reveal>
            </div>

            {/* Bottom Area */}
            <div className="flex-1 flex flex-col justify-end gap-12 md:flex-row md:items-end md:justify-between gap-16 mt-16">
              {/* Left Column */}
              <div className="max-w-xl">
                {/* H2 Headline */}
                <Reveal delayMs={180}>
                  <h2 className="text-5xl sm:text-6xl lg:text-7xl font-normal leading-[1.05] tracking-tight text-white drop-shadow-lg">
                    Check a label
                    <br />
                    in seconds.
                  </h2>
                </Reveal>

                {/* Body */}
                <Reveal delayMs={320}>
                  <p className="mt-6 max-w-md text-sm sm:text-base text-white/80 drop-shadow-md leading-relaxed">
                    Paste the INCI list or photograph the pack. Each name is matched to its annex
                    entry, concentration limit and CLP hazard codes, or plainly marked as having no
                    data in the dataset.
                  </p>
                </Reveal>

                {/* CTAs */}
                <Reveal delayMs={420}>
                  <div className="mt-8 flex flex-wrap gap-3">
                    <button
                      onClick={onOpenAnalyzer}
                      className="rounded-full border border-white/25 bg-white/10 backdrop-blur-md px-6 py-3 text-xs sm:text-sm font-medium text-white hover:bg-white/20 transition-colors cursor-pointer shadow-lg"
                    >
                      Check an ingredient list
                    </button>
                  </div>
                </Reveal>
              </div>

              {/* Right — Frosted Capability Panel */}
              <div className="w-full max-w-md rounded-2xl border border-white/15 bg-white/10 backdrop-blur-md px-5 sm:px-6 shadow-2xl">
                {/* Row 01 */}
                <Reveal delayMs={300}>
                  <div
                    className="flex gap-5 py-5 border-b border-white/15 group cursor-pointer"

                  >
                    <span className="font-mono text-[11px] tracking-[0.15em] text-white/55 pt-1">
                      01
                    </span>
                    <div className="flex-1">
                      <div className="flex items-center justify-between">
                        <h3 className="text-base sm:text-lg font-medium text-white">
                          Label photo OCR
                        </h3>

                      </div>
                      <p className="mt-1.5 text-sm leading-relaxed text-white/70">
                        Local text recognition turns a photo of the ingredient panel into a list you
                        can correct before anything is checked.
                      </p>
                    </div>
                  </div>
                </Reveal>

                {/* Row 02 */}
                <Reveal delayMs={410}>
                  <div
                    className="flex gap-5 py-5 border-b border-white/15 group cursor-pointer"

                  >
                    <span className="font-mono text-[11px] tracking-[0.15em] text-white/55 pt-1">
                      02
                    </span>
                    <div className="flex-1">
                      <div className="flex items-center justify-between">
                        <h3 className="text-base sm:text-lg font-medium text-white">
                          Annex status per name
                        </h3>

                      </div>
                      <p className="mt-1.5 text-sm leading-relaxed text-white/70">
                        Prohibited, restricted, on a positive list, no annex entry found or not
                        identified, taken straight from the CosIng annex columns.
                      </p>
                    </div>
                  </div>
                </Reveal>

                {/* Row 03 */}
                <Reveal delayMs={520}>
                  <div
                    className="flex gap-5 py-5 group cursor-pointer"

                  >
                    <span className="font-mono text-[11px] tracking-[0.15em] text-white/55 pt-1">
                      03
                    </span>
                    <div className="flex-1">
                      <div className="flex items-center justify-between">
                        <h3 className="text-base sm:text-lg font-medium text-white">
                          Every fact has a source
                        </h3>

                      </div>
                      <p className="mt-1.5 text-sm leading-relaxed text-white/70">
                        Limits, CMR categories and CLP codes are printed with the annex entry and
                        dataset snapshot they came from. Optional web context stays separate.
                      </p>
                    </div>
                  </div>
                </Reveal>
              </div>
            </div>
          </section>
        </main>
      </div>
    </div>
  );
};

export default NovaLandingPage;
```

> Note: `ChevronRight` is imported but currently unused. Remove the import if you
> don't add a chevron.

---

## 7. Landing background — `src/components/ScrollVideoBackground.tsx`

Fixed full-screen canvas that draws the current video frame. Video playhead is
driven **only** by scroll position, with lerp smoothing for a scrub effect.
Swap `VIDEO_URL` for your own asset.

```tsx
import React, { useEffect, useRef, useState } from 'react';

const VIDEO_URL =
  'https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20260729_102822_0e6c87e8-c141-4744-bf32-ad30db296371.mp4';

export const ScrollVideoBackground: React.FC = () => {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [isVideoLoaded, setIsVideoLoaded] = useState(false);

  const targetProgressRef = useRef(0);
  const smoothedProgressRef = useRef(0);

  // 1. Scroll listener -> Target Progress calculation
  useEffect(() => {
    const handleScroll = () => {
      const scrollY = window.scrollY;
      const totalHeight = document.documentElement.scrollHeight - window.innerHeight;
      const progress = totalHeight > 0 ? Math.min(1, Math.max(0, scrollY / totalHeight)) : 0;
      targetProgressRef.current = progress;
    };

    window.addEventListener('scroll', handleScroll, { passive: true });
    handleScroll();
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  // 2. Smooth Lerp Scroll-Scrubbing & Canvas Drawing
  useEffect(() => {
    let animId: number;

    const render = () => {
      const video = videoRef.current;
      const canvas = canvasRef.current;

      if (video && video.duration && !isNaN(video.duration) && video.duration > 0) {
        // Lerp physics: smoothed += (target - smoothed) * 0.08 for ultra smooth motion
        smoothedProgressRef.current += (targetProgressRef.current - smoothedProgressRef.current) * 0.08;
        const targetTime = smoothedProgressRef.current * Math.max(0.1, video.duration - 0.05);

        // Seek video smoothly if delta is significant and not already seeking
        if (Math.abs(video.currentTime - targetTime) > 0.05 && !video.seeking) {
          const v = video as HTMLVideoElement & { fastSeek?: (t: number) => void };
          if (typeof v.fastSeek === 'function') {
            v.fastSeek(targetTime);
          } else {
            v.currentTime = targetTime;
          }
        }

        // Draw current frame to canvas for smooth hardware-accelerated rendering
        if (canvas && video.videoWidth > 0 && video.videoHeight > 0) {
          const ctx = canvas.getContext('2d');
          if (ctx) {
            const dpr = Math.min(window.devicePixelRatio || 1, 2);
            const w = window.innerWidth;
            const h = window.innerHeight;

            if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
              canvas.width = w * dpr;
              canvas.height = h * dpr;
            }

            ctx.save();
            ctx.scale(dpr, dpr);

            // Object-cover calculation
            const imgRatio = video.videoWidth / video.videoHeight;
            const screenRatio = w / h;

            let drawW, drawH, drawX, drawY;
            if (screenRatio > imgRatio) {
              drawW = w;
              drawH = w / imgRatio;
              drawX = 0;
              drawY = (h - drawH) / 2;
            } else {
              drawH = h;
              drawW = h * imgRatio;
              drawX = (w - drawW) / 2;
              drawY = 0;
            }

            ctx.clearRect(0, 0, w, h);
            ctx.drawImage(video, drawX, drawY, drawW, drawH);
            ctx.restore();
          }
        }
      }

      animId = requestAnimationFrame(render);
    };

    animId = requestAnimationFrame(render);
    return () => cancelAnimationFrame(animId);
  }, []);

  const handleLoadedData = () => {
    setIsVideoLoaded(true);
    if (videoRef.current) {
      videoRef.current.pause(); // Pause autoplay so video is driven strictly by scroll
    }
  };

  return (
    <div className="fixed inset-0 z-0 bg-[#0a0a0a] overflow-hidden pointer-events-none select-none">
      {/* 1. Cinematic Gradient & Glow Placeholder (Prevents Initial Black Flash) */}
      <div className="absolute inset-0 z-0 bg-[#0a0a0a]">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_50%_40%,rgba(40,60,90,0.35),rgba(10,10,10,0.95))] animate-pulse" />
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_70%_70%,rgba(200,120,50,0.15),transparent_50%)]" />
      </div>

      {/* 2. Invisible Video Element (Used as frame source) */}
      <video
        ref={videoRef}
        src={VIDEO_URL}
        muted
        playsInline
        preload="auto"
        onCanPlay={handleLoadedData}
        onLoadedData={handleLoadedData}
        className="hidden"
      />

      {/* 3. Hardware-Accelerated Canvas Element (Smooth 60fps rendering) */}
      <canvas
        ref={canvasRef}
        className={`absolute inset-0 w-full h-full object-cover z-1 transition-opacity duration-700 ${
          isVideoLoaded ? 'opacity-100' : 'opacity-0'
        }`}
      />

      {/* 4. Ambient Vignette & Contrast Gradient Overlay */}
      <div className="absolute inset-0 z-2 bg-gradient-to-b from-black/60 via-black/20 to-black/80 pointer-events-none" />
    </div>
  );
};

export default ScrollVideoBackground;
```

---

## 8. Shared: `src/components/Reveal.tsx`

Fade-up on intersect, with an immediate in-viewport check and a 1s safety fallback.

```tsx
import React, { useEffect, useRef, useState } from 'react';

interface RevealProps {
  children: React.ReactNode;
  delayMs?: number;
  className?: string;
}

export const Reveal: React.FC<RevealProps> = ({ children, delayMs = 0, className = '' }) => {
  const [isVisible, setIsVisible] = useState(false);
  const ref = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    // Immediate check if element is already in viewport
    if (ref.current) {
      const rect = ref.current.getBoundingClientRect();
      if (rect.top < window.innerHeight && rect.bottom > 0) {
        setIsVisible(true);
      }
    }

    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setIsVisible(true);
          if (ref.current) observer.unobserve(ref.current);
        }
      },
      { threshold: 0.05, rootMargin: '50px' }
    );

    if (ref.current) {
      observer.observe(ref.current);
    }

    // Safety fallback: force visibility after 1 second so text is never stuck hidden
    const fallbackTimer = setTimeout(() => {
      setIsVisible(true);
    }, 1000);

    return () => {
      observer.disconnect();
      clearTimeout(fallbackTimer);
    };
  }, []);

  return (
    <div
      ref={ref}
      className={`transition-all duration-700 ease-out will-change-transform ${
        isVisible ? 'translate-y-0 opacity-100' : 'translate-y-6 opacity-0'
      } ${className}`}
      style={{ transitionDelay: `${delayMs}ms` }}
    >
      {children}
    </div>
  );
};

export default Reveal;
```

---

## 9. Shared: `src/components/CustomCursor.tsx`

Desktop-only (`≥1024px`, non-touch) custom cursor with `mix-blend-mode: exclusion`.

```tsx
import React, { useEffect, useState } from 'react';

export const CustomCursor: React.FC = () => {
  const [isVisible, setIsVisible] = useState(false);
  const [isDesktop, setIsDesktop] = useState(false);

  useEffect(() => {
    const checkDesktop = () => {
      setIsDesktop(window.innerWidth >= 1024 && !('ontouchstart' in window));
    };
    checkDesktop();
    window.addEventListener('resize', checkDesktop);
    return () => window.removeEventListener('resize', checkDesktop);
  }, []);

  useEffect(() => {
    if (!isDesktop) return;

    const cursorEl = document.getElementById('custom-cursor');
    if (!cursorEl) return;

    const handleMouseMove = (e: MouseEvent) => {
      cursorEl.style.left = `${e.clientX}px`;
      cursorEl.style.top = `${e.clientY}px`;
      if (!isVisible) setIsVisible(true);
    };

    const handleMouseLeave = () => setIsVisible(false);
    const handleMouseEnter = () => setIsVisible(true);

    window.addEventListener('mousemove', handleMouseMove);
    document.body.addEventListener('mouseleave', handleMouseLeave);
    document.body.addEventListener('mouseenter', handleMouseEnter);

    return () => {
      window.removeEventListener('mousemove', handleMouseMove);
      document.body.removeEventListener('mouseleave', handleMouseLeave);
      document.body.removeEventListener('mouseenter', handleMouseEnter);
    };
  }, [isDesktop, isVisible]);

  if (!isDesktop) return null;

  return (
    <div
      id="custom-cursor"
      className={`fixed pointer-events-none z-50 transition-opacity duration-300 ${
        isVisible ? 'opacity-100' : 'opacity-0'
      }`}
      style={{
        transform: 'translate(-50%, -50%)',
        mixBlendMode: 'exclusion',
        top: '-100px',
        left: '-100px',
      }}
    >
      <div className="w-12 h-12 flex items-center justify-center">
        <svg viewBox="0 0 48 48" width="48" height="48" fill="none">
          <circle cx="24" cy="24" r="22.75" stroke="white" strokeWidth="2.5" />
          {/* Custom Japanese decorative glyph */}
          <path
            d="M17 17H31V31H17V17ZM24 12V36M12 24H36"
            stroke="white"
            strokeWidth="2"
            strokeLinecap="round"
          />
        </svg>
      </div>
    </div>
  );
};
```

---

## 10. HOME PAGE — `src/components/Analyzer.tsx`

**Background**: fixed `<img src="/assets/ascii-magic-1.png" />` scaled `1.02`,
`opacity-60`, plus two gradient overlays (vertical + radial vignette).
**Structure**: fixed header → centered hero (mono kicker / `TextRoll` H1 / subtitle)
→ glass upload card with `Spotlight` → error line → results (`ReportCard`).

> The **design/background** parts are what you want to reuse. The data flow
> (`../lib/api`, `./report/ReportCard`) is app-specific — replace with your own
> logic. The design skeleton is the top half of the file.

```tsx
/** Analyzer page: animated hero + drag-and-drop OCR upload, then report sheet. */

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  AlertTriangle,
  ArrowLeft,
  Hexagon,
  Loader2,
  Upload,
  X,
} from 'lucide-react';
import { Analysis, analyzeImage, health, recheck } from '../lib/api';
import { Spotlight } from './core/spotlight';
import { TextRoll } from './core/text-roll';
import { ReportCard } from './report/ReportCard';

interface AnalyzerProps {
  onBackToLanding: () => void;
}

export const Analyzer: React.FC<AnalyzerProps> = ({ onBackToLanding }) => {
  const [productName, setProductName] = useState('');
  const [result, setResult] = useState<Analysis | null>(null);
  const [names, setNames] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [serverInfo, setServerInfo] = useState<{ web: boolean; ocr: boolean; evidence: boolean } | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const resultsRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let active = true;
    health()
      .then((info) => {
        if (active) {
          setServerInfo({
            web: info.web_context_enabled,
            ocr: info.ocr_available,
            evidence: info.evidence_enabled,
          });
        }
      })
      .catch(() => {
        if (active) setServerInfo({ web: false, ocr: true, evidence: false });
      });
    return () => { active = false; };
  }, []);

  const acceptResult = useCallback((analysis: Analysis) => {
    setResult(analysis);
    setNames(analysis.ingredients.map((item) => item.input_name));
    window.setTimeout(
      () => resultsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }),
      60,
    );
  }, []);

  const readImage = async (file: File) => {
    setLoading(true);
    setError(null);
    try {
      acceptResult(await analyzeImage(file, productName));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'The image could not be read.');
    } finally {
      setLoading(false);
    }
  };

  const handleFile = (file: File) => {
    if (!file.type.startsWith('image/')) {
      setError('Use a PNG, JPG, JPEG, WEBP or GIF image.');
      return;
    }
    void readImage(file);
  };

  const handleDrop = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragOver(false);
    const file = event.dataTransfer.files?.[0];
    if (file) handleFile(file);
  };

  const runRecheck = async (list: string[]) => {
    const cleaned = list.map((name) => name.trim()).filter(Boolean);
    if (cleaned.length === 0) {
      setError('At least one ingredient name is needed.');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      acceptResult(await recheck(cleaned, productName));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'The re-check failed.');
    } finally {
      setLoading(false);
    }
  };

  const recheckOne = (index: number, value: string) => {
    const updated = names.map((name, position) => (position === index ? value : name));
    setNames(updated);
    void runRecheck(updated);
  };

  return (
    <div className="report-page relative min-h-screen overflow-x-hidden bg-[#0a0a0a] text-white">
      {/* Background image */}
      <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden print:hidden" aria-hidden="true">
        <img
          src="/assets/ascii-magic-1.png"
          alt=""
          className="h-full w-full scale-[1.02] object-cover opacity-60"
        />
        <div className="absolute inset-0 bg-gradient-to-b from-black/70 via-black/45 to-black/85" />
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_center,transparent_20%,rgba(0,0,0,0.6)_100%)]" />
      </div>

      {/* Header */}
      <header className="fixed inset-x-0 top-0 z-40 flex items-center justify-between gap-4 border-b border-white/15 bg-black/30 px-5 py-4 backdrop-blur-md sm:px-8 md:px-12 print:hidden">
        <button
          type="button"
          onClick={onBackToLanding}
          title="Back to the landing page"
          className="group flex items-center gap-2.5"
        >
          <ArrowLeft
            size={16}
            className="text-white/45 transition-transform group-hover:-translate-x-0.5 group-hover:text-white"
          />
          <Hexagon size={22} strokeWidth={1.5} className="text-white" />
          <span className="text-lg font-medium tracking-tight text-white sm:text-xl">
            IngredientSight AI
          </span>
        </button>
        <span className="hidden font-mono text-[11px] uppercase tracking-[0.15em] text-white/45 sm:block">
          EU annex + ECHA CLP
        </span>
      </header>

      <main className="relative z-10 mx-auto w-full max-w-3xl px-5 pb-24 pt-28 sm:px-8 sm:pt-32 md:px-12">
        <section className="print:hidden">

          {/* ── Hero heading (new design) ── */}
          <div className="relative z-10 flex flex-col items-center pt-6 pb-6 px-6 text-center">
            <motion.span
              initial={{ opacity: 0, y: -12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5 }}
              className="text-[10px] font-mono text-zinc-500 uppercase tracking-[0.2em] mb-4 block"
            >
              AI-Powered Cosmetic Safety Platform
            </motion.span>

            <h1 className="text-4xl sm:text-5xl lg:text-6xl font-bold tracking-[-0.05em] leading-none">
              <TextRoll className="text-white">IngredientSight AI</TextRoll>
            </h1>

            <motion.p
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: 1, duration: 0.6 }}
              className="mt-4 text-sm text-zinc-500 font-mono tracking-normal max-w-md"
            >
              Upload a product label or enter a product name — the AI does the rest.
            </motion.p>
          </div>

          {/* ── Upload card ── */}
          <motion.section
            initial={{ opacity: 0, y: 24 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.3, duration: 0.6, ease: [0.22, 1, 0.36, 1] }}
            className="relative mt-6 rounded-3xl border border-white/10 bg-transparent shadow-2xl overflow-hidden"
          >
            <Spotlight
              className="from-white/10 via-transparent to-transparent blur-2xl"
              size={260}
            />

            <div className="relative z-10 p-6 sm:p-8">
              <div className="flex items-center gap-2 mb-6">
                <Upload className="w-4 h-4 text-zinc-400" />
                <span className="text-[11px] font-mono text-zinc-400 uppercase tracking-widest">
                  Upload &amp; Analyze
                </span>
              </div>

              {/* Optional product name */}
              <div className="mb-5">
                <label
                  htmlFor="product-name"
                  className="font-mono text-[10px] uppercase tracking-[0.15em] text-white/45"
                >
                  Product name (optional)
                </label>
                <input
                  id="product-name"
                  value={productName}
                  onChange={(e) => setProductName(e.target.value)}
                  placeholder="e.g. CeraVe Moisturising Cream"
                  maxLength={120}
                  className="mt-2 w-full border-b border-white/20 bg-transparent pb-2 text-sm text-white outline-none transition-colors placeholder:text-white/30 focus:border-white/60"
                />
              </div>

              {/* Drag-and-drop zone */}
              <div className="flex justify-center w-full">
                <motion.div
                  onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
                  onDragLeave={() => setDragOver(false)}
                  onDrop={handleDrop}
                  onClick={() => !loading && fileRef.current?.click()}
                  animate={{ borderColor: dragOver ? 'rgba(255,255,255,0.35)' : 'rgba(255,255,255,0.12)' }}
                  className="relative cursor-pointer rounded-2xl border border-white/10 bg-transparent p-8 flex flex-col items-center justify-center text-center gap-3 group hover:border-white/25 transition-colors w-full max-w-lg"
                >
                  <input
                    ref={fileRef}
                    type="file"
                    accept="image/png,image/jpeg,image/jpg,image/webp,image/gif"
                    onChange={(e) => { if (e.target.files?.[0]) handleFile(e.target.files[0]); }}
                    className="hidden"
                  />

                  <div className="w-12 h-12 rounded-2xl bg-white/8 border border-white/10 flex items-center justify-center group-hover:scale-110 transition-transform text-white">
                    {loading
                      ? <Loader2 className="w-5 h-5 animate-spin" />
                      : <Upload className="w-5 h-5" />}
                  </div>

                  <div>
                    <p className="text-sm font-semibold text-white uppercase tracking-tight">
                      {loading ? 'Reading image…' : 'Drop Image Here'}
                    </p>
                    <p className="text-[11px] text-zinc-600 font-mono mt-1 tracking-normal">
                      or click to browse · PNG · JPG · JPEG · WEBP
                    </p>
                  </div>

                  <p className="text-[10px] font-mono text-zinc-700 max-w-[14rem] leading-snug">
                    For best OCR results use a well-lit, in-focus photo of the ingredient list panel.
                  </p>

                  <AnimatePresence>
                    {dragOver && (
                      <motion.div
                        initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
                        className="absolute inset-0 rounded-2xl bg-blue-500/10 border-2 border-blue-400/40 flex items-center justify-center"
                      >
                        <span className="text-sm font-bold text-blue-300">Release to analyze</span>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </motion.div>
              </div>
            </div>
          </motion.section>

          {/* Error */}
          {error && (
            <div className="mt-6 flex items-start gap-2 border-l-2 border-[color:var(--status-error)] pl-3 text-[13px] leading-relaxed text-[var(--status-error)] print:hidden">
              <AlertTriangle size={13} className="mt-0.5 shrink-0" aria-hidden />
              <span>{error}</span>
              <button
                type="button"
                onClick={() => setError(null)}
                className="ml-auto text-white/40 hover:text-white"
                aria-label="Dismiss"
              >
                <X size={12} />
              </button>
            </div>
          )}
        </section>

        {result && (
          <div ref={resultsRef} className="mt-14 scroll-mt-24">
            <ReportCard
              result={result}
              names={names}
              webEnabled={serverInfo?.web ?? true}
              evidenceEnabled={serverInfo?.evidence ?? false}
              onNameChange={(index, value) =>
                setNames((current) =>
                  current.map((name, position) => (position === index ? value : name)),
                )
              }
              onRecheck={recheckOne}
            />
          </div>
        )}
      </main>
    </div>
  );
};

export default Analyzer;
```

---

## 11. Core primitives

### `src/components/core/spotlight.tsx`

```tsx
/**
 * Soft light leak in the corner of a panel. Purely decorative, no dependencies.
 */

import React from 'react';

export interface SpotlightProps {
  className?: string;
  size?: number;
}

export const Spotlight: React.FC<SpotlightProps> = ({ className = '', size = 260 }) => (
  <div
    aria-hidden="true"
    className={`pointer-events-none absolute -left-20 -top-24 select-none ${className}`}
    style={{
      width: size,
      height: size,
      background:
        'radial-gradient(circle at center, rgba(255,255,255,0.18) 0%, rgba(255,255,255,0.06) 45%, transparent 72%)',
    }}
  />
);

export default Spotlight;
```

### `src/components/core/text-roll.tsx`

```tsx
/**
 * Dependency-free TextRoll: each character rises into place on mount.
 *
 * The animation lives in `.roll-char` in `src/index.css` so it also honours
 * `prefers-reduced-motion`. The element that owns the text must carry the real
 * label (`aria-label`), because these spans are decorative.
 */

import React from 'react';

export interface TextRollProps {
  children: string;
  className?: string;
  delayMs?: number;
  staggerMs?: number;
}

export const TextRoll: React.FC<TextRollProps> = ({
  children,
  className = '',
  delayMs = 0,
  staggerMs = 26,
}) => {
  let cursor = 0;

  return (
    <span className={`inline-block ${className}`} aria-hidden="true">
      {children.split(' ').map((word, wordIndex, words) => {
        const characters = Array.from(word).map((character, index) => (
          <span
            key={`${character}-${index}`}
            className="roll-char"
            style={{ animationDelay: `${delayMs + (cursor + index) * staggerMs}ms` }}
          >
            {character}
          </span>
        ));
        cursor += word.length;

        return (
          <React.Fragment key={`${word}-${wordIndex}`}>
            <span className="inline-block whitespace-nowrap">{characters}</span>
            {wordIndex < words.length - 1 ? ' ' : null}
          </React.Fragment>
        );
      })}
    </span>
  );
};

export default TextRoll;
```

---

## 12. Background assets

Place in `public/assets/`:

- **Landing (video)** — referenced by `ScrollVideoBackground.tsx` via `VIDEO_URL`
  (currently a CloudFront-hosted `.mp4`). Replace with your own file, e.g.
  `/assets/hero_video.mp4` (a copy already exists in `public/assets/`).
- **Home (image)** — `public/assets/ascii-magic-1.png` (ASCII-art style image on
  a black background).
- Other decorative assets already in `public/assets/`: `ascii-dna.webp`,
  `ascii-dna-sm.webp`, `ascii-magic-1.png`.

---

## 13. Design system cheat-sheet (reuse these conventions)

- **Canvas**: near-black `#0a0a0a`; white text; selection `bg-white/20`.
- **Fonts**: `Inter` (sans) + real monospace for ALL labels/badges/kickers.
- **Labels**: `font-mono text-[10px]/[11px]/xs uppercase tracking-[0.15em]`.
- **Glass panels**: `border border-white/15 bg-white/10 backdrop-blur-md`.
- **Badges**: `inline-block border-l-2 border-white bg-white/15 px-3 py-1.5 backdrop-blur-md`.
- **Headlines**: `text-5xl sm:text-6xl lg:text-7xl font-normal leading-[1.05] tracking-tight drop-shadow-lg`.
- **Buttons**: `rounded-full border border-white/25 bg-white/10 backdrop-blur-md px-6 py-3 hover:bg-white/20`.
- **Backgrounds are fixed layers at `z-0`, content sits at `z-10`.**
- **Landing needs the `h-[80vh]` spacer between sections** so the scroll-scrubbed
  video has room to play through.
- **Status colors** live as CSS variables (`--status-*`) — never hard-code them.
