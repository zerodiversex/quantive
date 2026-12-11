export type SlotKind = "fixed" | "engine" | "draft";

export type FlowSlot = {
  id: string;
  title: string;
  kind: SlotKind;
  bound: string;
  callsite: string | null;
  steps: string[];
  note: string;
  example: string;
};

export type FlowStep = {
  id: string;
  title: string;
  state: string | null;
  summary: string;
  skip: string | null;
  example: string;
  slots: FlowSlot[];
};

/**
 * The manager order is fixed. A slot's bound agent can be replaced later.
 * The model does not choose the next step.
 */
export const FLOW: FlowStep[] = [
  {
    id: "resolve",
    title: "Resolve the ticker list",
    state: "resolved",
    summary: "Confirm each symbol is one European listing. An empty list or an unknown symbol stops here.",
    skip: null,
    example: "ENEL.MI Enel SpA\nstate: resolved",
    slots: [],
  },
  {
    id: "load",
    title: "Load current statements",
    state: "ingested",
    summary: "Pull the snapshot from the source plugged on Sources. A failed load stays on the row as an error.",
    skip: null,
    example: "SAMPLE.PA  Sample SA\nsource: Yahoo\ncurrency: EUR\nannual years: 4\neps: 3.10, 3.48, 3.90, 4.36\nrevenue: 100, 111, 123, 137\nstate: ingested",
    slots: [
      {
        id: "source",
        title: "Source",
        kind: "fixed",
        bound: "the plugged source",
        callsite: null,
        steps: ["read the plugged source", "pull the current snapshot"],
        note: "The load step calls this source and no other. Yahoo is plugged until another card is installed. It is not an agent.",
        example: "source: Yahoo\ncurrency: EUR\nannual years: 4\nstate: ingested",
      },
    ],
  },
  {
    id: "normalize",
    title: "Normalize the statements",
    state: "normalized",
    summary: "Put the loaded series into the shared company record. The industry agent names the industry, the statement shape, and the metrics from the current description.",
    skip: null,
    example: "SAMPLE.PA\nplaybook: operating\nindustry: Electrical equipment\nsub_industry: Electrical equipment\nmetrics: roic, operating_margin, fcf_to_ebitda\nend_market: stable\nstate: normalized",
    slots: [
      {
        id: "industry",
        title: "Industry",
        kind: "draft",
        bound: "industry_v1",
        callsite: "industry",
        steps: ["read_the_description", "name_the_industry", "name_the_sub_industry", "choose_the_metrics"],
        note: "Writes the industry, the statement shape, and the metrics. It does not write a style verdict. An unchanged description is reused.",
        example: "playbook: bank\nindustry: Banks\nsub_industry: retail and corporate banking\nmetrics: cet1, tangible_equity\nend_market: stable\nbasis: collects deposits",
      },
    ],
  },
  {
    id: "gate",
    title: "Validate data quality",
    state: "blocked",
    summary: "Fewer than four annual years blocks the row. A bank with a full history continues, and the industry is a flag.",
    skip: "A blocked row skips classify and valuation.",
    example: "SAMPLE.PA\nannual years: 4\ncontinues\n\nBNP.PA\nannual years: 4\nindustry: bank\ncontinues\nflag: financial\n\nSHORT.PA\nannual years: 2\nstate: blocked",
    slots: [],
  },
  {
    id: "research",
    title: "Read the annual report",
    state: "researched",
    summary: "The filing examiner and the three research drafts write the record. They do not call each other.",
    skip: null,
    example: "SAMPLE.PA\nstate: researched\nclaims accepted: 1\nbusiness, forensic, and growth written\nThe drafts do not call each other.",
    slots: [
      {
        id: "filing",
        title: "Filing examiner",
        kind: "fixed",
        bound: "document reader",
        callsite: null,
        steps: ["read the filing", "accept quotes"],
        note: "Outside the agent registry. Quotes become claims only when the quote is in the source text.",
        example: "claim_id: c1\nstatement: Sells cosmetics through its own stores.\nquote: \"sells cosmetics through its own stores\"\nsource_type: filing\nperiod: 2024\npage: 12\nverified: true",
      },
      {
        id: "business",
        title: "Business",
        kind: "draft",
        bound: "business_v1",
        callsite: "business",
        steps: ["identify_business_model", "identify_customers", "assess_competitive_advantage", "identify_business_risks"],
        note: "A draft that cites a figure or a claim that is not on the record is dropped. Python keeps the section.",
        example: "status: drafted\nsells: Cosmetics, mostly through its own stores.\ncustomers: Shoppers in those stores.\nmoat: The filing describes a brand that is hard to substitute.\nrisks: [One region is a large share of sales]\nclaim_ids: [c1]",
      },
      {
        id: "forensic",
        title: "Forensic",
        kind: "draft",
        bound: "forensic_v1",
        callsite: "forensic",
        steps: ["read_stored_ratios", "note_adjustments", "flag_claim_kinds"],
        note: "Reads stored ratios. It does not write PEGY, category, or weight.",
        example: "status: drafted\nearnings_quality: Cash earnings support the reported profit.\nflags: []\nmetric_keys: [operating_margin]\nNo PEGY, category, or weight.",
      },
      {
        id: "growth",
        title: "Growth",
        kind: "draft",
        bound: "growth_v1",
        callsite: "growth",
        steps: ["read_historical_growth", "read_guidance", "compare_execution"],
        note: "Compares the record with itself. It does not invent a forecast.",
        example: "status: drafted\nhistorical: Earnings grew about 12% a year over three years.\nguidance: The filing repeats a mid-teens ambition. No forecast is stored.\nexecution: Revenue grew with earnings, at about 11% a year.",
      },
    ],
  },
  {
    id: "classify",
    title: "Classify each listing",
    state: "classified",
    summary: "The plugged strategy writes one verdict. The other strategies are not run.",
    skip: "Skipped when the gate blocked the row.",
    example: "SAMPLE.PA\nstrategy: the one plugged on Strategies\ncategory: stalwart\nA verdict is not a buy signal.",
    slots: [
      {
        id: "classify",
        title: "Strategy",
        kind: "engine",
        bound: "the plugged strategy",
        callsite: "classify",
        steps: ["read the plugged strategy", "write one verdict"],
        note: "Lynch, CANSLIM, and Minervini are separate strategies. Plug one on the Strategies page. A verdict is not a buy signal.",
        example: "strategy: Lynch\ncategory: stalwart\ncategory_label: Stalwart\nconfidence: medium",
      },
    ],
  },
  {
    id: "score",
    title: "Score each category",
    state: "valued",
    summary: "The same strategy writes the score. A second strategy is not scored beside it.",
    skip: "Skipped when the gate blocked the row.",
    example: "SAMPLE.PA\nstrategy: the one plugged on Strategies\nvaluation follows that verdict",
    slots: [
      {
        id: "valuation",
        title: "Strategy score",
        kind: "engine",
        bound: "the plugged strategy",
        callsite: "score",
        steps: ["read the verdict", "write the score"],
        note: "The score belongs to the plugged strategy. Lynch may still use its bank engine when that strategy is plugged.",
        example: "valuation.score: 6.5\nformula follows the plugged strategy",
      },
    ],
  },
  {
    id: "story",
    title: "Write the two-minute story",
    state: null,
    summary: "The story draft explains the record. The category field stays as written.",
    skip: null,
    example: "SAMPLE.PA\nThe category field stays stalwart.",
    slots: [
      {
        id: "story",
        title: "Story",
        kind: "draft",
        bound: "story_v1",
        callsite: "story",
        steps: ["read_the_record", "write_the_story"],
        note: "One rewrite if the draft cites something that is not on the record. Then the Python story remains.",
        example: "status: drafted\nheadline: A large cosmetics company growing about 12% a year.\nstory: Sample SA sells cosmetics through its own stores. Earnings grew with revenue. PEGY is 1.00, fair. The category on the record is stalwart.",
      },
    ],
  },
  {
    id: "review",
    title: "Review the scores",
    state: "challenged",
    summary: "Python checks and the red-team draft can each set material. A material flag returns the row to research once.",
    skip: null,
    example: "SAMPLE.PA\nstate: challenged\nmaterial: false\nOne retry is still unused.",
    slots: [
      {
        id: "checks",
        title: "Python checks",
        kind: "fixed",
        bound: "review.py",
        callsite: null,
        steps: ["cash", "rising debt", "uncovered dividend", "story contradiction"],
        note: "May lower research confidence one step. It does not change classification confidence.",
        example: "status: clear\nchecks: []\nbear_note: none\nresearch confidence: medium\nclassification confidence stays medium",
      },
      {
        id: "review",
        title: "Red team",
        kind: "draft",
        bound: "review_v1",
        callsite: "review",
        steps: ["read_the_checks", "challenge_the_thesis"],
        note: "May set material and a bear note. It does not change category, ratios, or classification confidence.",
        example: "material: false\nbear_note: Sales lean on one region, and the filing already lists that risk.\ncategory, PEGY, and classification confidence unchanged",
      },
    ],
  },
  {
    id: "report",
    title: "Write the research report",
    state: "published",
    summary: "The report is written from the record. A row with a failed agent run is not published.",
    skip: null,
    example: "state: published\nPeter Lynch category: The category is Stalwart. Confidence is medium. The rules wrote the category.\nFinal research conclusion: The category remains Stalwart. The review found no contradiction.",
    slots: [],
  },
  {
    id: "save",
    title: "Save the label table",
    state: null,
    summary: "The company record and the classification table are written locally. A database copy follows the file.",
    skip: null,
    example: "file: companies/SAMPLE.PA/record.json\ncopy: local_state, kind record, key SAMPLE.PA\ntable: classifications.csv includes SAMPLE.PA",
    slots: [],
  },
  {
    id: "screen",
    title: "Rank a screen from the scores",
    state: null,
    summary: "Order the saved rows. This does not rescore them.",
    skip: null,
    example: "rank: 1\nticker: SAMPLE.PA\ncategory: stalwart\nvaluation: 6.5\nThe score is not recomputed.",
    slots: [],
  },
  {
    id: "decide",
    title: "Record the fund decision",
    state: "decided",
    summary: "The committee chooses an action from the mandate. It does not choose a weight.",
    skip: null,
    example: "SAMPLE.PA\nstate: decided\nThe committee does not write a weight.",
    slots: [
      {
        id: "committee",
        title: "Committee",
        kind: "draft",
        bound: "committee_v1",
        callsite: "decide",
        steps: ["read_the_mandate", "choose_the_action"],
        note: "Initiate is dropped when the mandate is pass or watch. Conviction is not a weight.",
        example: "action: initiate\nallowed: [pass, watch, initiate]\nconviction: medium\nkill_criteria: [quality_drop, pegy_leaves_attractive]\nthesis: Stalwart, PEGY fair, review clear. No weight.",
      },
    ],
  },
  {
    id: "book",
    title: "Allocate the book",
    state: null,
    summary: "Python assigns weights in screen order. Caps are cut, never loosened, and never grossed up.",
    skip: null,
    example: "SAMPLE.PA\naction: initiate\ncategory: stalwart\nweight: 0.04\ncash: 0.96\nstatus: under_diversified\nOne holding is below the eight-name floor, so the rest stays cash.",
    slots: [],
  },
  {
    id: "backtest",
    title: "Backtest the rules",
    state: null,
    summary: "Compare a past label with the current one when a point-in-time source exists. Otherwise the backtest is refused.",
    skip: null,
    example: "status: refused\nreason: No point-in-time source is stored.\nThe current label is not rewritten.",
    slots: [],
  },
];

export function withPluggedSource(label: string): FlowStep[] {
  return FLOW.map((step) => {
    if (step.id !== "load") return step;
    return {
      ...step,
      slots: step.slots.map((slot) => (slot.id === "source" ? { ...slot, bound: label } : slot)),
    };
  });
}

export const FLOW_ASIDE =
  "After a decision, a known event that hits a stored kill criterion sets the row stale. It does not change the category or the weight.";
