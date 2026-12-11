"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { BookRecord, Row, ScreenLine, Todo } from "../components/types";
import { LogLine, chosenListings, identityLine, isChoice, parseChoice, present } from "../lib/lookup";
import { readSecret, readSource } from "../lib/source";
import { readPlugged } from "../lib/strategy";
import { FALLBACK_SAMPLE, PROMPT_EXAMPLE, parseCommand, sampleLine } from "../lib/tickers";
import {
  ClassifyResult,
  LookupGroup,
  fetchRun,
  fetchSampleTickers,
  lookupListings,
  startClassification,
  startOne,
} from "../services/api";

export function useClassifier() {
  const [tickers, setTickers] = useState(PROMPT_EXAMPLE);
  const [history, setHistory] = useState<LogLine[]>([]);
  const [pending, setPending] = useState<{ batch: boolean; groups: LookupGroup[] } | null>(null);
  const [progress, setProgress] = useState<string | null>(null);
  const [rows, setRows] = useState<Row[]>([]);
  const [todos, setTodos] = useState<Todo[]>([]);
  const [screen, setScreen] = useState<ScreenLine[]>([]);
  const [book, setBook] = useState<BookRecord | null>(null);
  const [runId, setRunId] = useState<string | null>(null);
  const [filter, setFilter] = useState("all");
  const [openTicker, setOpenTicker] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [strategy, setStrategy] = useState({ id: "lynch", label: "Lynch" });
  const [source, setSource] = useState({ id: "yahoo", label: "Yahoo" });
  const poll = useRef(0);
  const router = useRouter();

  useEffect(() => {
    setStrategy(readPlugged());
    setSource(readSource());
    return () => {
      poll.current += 1;
    };
  }, []);

  const visible = useMemo(() => {
    if (filter === "all") return rows;
    return rows.filter((row) => row.category === filter);
  }, [filter, rows]);

  const categories = useMemo(() => {
    const seen = new Map<string, string>();
    for (const row of rows) {
      if (row.category && row.category_label) seen.set(row.category, row.category_label);
    }
    return Array.from(seen.entries());
  }, [rows]);

  function edit(value: string) {
    setTickers(value);
    setError(null);
  }

  async function loadSample() {
    setError(null);
    try {
      const sample = await fetchSampleTickers();
      setTickers(sampleLine(sample));
    } catch {
      setTickers(sampleLine(FALLBACK_SAMPLE));
      setError("The API is not running, so the built-in sample was filled in locally.");
    }
  }

  function log(typed: string, lines: string[]) {
    setHistory((items) => [
      ...items,
      { kind: "command", text: typed },
      ...lines.map((text) => ({ kind: "output" as const, text })),
    ]);
  }

  async function classify() {
    const typed = tickers.trim();
    if (/^sample$/i.test(typed)) {
      setPending(null);
      await loadSample();
      return;
    }
    if (/^strategies$/i.test(typed)) {
      setPending(null);
      router.push("/strategies");
      return;
    }
    if (!typed) {
      setError("Type a name, or sample for the European list.");
      return;
    }
    const ticket = ++poll.current;
    if (pending && isChoice(typed)) {
      await choose(ticket, typed);
      return;
    }
    setPending(null);
    setBusy(true);
    setError(null);
    try {
      const groups = await lookupListings(typed);
      if (ticket !== poll.current) return;
      const batch = parseCommand(typed).batch;
      const missing = groups.filter((group) => group.status === "none" || group.candidates.length === 0);
      if (missing.length > 0) {
        log(
          typed,
          missing.map((group) => `No European listing for ${group.input}.`),
        );
        return;
      }
      if (groups.some((group) => group.status === "choose")) {
        log(typed, present(groups).lines);
        setPending({ batch, groups });
        setTickers("");
        return;
      }
      const listings = groups.map((group) => group.candidates[0]);
      log(
        typed,
        listings.map((item) => identityLine(item)),
      );
      setTickers("");
      await runSymbols(
        ticket,
        listings.map((item) => item.symbol),
        batch,
      );
    } catch (caught) {
      if (ticket !== poll.current) return;
      const message = caught instanceof Error ? caught.message : "Classification failed.";
      setError(message);
    } finally {
      if (ticket === poll.current) {
        setBusy(false);
        setProgress(null);
      }
    }
  }

  async function choose(ticket: number, typed: string) {
    if (!pending) return;
    const listings = chosenListings(pending.groups, parseChoice(typed));
    if (!listings) {
      setError("Choose one number from each list.");
      return;
    }
    const batch = pending.batch;
    setPending(null);
    setBusy(true);
    setError(null);
    log(
      typed,
      listings.map((item) => identityLine(item)),
    );
    setTickers("");
    try {
      await runSymbols(
        ticket,
        listings.map((item) => item.symbol),
        batch,
      );
    } catch (caught) {
      if (ticket !== poll.current) return;
      const message = caught instanceof Error ? caught.message : "Classification failed.";
      setError(message);
    } finally {
      if (ticket === poll.current) {
        setBusy(false);
        setProgress(null);
      }
    }
  }

  async function runSymbols(ticket: number, symbols: string[], batch: boolean) {
    const style = readPlugged().id;
    const sourceId = readSource().id;
    const sourceKey = readSecret(sourceId);
    setOpenTicker(null);
    setRows([]);
    setTodos([]);
    setScreen([]);
    setBook(null);
    setRunId(null);
    setFilter("all");
    if (batch && symbols.length > 1) {
      setProgress(`batch ${symbols.length}`);
      const snap = await watch(ticket, await startClassification(symbols, style, sourceId, sourceKey));
      if (!snap || ticket !== poll.current) return;
      apply(snap);
      return;
    }
    const collected: Row[] = [];
    for (let index = 0; index < symbols.length; index += 1) {
      if (ticket !== poll.current) return;
      const ticker = symbols[index];
      setProgress(`${index + 1}/${symbols.length} ${ticker}`);
      const snap = await watch(ticket, await startOne(ticker, style, sourceId, sourceKey));
      if (!snap || ticket !== poll.current) return;
      if (snap.status === "failed") {
        setRows(collected);
        return;
      }
      collected.push(...snap.rows);
      setRows([...collected]);
      setScreen(snap.screen);
      setBook(snap.book);
    }
  }

  function apply(snap: ClassifyResult) {
    setRows(snap.rows);
    setScreen(snap.screen);
    setBook(snap.book);
  }

  async function watch(ticket: number, id: string): Promise<ClassifyResult | null> {
    setRunId(id);
    let misses = 0;
    while (ticket === poll.current) {
      const snap = await fetchRun(id);
      if (ticket !== poll.current) return null;
      if (snap == null) {
        misses += 1;
        if (misses > 5) throw new Error("The run did not load.");
        await delay(1000);
        continue;
      }
      misses = 0;
      setTodos(snap.todos);
      if (snap.status === "completed" || snap.status === "failed") {
        if (snap.status === "failed") {
          const failed = snap.todos.find((item) => item.status === "failed");
          setError(failed?.detail || "Classification failed.");
        }
        return snap;
      }
      await delay(1000);
    }
    return null;
  }

  function toggleTicker(ticker: string) {
    setOpenTicker(openTicker === ticker ? null : ticker);
  }

  return {
    tickers,
    setTickers: edit,
    history,
    choosing: pending !== null,
    progress,
    strategy,
    source,
    rows,
    visible,
    categories,
    todos,
    screen,
    book,
    runId,
    filter,
    setFilter,
    openTicker,
    toggleTicker,
    busy,
    error,
    loadSample,
    classify,
  };
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => {
    window.setTimeout(resolve, ms);
  });
}
