"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type BuiltInEdge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import { FLOW_ASIDE, FlowSlot, FlowStep, SlotKind, withPluggedSource } from "../lib/flow";
import { readSource } from "../lib/source";

const STEP_W = 210;
const STEP_H = 78;
const SLOT_W = 176;
const SLOT_H = 64;
const GAP_X = 44;
const MAIN_Y = 96;

type StepData = { kind: "step"; index: number; step: FlowStep; selected: boolean };
type SlotData = { kind: "slot"; slot: FlowSlot; selected: boolean };
type MarkData = { kind: "mark"; label: string };
type FlowNode = Node<StepData | SlotData | MarkData>;

const nodeTypes = { step: StepNode, slot: SlotNode, mark: MarkNode };

export function FlowChart() {
  const [ready, setReady] = useState(false);
  const [zoom, setZoom] = useState(0.45);
  const [selected, setSelected] = useState("step:research");
  const [sourceLabel, setSourceLabel] = useState("Yahoo");
  const steps = useMemo(() => withPluggedSource(sourceLabel), [sourceLabel]);
  const graph = useMemo(() => buildGraph(selected, steps), [selected, steps]);
  const detail = detailFor(selected, steps);

  useEffect(() => {
    const wide = window.matchMedia("(min-width: 40rem)").matches;
    setZoom(wide ? 0.82 : 0.45);
    setSourceLabel(readSource().label);
    setReady(true);
  }, []);

  return (
    <div className="mt-6">
      <div className="quantive-flow h-[70vh] min-h-80 w-full border border-rule bg-background sm:h-[58vh] sm:min-h-[520px]">
        {ready ? (
        <ReactFlow
          nodes={graph.nodes}
          edges={graph.edges}
          nodeTypes={nodeTypes}
          defaultViewport={{ x: 12, y: 12, zoom }}
          minZoom={0.28}
          maxZoom={1.4}
          nodesDraggable={false}
          nodesConnectable={false}
          elementsSelectable
          proOptions={{ hideAttribution: true }}
          onNodeClick={(_, node) => setSelected(node.id)}
        >
          <Background color="var(--rule)" gap={28} size={1} />
          <Controls showInteractive={false} />
        </ReactFlow>
        ) : null}
      </div>
      <p className="mt-2 text-[0.7rem] text-muted">Drag to move along the walk. The fit control shows the whole path.</p>
      <Detail detail={detail} />
    </div>
  );
}

function buildGraph(selected: string, steps: FlowStep[]): { nodes: FlowNode[]; edges: BuiltInEdge[] } {
  const nodes: FlowNode[] = [
    {
      id: "start",
      type: "mark",
      position: { x: 0, y: MAIN_Y + (STEP_H - 32) / 2 },
      data: { kind: "mark", label: "Start" },
      width: 72,
      height: 32,
      draggable: false,
    },
  ];
  const edges: BuiltInEdge[] = [];
  let x = 72 + GAP_X;
  let previous = "start";

  steps.forEach((step, index) => {
    const id = `step:${step.id}`;
    nodes.push({
      id,
      type: "step",
      position: { x, y: MAIN_Y },
      data: { kind: "step", index, step, selected: selected === id },
      width: STEP_W,
      height: STEP_H,
      draggable: false,
    });
    edges.push(link(previous, id));
    step.slots.forEach((slot, slotIndex) => {
      const slotId = `slot:${step.id}:${slot.id}`;
      nodes.push({
        id: slotId,
        type: "slot",
        position: { x: x + (STEP_W - SLOT_W) / 2, y: MAIN_Y + STEP_H + 28 + slotIndex * (SLOT_H + 8) },
        data: { kind: "slot", slot, selected: selected === slotId },
        width: SLOT_W,
        height: SLOT_H,
        draggable: false,
      });
      edges.push({
        id: `${id}-${slotId}`,
        source: id,
        target: slotId,
        sourceHandle: "slots",
        type: "smoothstep",
        pathOptions: { borderRadius: 0 },
        style: { stroke: kindStroke(slot.kind), strokeWidth: 1 },
      });
    });
    previous = id;
    x += STEP_W + GAP_X;
  });

  nodes.push({
    id: "end",
    type: "mark",
    position: { x, y: MAIN_Y + (STEP_H - 32) / 2 },
    data: { kind: "mark", label: "End" },
    width: 72,
    height: 32,
    draggable: false,
  });
  edges.push(link(previous, "end"));
  edges.push({
    id: "blocked",
    source: "step:gate",
    target: "step:story",
    sourceHandle: "skip",
    targetHandle: "skip",
    label: "blocked row",
    type: "smoothstep",
    pathOptions: { offset: 24, borderRadius: 0 },
    style: { stroke: "#8b9088", strokeWidth: 1, strokeDasharray: "3 4" },
    labelStyle: { fill: "#8b9088", fontSize: 10 },
    labelBgStyle: { fill: "#07080a" },
    labelBgPadding: [4, 2],
  });
  edges.push({
    id: "retry",
    source: "step:review",
    target: "step:research",
    sourceHandle: "retry",
    targetHandle: "retry",
    label: "one material retry",
    type: "smoothstep",
    pathOptions: { offset: 56, borderRadius: 0 },
    style: { stroke: "#e4a15a", strokeWidth: 1.25, strokeDasharray: "5 4" },
    labelStyle: { fill: "#e4a15a", fontSize: 10 },
    labelBgStyle: { fill: "#07080a" },
    labelBgPadding: [4, 2],
    markerEnd: { type: MarkerType.ArrowClosed, color: "#e4a15a", width: 16, height: 16 },
  });
  return { nodes, edges };
}

function link(source: string, target: string): BuiltInEdge {
  return {
    id: `${source}->${target}`,
    source,
    target,
    type: "smoothstep",
    pathOptions: { borderRadius: 0 },
    style: { stroke: "#8fd8ff", strokeWidth: 1.25 },
    markerEnd: { type: MarkerType.ArrowClosed, color: "#8fd8ff", width: 14, height: 14 },
  };
}

function StepNode({ data }: NodeProps<Node<StepData>>) {
  const { step, index, selected } = data;
  return (
    <div className={`h-full w-full border bg-panel px-3 py-2 ${selected ? "border-signal" : "border-rule"}`}>
      <Handle type="target" position={Position.Left} className="flow-handle" />
      <Handle type="source" position={Position.Right} className="flow-handle" />
      {step.slots.length > 0 ? <Handle id="slots" type="source" position={Position.Bottom} className="flow-handle" /> : null}
      {step.id === "research" ? <Handle id="retry" type="target" position={Position.Top} className="flow-handle" /> : null}
      {step.id === "review" ? <Handle id="retry" type="source" position={Position.Top} className="flow-handle" /> : null}
      {step.id === "gate" ? <Handle id="skip" type="source" position={Position.Top} className="flow-handle" /> : null}
      {step.id === "story" ? <Handle id="skip" type="target" position={Position.Top} className="flow-handle" /> : null}
      <p className="text-[0.7rem] leading-5">
        <span className="mr-2 text-muted">{String(index + 1).padStart(2, "0")}</span>
        {step.title}
      </p>
      {step.state ? <p className="mt-1 text-[0.65rem] tracking-[0.12em] text-signal uppercase">{step.state}</p> : null}
    </div>
  );
}

function SlotNode({ data }: NodeProps<Node<SlotData>>) {
  const { slot, selected } = data;
  return (
    <div className={`h-full w-full border bg-background px-2 py-1.5 ${selected ? "border-signal" : kindClass(slot.kind)}`}>
      <Handle type="target" position={Position.Top} className="flow-handle" />
      <p className="text-[0.6rem] tracking-[0.14em] uppercase">{kindLabel(slot.kind)}</p>
      <p className="mt-1 text-[0.7rem] text-paper">{slot.title}</p>
      <p className="text-[0.65rem] text-signal">{slot.bound}</p>
    </div>
  );
}

function MarkNode({ data }: NodeProps<Node<MarkData>>) {
  return (
    <div className="flex h-full w-full items-center justify-center border border-brass bg-ink text-[0.65rem] tracking-[0.16em] text-brass uppercase">
      {data.label === "End" ? <Handle type="target" position={Position.Left} className="flow-handle" /> : null}
      {data.label === "Start" ? <Handle type="source" position={Position.Right} className="flow-handle" /> : null}
      {data.label}
    </div>
  );
}

function Detail({ detail }: { detail: { title: string; summary: string; example: string; slots: FlowSlot[] } }) {
  return (
    <section className="mt-4 border border-rule bg-panel p-3">
      <div className="grid gap-4 lg:grid-cols-[minmax(0,16rem)_minmax(0,1fr)]">
        <div>
          <p className="text-[0.7rem] tracking-[0.16em] text-brass"># selected</p>
          <h2 className="mt-2 text-sm">{detail.title}</h2>
          <p className="mt-2 text-xs leading-5 text-stone">{detail.summary}</p>
        </div>
        <Example text={detail.example} />
      </div>
      {detail.slots.length > 0 ? (
        <ul className="mt-4 grid gap-3 lg:grid-cols-2">
          {detail.slots.map((slot) => (
            <li key={slot.id} className={`border px-2 py-2 ${kindClass(slot.kind)}`}>
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <p className="text-xs text-paper">{slot.title}</p>
                <p className="text-[0.65rem] tracking-[0.12em] uppercase">{kindLabel(slot.kind)}</p>
              </div>
              <p className="mt-1 text-[0.7rem]">
                Bound now <span className="text-signal">{slot.bound}</span>
              </p>
              <p className="mt-1 text-[0.7rem] text-muted">{slot.steps.join(" → ")}</p>
              <p className="mt-2 text-[0.7rem] leading-5 text-stone">{slot.note}</p>
              <Example text={slot.example} />
            </li>
          ))}
        </ul>
      ) : null}
      <p className="mt-4 border-t border-rule pt-3 text-[0.7rem] leading-5 text-muted">{FLOW_ASIDE}</p>
    </section>
  );
}

function Example({ text }: { text: string }) {
  return (
    <div>
      <p className="text-[0.65rem] tracking-[0.14em] text-muted uppercase">Sample answer · SAMPLE.PA</p>
      <pre className="mt-2 overflow-x-auto border border-rule bg-ink p-2 text-[0.7rem] leading-5 whitespace-pre-wrap text-paper">{text}</pre>
    </div>
  );
}

function detailFor(
  selected: string,
  steps: FlowStep[],
): { title: string; summary: string; example: string; slots: FlowSlot[] } {
  if (selected.startsWith("slot:")) {
    const [, stepId, slotId] = selected.split(":");
    const step = steps.find((item) => item.id === stepId);
    const slot = step?.slots.find((item) => item.id === slotId);
    if (step && slot) return { title: slot.title, summary: slot.note, example: slot.example, slots: [] };
  }
  const stepId = selected.replace("step:", "");
  const step = steps.find((item) => item.id === stepId);
  if (!step) {
    return {
      title: selected === "end" ? "End" : "Start",
      summary: "The manager walks every step in this order. A model does not choose the next one.",
      example: "The walk is the list above.\nA model does not choose the next step.",
      slots: [],
    };
  }
  return {
    title: step.title,
    summary: step.skip ? `${step.summary} ${step.skip}` : step.summary,
    example: step.example,
    slots: step.slots,
  };
}

function kindLabel(kind: SlotKind) {
  if (kind === "engine") return "Engine slot";
  if (kind === "draft") return "Draft slot";
  return "Fixed";
}

function kindClass(kind: SlotKind) {
  if (kind === "engine") return "border-signal text-signal";
  if (kind === "draft") return "border-brass text-brass";
  return "border-rule text-muted";
}

function kindStroke(kind: SlotKind) {
  if (kind === "engine") return "var(--signal)";
  if (kind === "draft") return "var(--amber)";
  return "var(--muted)";
}
