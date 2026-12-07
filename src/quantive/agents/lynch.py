"""Lynch is the classify engine and the default valuation engine."""

from quantive.agents.spec import AgentSpec
from quantive.classify import classify
from quantive.score import score_row

ENGINE_RUNNERS = {
    "lynch_classify": classify,
    "lynch_valuation": score_row,
}


def register_lynch(registry) -> None:
    registry.register(
        AgentSpec(
            id="lynch_v1",
            slot="classify",
            kind="engine",
            steps=("read_the_rules", "write_the_label"),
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
