import { Listing, LookupGroup } from "../services/api";

export type LogLine = {
  kind: "command" | "output";
  text: string;
};

type Option = Listing & {
  number: number;
  group: number;
};

export function isChoice(value: string): boolean {
  return /^[0-9]+(?:[\s,]+[0-9]+)*$/.test(value.trim());
}

export function parseChoice(value: string): number[] {
  return value
    .trim()
    .split(/[\s,]+/)
    .map((part) => Number(part))
    .filter((part) => Number.isInteger(part));
}

export function identityLine(item: Listing): string {
  return `${item.symbol}  ${item.name}  ${item.exchange}`;
}

export function present(groups: LookupGroup[]): { lines: string[]; options: Option[] } {
  const options = numberOptions(groups);
  const width = Math.max(8, ...options.map((item) => item.symbol.length));
  const lines: string[] = [];
  groups.forEach((group, groupIndex) => {
    if (group.status === "exact" && group.candidates[0]) {
      lines.push(identityLine(group.candidates[0]));
      return;
    }
    lines.push(group.input);
    for (const item of options.filter((option) => option.group === groupIndex)) {
      lines.push(`  ${item.number}  ${item.symbol.padEnd(width)}  ${item.name}  ${item.exchange}`);
    }
  });
  if (options.length > 0) {
    lines.push(`choose ${options.map((item) => item.number).join(", ")}`);
  }
  return { lines, options };
}

export function chosenListings(groups: LookupGroup[], picks: number[]): Listing[] | null {
  const options = numberOptions(groups);
  if (new Set(picks).size !== picks.length) return null;
  const pickSet = new Set(picks);
  const chooseCount = groups.filter((group) => group.status === "choose").length;
  if (pickSet.size !== chooseCount) return null;
  if ([...pickSet].some((number) => !options.some((option) => option.number === number))) return null;
  const chosen: Listing[] = [];
  for (let index = 0; index < groups.length; index += 1) {
    const group = groups[index];
    if (group.status === "exact") {
      if (group.candidates.length !== 1) return null;
      chosen.push(group.candidates[0]);
      continue;
    }
    if (group.status !== "choose") return null;
    const mine = options.filter((option) => option.group === index && pickSet.has(option.number));
    if (mine.length !== 1) return null;
    chosen.push(mine[0]);
  }
  return chosen;
}

function numberOptions(groups: LookupGroup[]): Option[] {
  const options: Option[] = [];
  let number = 1;
  groups.forEach((group, groupIndex) => {
    if (group.status !== "choose") return;
    for (const item of group.candidates) {
      options.push({ ...item, number, group: groupIndex });
      number += 1;
    }
  });
  return options;
}
