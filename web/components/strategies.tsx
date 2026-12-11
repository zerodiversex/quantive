"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { PluggedStrategy, readPlugged, writePlugged } from "../lib/strategy";
import { fetchStyles, StrategyInfo, StrategyPrompt } from "../services/api";
import { PageFrame } from "./page-frame";
import { SiteHeader } from "./site-header";
import { Notice } from "./ui/notice";

export function Strategies() {
  const [styles, setStyles] = useState<StrategyInfo[]>([]);
  const [plugged, setPlugged] = useState<PluggedStrategy>({ id: "lynch", label: "Lynch" });
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setPlugged(readPlugged());
    fetchStyles()
      .then(setStyles)
      .catch((caught: unknown) => {
        setError(caught instanceof Error ? caught.message : "The strategy list did not load.");
      });
  }, []);

  const selected = styles.find((item) => item.id === plugged.id) || styles[0] || null;

  function plug(strategy: StrategyInfo) {
    const next = { id: strategy.id, label: strategy.label };
    writePlugged(next);
    setPlugged(next);
  }

  return (
    <PageFrame>
      <SiteHeader page="strategies" />
      <p className="mt-4 max-w-3xl text-xs leading-5 text-stone">
        # A run uses one strategy. Plug one in here and the next classification follows it. The research walk stays on{" "}
        <Link href="/flow" className="text-signal hover:underline">
          ./flow
        </Link>
        .
      </p>
      {error ? <Notice>{error}</Notice> : null}
      {styles.length === 0 && !error ? <p className="mt-4 text-xs text-muted"># loading</p> : null}
      <div className="mt-4 min-w-0 border border-rule bg-panel" role="listbox" aria-label="Strategies">
        {styles.map((strategy) => {
          const active = strategy.id === plugged.id;
          return (
            <button
              key={strategy.id}
              type="button"
              role="option"
              aria-selected={active}
              onClick={() => plug(strategy)}
              className={`flex w-full min-h-11 items-start gap-3 border-b border-rule px-3 py-3 text-left last:border-b-0 ${
                active ? "bg-row shadow-[inset_3px_0_0_0_var(--signal)]" : "hover:bg-row"
              }`}
            >
              <span className={`mt-0.5 w-3 shrink-0 text-sm ${active ? "text-signal" : "text-muted"}`} aria-hidden>
                {active ? ">" : "·"}
              </span>
              <span className="min-w-0 flex-1">
                <span className="flex items-baseline justify-between gap-3">
                  <span className="min-w-0">
                    <span className="text-sm text-paper">{strategy.label}</span>
                    <span className="ml-3 text-[0.7rem] text-muted">{strategy.id}</span>
                  </span>
                  <span
                    className={`shrink-0 text-[0.65rem] tracking-[0.14em] uppercase ${
                      active ? "text-signal" : "text-brass"
                    }`}
                  >
                    {active ? "plugged" : "plug"}
                  </span>
                </span>
                <span className="mt-1 block text-xs leading-5 text-stone"># {blurb(strategy)}</span>
              </span>
            </button>
          );
        })}
      </div>
      {selected ? <StrategyFlow strategy={selected} /> : null}
    </PageFrame>
  );
}

const SLOT_LABELS: Record<string, string> = {
  classify: "Classify",
  valuation: "Score",
  industry: "Industry",
  business: "Business",
  forensic: "Forensic",
  growth: "Growth",
  story: "Story",
  review: "Review",
  committee: "Committee",
};

const BLURB: Record<string, string> = {
  lynch: "six categories from the statements, then whether the price fits",
  canslim: "earnings and leadership, then whether the chart confirms",
  minervini: "price trend and a tight base, then whether it is buyable",
};

function blurb(strategy: StrategyInfo): string {
  const known = BLURB[strategy.id];
  if (known) return known;
  const steps = strategy.classify_steps.slice(0, 3).map((step) => step.replaceAll("_", " "));
  return steps.join(", ") || "classification, then a score";
}

function PromptText({ prompt }: { prompt: StrategyPrompt }) {
  return (
    <details className="mt-3 border-t border-rule pt-2">
      <summary className="cursor-pointer list-none text-[0.65rem] text-brass [&::-webkit-details-marker]:hidden">
        {`# prompt  ${prompt.file}`}
      </summary>
      <div className="mt-2 max-h-40 overflow-y-auto text-[0.65rem] leading-5">
        <p className="text-muted"># system</p>
        <p className="whitespace-pre-wrap text-stone">{prompt.system}</p>
        <p className="mt-2 text-muted"># base</p>
        <p className="whitespace-pre-wrap text-stone">{prompt.base}</p>
        <p className="mt-2 text-muted"># rewrite</p>
        <p className="whitespace-pre-wrap text-stone">{prompt.rewrite}</p>
      </div>
    </details>
  );
}

function StrategyFlow({ strategy }: { strategy: StrategyInfo }) {
  const slots = strategy.slots.length
    ? strategy.slots
    : [
        { slot: "classify", agent_id: "", steps: strategy.classify_steps, model: null, tools: [], prompt: null },
        { slot: "valuation", agent_id: "", steps: strategy.valuation_steps, model: null, tools: [], prompt: null },
      ];
  return (
    <section className="mt-6">
      <p className="text-[0.65rem] tracking-[0.12em] text-brass">{`# ${strategy.label}`}</p>
      <p className="mt-2 max-w-3xl text-xs leading-5 text-stone">
        # These are the slots for the plugged profile. Replacing the profile replaces the agent in a slot.
      </p>
      <ol className="mt-4 min-w-0 border border-rule">
        {slots.map((slot, index) => (
          <li key={slot.slot} className="border-b border-rule px-3 py-3 last:border-b-0">
            <div className="flex items-baseline justify-between gap-3">
              <p className="min-w-0 text-sm text-paper">
                <span className="mr-3 text-[0.7rem] text-muted">{String(index + 1).padStart(2, "0")}</span>
                {SLOT_LABELS[slot.slot] || slot.slot}
              </p>
              <p className={`shrink-0 text-[0.65rem] ${slot.model ? "text-signal" : "text-muted"}`}>
                {slot.model || "engine"}
              </p>
            </div>
            {slot.agent_id ? <p className="mt-1 text-[0.65rem] text-brass">{slot.agent_id}</p> : null}
            <p className="mt-2 text-xs leading-5 text-stone">
              {slot.steps.map((step) => step.replaceAll("_", " ")).join(" · ")}
            </p>
            {slot.tools.length ? <p className="mt-1 text-[0.65rem] text-muted">{slot.tools.join(" ")}</p> : null}
            {slot.prompt ? <PromptText prompt={slot.prompt} /> : null}
          </li>
        ))}
      </ol>
    </section>
  );
}
