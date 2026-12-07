from enum import Enum


class Category(str, Enum):
    unclassified = "unclassified"
    turnaround = "turnaround"
    cyclical = "cyclical"
    asset_play = "asset_play"
    fast_grower = "fast_grower"
    stalwart = "stalwart"
    slow_grower = "slow_grower"


CATEGORY_LABELS: dict[Category, str] = {
    Category.unclassified: "Unclassified",
    Category.turnaround: "Turnaround",
    Category.cyclical: "Cyclical",
    Category.asset_play: "Asset play",
    Category.fast_grower: "Fast grower",
    Category.stalwart: "Stalwart",
    Category.slow_grower: "Slow grower",
}
