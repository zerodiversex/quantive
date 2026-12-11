"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";

import { PluggedSource, readSecret, readSource, writeSecret, writeSource } from "../lib/source";
import { fetchSources, SourceInfo } from "../services/api";
import { PageFrame } from "./page-frame";
import { SiteHeader } from "./site-header";
import { Notice } from "./ui/notice";

export function Sources() {
  const [sources, setSources] = useState<SourceInfo[]>([]);
  const [plugged, setPlugged] = useState<PluggedSource>({ id: "yahoo", label: "Yahoo" });
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setPlugged(readSource());
    fetchSources()
      .then(setSources)
      .catch((caught: unknown) => {
        setError(caught instanceof Error ? caught.message : "The source list did not load.");
      });
  }, []);

  const selected = sources.find((item) => item.id === plugged.id) || sources[0] || null;

  function plug(source: SourceInfo) {
    const next = { id: source.id, label: source.label };
    writeSource(next);
    setPlugged(next);
  }

  return (
    <PageFrame>
      <SiteHeader page="sources" />
      <p className="mt-4 max-w-3xl text-xs leading-5 text-stone">
        # A run loads statements from one source. Plug one in here and the next classification follows it. The research
        walk stays on{" "}
        <Link href="/flow" className="text-signal hover:underline">
          ./flow
        </Link>
        .
      </p>
      {error ? <Notice>{error}</Notice> : null}
      {sources.length === 0 && !error ? <p className="mt-4 text-xs text-muted"># loading</p> : null}
      <div className="mt-4 min-w-0 border border-rule bg-panel" role="listbox" aria-label="Sources">
        {sources.map((source) => {
          const active = source.id === plugged.id;
          return (
            <button
              key={source.id}
              type="button"
              role="option"
              aria-selected={active}
              onClick={() => plug(source)}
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
                    <span className="text-sm text-paper">{source.label}</span>
                    <span className="ml-3 text-[0.7rem] text-muted">{source.id}</span>
                  </span>
                  <span
                    className={`shrink-0 text-[0.65rem] tracking-[0.14em] uppercase ${
                      active ? "text-signal" : "text-brass"
                    }`}
                  >
                    {active ? "plugged" : "plug"}
                  </span>
                </span>
                <span className="mt-1 block text-xs leading-5 text-stone"># {blurb(source)}</span>
              </span>
            </button>
          );
        })}
      </div>
      {selected ? <SourceCredential source={selected} /> : null}
      {selected ? (
        <p className="mt-4 max-w-3xl text-xs leading-5 text-stone">
          # {selected.label} is the only source the load step calls. The other cards stay installed and are not called.
        </p>
      ) : null}
    </PageFrame>
  );
}

function SourceCredential({ source }: { source: SourceInfo }) {
  const [value, setValue] = useState("");
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    const existing = readSecret(source.id);
    setSaved(Boolean(existing));
    setValue(source.credential === "api_key" ? "" : existing);
  }, [source.id, source.credential]);

  if (source.credential === "none") return null;
  const label = fieldLabel(source.credential);
  const secret = source.credential === "api_key";

  function save(event: FormEvent) {
    event.preventDefault();
    const next = value.trim();
    if (!next && secret && saved) return;
    writeSecret(source.id, next);
    setSaved(Boolean(readSecret(source.id)));
    if (secret) setValue("");
  }

  return (
    <form className="mt-4 max-w-xl" onSubmit={save}>
      <label htmlFor="source-credential" className="text-[0.65rem] tracking-[0.12em] text-brass uppercase">
        {label}
      </label>
      <input
        id="source-credential"
        className="mt-2 min-h-11 w-full border border-rule bg-panel px-3 text-sm text-paper outline-none"
        type={secret ? "password" : "text"}
        autoComplete="off"
        spellCheck={false}
        value={value}
        placeholder={saved && secret ? "saved in this browser" : ""}
        onChange={(event) => setValue(event.target.value)}
      />
      <button type="submit" className="mt-2 inline-flex min-h-11 items-center text-xs tracking-[0.14em] text-signal uppercase">
        {saved ? "replace" : "save"}
      </button>
      <p className="mt-2 text-xs leading-5 text-stone">
        # Saved in this browser and sent with the next run. The statement connector for this source comes later.
      </p>
    </form>
  );
}

function fieldLabel(credential: SourceInfo["credential"]): string {
  if (credential === "connector") return "Connector address";
  if (credential === "user_agent") return "Name and email";
  return "API key";
}

function blurb(source: SourceInfo): string {
  if (source.note) return source.note;
  if (source.current_only) return "current statements. A past date is refused.";
  return "statements for the date the adapter can answer.";
}
