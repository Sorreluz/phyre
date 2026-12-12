"""PhyRE: Open-Source 7-Stage OSINT Physical Reverse Engineering & Synthesis Engine."""

__version__ = "0.4.1"

from .models import (
    BuildGoal,
    BOMItem,
    Confidence,
    EvidenceClaim,
    FailureMode,
    FirstPrinciplesProposal,
    PatentRecord,
    PhysicalProject,
    ProductTeardown,
    RawMaterialItem,
    RedTeamAudit,
    RedTeamBucket,
    RedTeamVerdict,
    SubsystemComparison,
    TradeoffDecision,
    ValidationTest,
)

__all__ = [
    "__version__",
    "BuildGoal",
    "BOMItem",
    "Confidence",
    "EvidenceClaim",
    "FailureMode",
    "FirstPrinciplesProposal",
    "PatentRecord",
    "PhysicalProject",
    "ProductTeardown",
    "RawMaterialItem",
    "RedTeamAudit",
    "RedTeamBucket",
    "RedTeamVerdict",
    "SubsystemComparison",
    "TradeoffDecision",
    "ValidationTest",
]
