"use client";

import { useClassifier } from "../hooks/use-classifier";
import { Book } from "./book";
import { PageFrame } from "./page-frame";
import { Portfolio } from "./portfolio";
import { ScreenList } from "./screen-list";
import { SiteHeader } from "./site-header";
import { TickerForm } from "./ticker-form";
import { Notice } from "./ui/notice";
import { StatusList } from "./ui/status-list";

export function Classifier() {
  const state = useClassifier();

  return (
    <PageFrame>
      <SiteHeader runId={state.runId} />
      <TickerForm
        tickers={state.tickers}
        history={state.history}
        choosing={state.choosing}
        busy={state.busy}
        progress={state.progress}
        strategy={state.strategy.label}
        source={state.source.label}
        onChange={state.setTickers}
        onClassify={() => void state.classify()}
        onSample={() => void state.loadSample()}
      />
      {state.error ? <Notice>{state.error}</Notice> : null}
      {state.todos.length > 0 ? (
        <StatusList title="# pipeline" aside={state.progress || undefined} items={state.todos} />
      ) : null}
      <ScreenList lines={state.screen} />
      <Portfolio book={state.book} />
      {state.rows.length > 0 ? (
        <Book
          rows={state.visible}
          total={state.rows.length}
          categories={state.categories}
          filter={state.filter}
          onFilter={state.setFilter}
          openTicker={state.openTicker}
          onToggle={state.toggleTicker}
        />
      ) : null}
    </PageFrame>
  );
}
