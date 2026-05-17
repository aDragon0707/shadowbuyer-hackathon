"""Abstract agent interfaces for the 1-3-1 audit topology.

The classes in this module define contracts only. They do not perform network
I/O, extraction, persistence, or graph writes. Concrete implementations must
preserve the evidence-chain invariants defined by the Pydantic models.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Any

from shadowbuyer.models.capture import CaptureResult
from shadowbuyer.models.experiment import ExperimentConfig
from shadowbuyer.models.extraction import ExtractionResult
from shadowbuyer.models.report import DisparityReport
from shadowbuyer.models.request import TargetRequest


logger = logging.getLogger(__name__)


class BaseAgent(ABC):
    """Minimal async lifecycle contract shared by all agent roles."""

    agent_id: str

    def __init__(self, agent_id: str) -> None:
        self.agent_id = agent_id
        self._logger = logging.getLogger(f"{__name__}.{agent_id}")

    async def setup(self) -> None:
        """Open optional resources needed by a concrete agent."""

    async def teardown(self) -> None:
        """Close optional resources opened during setup."""

    @abstractmethod
    async def run(self, *args: Any, **kwargs: Any) -> Any:
        """Execute the concrete agent role."""

    async def __aenter__(self) -> "BaseAgent":
        await self.setup()
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.teardown()


class BaseWorker(BaseAgent):
    """Abstract Worker contract for one target request capture.

    A Worker receives a Coordinator-issued TargetRequest and returns a
    CaptureResult that points to persisted HTML and screenshot evidence.
    Workers must not generate or mutate canonical fingerprint headers.
    """

    @abstractmethod
    async def capture(self, request: TargetRequest) -> CaptureResult:
        """Capture one target request and return persisted evidence metadata."""

    async def run(self, request: TargetRequest) -> CaptureResult:
        """Run the worker capture contract."""

        return await self.capture(request)


class BaseReviewer(BaseAgent):
    """Abstract Reviewer contract for evidence extraction.

    The reviewer consumes a persisted CaptureResult and emits an ExtractionResult
    with source hashes that preserve traceability back to the captured evidence.
    """

    @abstractmethod
    async def extract(self, capture: CaptureResult) -> ExtractionResult:
        """Extract a traceable observation from one persisted capture."""

    async def run(self, capture: CaptureResult) -> ExtractionResult:
        """Run the reviewer extraction contract."""

        return await self.extract(capture)


class BaseCoordinator(BaseAgent):
    """Abstract Coordinator contract for a bounded experiment run.

    The Coordinator owns the canonical experiment configuration, dispatches
    worker captures, invokes reviewers, and returns the final report contract.
    """

    @abstractmethod
    async def coordinate(self, config: ExperimentConfig) -> DisparityReport:
        """Execute one bounded audit experiment and return its report."""

    async def run(self, config: ExperimentConfig) -> DisparityReport:
        """Run the coordinator contract."""

        return await self.coordinate(config)
