"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { BookRecord, Row, ScreenLine, Todo } from "../components/types";
import { readPlugged } from "../lib/strategy";
import { FALLBACK_SAMPLE, PROMPT_EXAMPLE, parseCommand, sampleLine } from "../lib/tickers";
import { ClassifyResult, fetchRun, fetchSampleTickers, startClassification, startOne } from "../services/api";

export function useClassifier() {
  const [tickers, setTickers] = useState(PROMPT_EXAMPLE);
  const [history, setHistory] = useState<string[]>([]);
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
  const poll = useRef(0);

  useEffect(() => {
    setStrategy(readPlugged());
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

  async function classify() {
    const command = parseCommand(tickers);
    if (command.tickers.length === 0) {
      setError("enter one name, or several separated by a comma");
      return;
    }
    const ticket = ++poll.current;
    const style = readPlugged().id;
    setBusy(true);
    setError(null);
    setOpenTicker(null);
    setRows([]);
    setTodos([]);
    setScreen([]);
    setBook(null);
    setRunId(null);
    setFilter("all");
    setHistory((lines) => [...lines, tickers.trim()]);
    try {
      if (command.batch && command.tickers.length > 1) {
        setProgress(`batch ${command.tickers.length}`);
        const snap = await watch(ticket, await startClassification(command.tickers, style));
        if (!snap || ticket !== poll.current) return;
        apply(snap);
        return;
      }
      const collected: Row[] = [];
      for (let index = 0; index < command.tickers.length; index += 1) {
        if (ticket !== poll.current) return;
        const ticker = command.tickers[index];
        setProgress(`${index + 1}/${command.tickers.length} ${ticker}`);
        const snap = await watch(ticket, await startOne(ticker, style));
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
    progress,
    strategy,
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
