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
      <ul className="mt-4 min-w-0 border border-rule bg-panel">
        {styles.map((strategy) => {
          const active = strategy.id === plugged.id;
          return (
            <li key={strategy.id} className="flex flex-wrap items-baseline gap-x-4 gap-y-1 border-b border-rule px-3 py-2 last:border-b-0">
              <span className={`w-24 text-[0.7rem] ${active ? "text-signal" : "text-muted"}`}>
                {active ? "plugged" : "available"}
              </span>
              <span className="text-sm text-paper">{strategy.id}</span>
              <span className="text-xs text-brass">{strategy.label}</span>
              <button
                type="button"
                className="text-[0.65rem] tracking-[0.14em] text-brass uppercase hover:text-signal"
                onClick={() => plug(strategy)}
              >
                {active ? "in use" : "plug"}
              </button>
            </li>
          );
        })}
      </ul>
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

function PromptText({ prompt }: { prompt: StrategyPrompt }) {
  return (
    <div className="mt-2 max-h-40 overflow-y-auto border-t border-rule pt-2 text-[0.65rem] leading-5">
      <p className="text-brass">{`# ${prompt.file}`}</p>
      <p className="mt-2 text-muted"># system</p>
      <p className="whitespace-pre-wrap text-stone">{prompt.system}</p>
      <p className="mt-2 text-muted"># base</p>
      <p className="whitespace-pre-wrap text-stone">{prompt.base}</p>
      <p className="mt-2 text-muted"># rewrite</p>
      <p className="whitespace-pre-wrap text-stone">{prompt.rewrite}</p>
    </div>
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
      <ol className="mt-4 flex min-w-0 gap-2 overflow-x-auto pb-2">
        {slots.map((slot, index) => (
          <li key={slot.slot} className="flex items-stretch gap-2">
            <div className="w-64 shrink-0 border border-rule px-2 py-2">
              <p className="text-[0.6rem] tracking-[0.12em] text-muted uppercase">
                {SLOT_LABELS[slot.slot] || slot.slot}
              </p>
              {slot.agent_id ? <p className="mt-1 text-[0.65rem] text-brass">{slot.agent_id}</p> : null}
              {slot.model ? <p className="mt-1 text-[0.65rem] text-signal">{slot.model}</p> : null}
              {slot.tools.length ? <p className="mt-1 text-[0.65rem] text-muted">{slot.tools.join(" ")}</p> : null}
              <ul className="mt-2 space-y-1">
                {slot.steps.map((step) => (
                  <li key={step} className="text-xs text-paper">
                    {step.replaceAll("_", " ")}
                  </li>
                ))}
              </ul>
              {slot.prompt ? <PromptText prompt={slot.prompt} /> : null}
            </div>
            {index < slots.length - 1 ? <span className="self-center text-brass">→</span> : null}
          </li>
        ))}
      </ol>
    </section>
  );
}
