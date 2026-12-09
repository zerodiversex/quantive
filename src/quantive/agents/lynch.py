"""Lynch is the classify engine and the default valuation engine."""

from quantive.agents.spec import AgentSpec
from quantive.classify import CLASSIFY_STEPS, bank_classify, classify, payments_classify
from quantive.score import score_bank, score_payments, score_row, score_unfitted

from quantive.canslim import canslim_classify, canslim_valuation
from quantive.minervini import minervini_classify, minervini_valuation

ENGINE_RUNNERS = {
    "lynch_classify": classify,
    "lynch_valuation": score_row,
    "bank_classify": bank_classify,
    "payments_classify": payments_classify,
    "bank_valuation": score_bank,
    "payments_valuation": score_payments,
    "unfitted_valuation": score_unfitted,
    "canslim_classify": canslim_classify,
    "canslim_valuation": canslim_valuation,
    "minervini_classify": minervini_classify,
    "minervini_valuation": minervini_valuation,
}


def register_lynch(registry) -> None:
    registry.register(
        AgentSpec(
            id="lynch_v1",
            slot="classify",
            kind="engine",
            steps=CLASSIFY_STEPS,
            skill=None,
            tools=(),
            runner=classify,
        )
    )
    registry.register(
        AgentSpec(
            id="lynch_v1",
            slot="valuation",
            kind="engine",
            steps=("read_the_category", "write_the_score"),
            skill=None,
            tools=(),
            runner=score_row,
        )
    )
    registry.add_route("classify", "default", "lynch_v1")
    registry.add_route("valuation", "default", "lynch_v1")
