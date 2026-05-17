"""
D-Day MVP Smoke Test Runner for Algorithmic Equity Audit Framework (AEAF).
This runner bypasses generic CLI clutter to enforce strict academic and architectural baselines.
"""

import asyncio
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

# 假设你使用了 dotenv，如果没有请确保环境变量已在外部 export
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from shadowbuyer.agents.audit_reviewer import AuditReviewer
from shadowbuyer.agents.coordinator import Coordinator
from shadowbuyer.agents.extraction_reviewer import ExtractionReviewer
from shadowbuyer.agents.worker import BookingWorker
from shadowbuyer.config import get_settings # 假设你有这个
from shadowbuyer.graph.loader import Neo4jLoader
from shadowbuyer.models.experiment import ExperimentConfig, JitterPolicy
from shadowbuyer.storage.evidence import EvidenceManager

# --- 1. 日志 Trace ID 穿透过滤器 ---
class TraceIdFilter(logging.Filter):
    """Injects trace_id into log records for lineage tracking."""
    def __init__(self, trace_id: str):
        super().__init__()
        self.trace_id = trace_id

    def filter(self, record):
        record.trace_id = self.trace_id
        return True

def setup_d_day_logger(trace_id: str) -> logging.Logger:
    logger = logging.getLogger("d_day_runner")
    logger.setLevel(logging.INFO)
    handler = logging.StreamHandler()
    formatter = logging.Formatter(
        "[%(asctime)s] [%(levelname)s] [Trace:%(trace_id)s] %(message)s"
    )
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    logger.addFilter(TraceIdFilter(trace_id))
    return logger

# --- 2. 独立代理凭据解析 ---
def get_brightdata_creds(index: int) -> tuple[str, str]:
    """Fetch indexed credentials, falling back to base credentials if missing."""
    base_user = os.environ.get("BRIGHTDATA_USERNAME", "")
    base_pass = os.environ.get("BRIGHTDATA_PASSWORD", "")
    
    user = os.environ.get(f"BRIGHTDATA_USERNAME_{index}", base_user)
    password = os.environ.get(f"BRIGHTDATA_PASSWORD_{index}", base_pass)
    
    if not user or not password:
        raise ValueError(f"Missing Bright Data credentials for worker index {index}. Check .env")
    return user, password

# --- 3. D-Day 核心执行流 ---
async def run_d_day_smoke_test():
    run_trace_id = f"D-DAY-{uuid.uuid4().hex[:8].upper()}"
    logger = setup_d_day_logger(run_trace_id)
    logger.info("Initializing D-Day MVP Smoke Test...")

    # 锚定 D-Day 专属证据根目录
    evidence_dir = Path("./evidence/d_day_smoke")
    evidence_manager = EvidenceManager(artifacts_root=evidence_dir)
    logger.info(f"Evidence root secured at: {evidence_dir.absolute()}")

    # 构建 3 个独立的 Worker (1-3-1 的 3)
    workers = []
    for i in range(1, 4):
        user, pwd = get_brightdata_creds(i)
        # 注意：这里需要替换为你实际的 UnlockerClient 构造方式
        # unlocker = UnlockerClient(username=user, password=pwd)
        # worker = BookingWorker(worker_id=f"worker_sg_us_{i}", unlocker=unlocker)
        # 假设你为了跑通，伪代码如下：
        logger.info(f"Configuring Worker {i} with independent proxy credentials...")
        worker = BookingWorker(worker_id=f"worker_sg_us_{i}") # 替换为实际依赖
        workers.append(worker)

    # 构建 Reviewers (1-3-1 的 1)
    extraction_reviewer = ExtractionReviewer(reviewer_id="ext_rev_01", use_screenshot=True)
    
    # 强制统计门限：min_samples_per_country=5
    audit_reviewer = AuditReviewer(
        reviewer_id="aud_rev_01", 
        significance_alpha=0.05,
        # min_samples_per_country=5  # 确保你之前的 AuditReviewer 已支持此参数
    )

    # 初始化 Neo4j Loader
    neo4j_uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    neo4j_user = os.environ.get("NEO4J_USER", "neo4j")
    neo4j_password = os.environ.get("NEO4J_PASSWORD", "")
    neo4j_loader = Neo4jLoader(uri=neo4j_uri, user=neo4j_user, password=neo4j_password)
    await neo4j_loader.connect()

    # 构建 Coordinator
    coordinator = Coordinator(
        workers=workers,
        extraction_reviewer=extraction_reviewer,
        audit_reviewer=audit_reviewer,
        neo4j_loader=neo4j_loader,
        evidence_manager=evidence_manager
    )

    # 配置 D-Day 实验参数 (SG vs US)
    config = ExperimentConfig(
        experiment_id=f"D-DAY-SG-US-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M')}",
        countries=["SG", "US"],
        repetitions_per_country=25,
        sampling_window_seconds=600,
        max_workers=3,
        jitter_policy=JitterPolicy(enabled=True, max_ms=1500),
        target_url_template="https://www.booking.com/searchresults.html?..." # 填入真实测试 URL
    )

    logger.info(f"Experiment {config.experiment_id} configured. Launching probes...")

    # 执行审计
    report = await coordinator.run_experiment(config)

    # --- 4. 捕获后台图谱任务异常并覆写 Report Notes ---
    # 等待 coordinator 提交的所有后台 ingest task 完成
    if coordinator._background_tasks:
        logger.info("Awaiting background Neo4j ingestion tasks to confirm lineage safety...")
        results = await asyncio.gather(*coordinator._background_tasks, return_exceptions=True)
        
        graph_failures = 0
        for res in results:
            if isinstance(res, Exception):
                graph_failures += 1
                error_msg = f"CRITICAL: Neo4j lineage ingestion failed during D-Day test: {res}"
                logger.error(error_msg)
                report.methodology_notes.append(error_msg)

        if graph_failures > 0:
            # 重新落盘更新后的 Report
            report_path = evidence_manager.persist_report(report)
            logger.warning(f"Report updated with {graph_failures} GraphDB failure notes at {report_path}")

    await neo4j_loader.close()

    # --- 5. 战报输出 ---
    print("\n" + "="*50)
    print("🎩 D-DAY MVP SMOKE TEST RESULTS")
    print("="*50)
    print(f"Trace ID      : {run_trace_id}")
    print(f"Experiment ID : {report.experiment_id}")
    print(f"Total Samples : {report.n_total_samples}")
    print(f"Significant?  : {report.is_significant}")
    if report.primary_p_value:
        print(f"P-Value       : {report.primary_p_value:.5f}")
    print("Labels        : " + ", ".join([l.value for l in report.labels]))
    print(f"Evidence Root : {evidence_dir.absolute()}")
    print("="*50 + "\n")

if __name__ == "__main__":
    asyncio.run(run_d_day_smoke_test())
