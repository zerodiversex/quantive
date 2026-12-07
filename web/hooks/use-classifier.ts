"use client";

import { useMemo, useState } from "react";

import { BookRecord, Row, ScreenLine, Todo } from "../components/types";
import { FALLBACK_SAMPLE, parseTickers } from "../lib/tickers";
import { classifyTickers, fetchSampleTickers } from "../services/api";

export function useClassifier() {
  const [tickers, setTickers] = useState(FALLBACK_SAMPLE.join("\n"));
  const [rows, setRows] = useState<Row[]>([]);
  const [todos, setTodos] = useState<Todo[]>([]);
  const [screen, setScreen] = useState<ScreenLine[]>([]);
  const [book, setBook] = useState<BookRecord | null>(null);
  const [runId, setRunId] = useState<string | null>(null);
  const [filter, setFilter] = useState("all");
  const [openTicker, setOpenTicker] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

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

  async function loadSample() {
    setError(null);
    try {
      const sample = await fetchSampleTickers();
      setTickers(sample.join("\n"));
    } catch {
      setTickers(FALLBACK_SAMPLE.join("\n"));
      setError("The API is not running, so the built-in sample was filled in locally.");
    }
  }

  async function classify() {
    const list = parseTickers(tickers);
    if (list.length === 0) {
      setError("Enter at least one ticker.");
      return;
    }
    setBusy(true);
    setError(null);
    setOpenTicker(null);
    try {
      const result = await classifyTickers(list);
      setRows(result.rows);
      setTodos(result.todos);
      setScreen(result.screen);
      setBook(result.book);
      setRunId(result.id);
      setFilter("all");
    } catch (caught) {
      const message = caught instanceof Error ? caught.message : "Classification failed.";
      setError(message);
    } finally {
      setBusy(false);
    }
  }

  function toggleTicker(ticker: string) {
    setOpenTicker(openTicker === ticker ? null : ticker);
  }

  return {
    tickers,
    setTickers,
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
