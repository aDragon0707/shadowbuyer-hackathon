"""Network pre-flight diagnostics for campus TUN + Bright Data routing."""

from __future__ import annotations

import asyncio
import logging
import os
import socket
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import aiohttp

logger = logging.getLogger(__name__)

BRIGHTDATA_SUPERPROXY_HOST = "superproxy.lum-superproxy.io"
DEFAULT_LLM_ENDPOINTS = (
    "https://api.anthropic.com",
    "https://api.openai.com",
)
_PROXY_ENV_VARS = (
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
)
LOCAL_TUN_PROXY = "http://127.0.0.1:10808"
LOCAL_TUN_HOST = "127.0.0.1"
LOCAL_TUN_PORT = 10808


@dataclass(frozen=True)
class EndpointProbe:
    name: str
    host: str
    port: int
    ok: bool
    latency_ms: float | None = None
    error: str | None = None
    tcp_max_segment: int | None = None
    mtu_warning: str | None = None


@dataclass(frozen=True)
class DNSProbe:
    host: str
    ok: bool
    addresses: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass(frozen=True)
class NetworkPreflightResult:
    probes: list[EndpointProbe]
    dns_probes: list[DNSProbe]
    baseline_latency_ms: float | None
    recommended_timeout_seconds: int
    recommend_trust_env: bool
    trust_env_reason: str
    proxy_env_present: bool
    warnings: list[str] = field(default_factory=list)

    @property
    def high_latency(self) -> bool:
        return self.baseline_latency_ms is not None and self.baseline_latency_ms > 500


async def run_network_preflight(
    *,
    unlocker_endpoint: str = "https://api.brightdata.com/request",
    llm_endpoints: tuple[str, ...] = DEFAULT_LLM_ENDPOINTS,
    timeout_seconds: int = 30,
    probe_timeout_seconds: float = 3.0,
) -> NetworkPreflightResult:
    """Probe Bright Data and LLM endpoints through the active network interface.

    The active interface may be a campus Global TUN. Diagnostics are intentionally
    best-effort: callers should use the result to tune timeouts and logging, not
    fail application startup solely because one probe is unavailable.
    """
    remote_hosts = [
        BRIGHTDATA_SUPERPROXY_HOST,
        _host_from_url(unlocker_endpoint),
        *[_host_from_url(endpoint) for endpoint in llm_endpoints if endpoint],
    ]
    dns_probes = [test_dns_resolution(host) for host in remote_hosts]

    endpoints = [
        ("local_tun_gateway", LOCAL_TUN_HOST, LOCAL_TUN_PORT),
        *[
            (f"llm_{index}", _host_from_url(endpoint), _port_from_url(endpoint))
            for index, endpoint in enumerate(llm_endpoints, start=1)
            if endpoint
        ],
    ]

    probes = await asyncio.gather(
        *[
            tcp_connect_probe(name, host, port, timeout_seconds=probe_timeout_seconds)
            for name, host, port in endpoints
        ],
        return_exceptions=True,
    )
    normalized_probes = [
        probe if isinstance(probe, EndpointProbe) else EndpointProbe(
            name="unknown",
            host="unknown",
            port=0,
            ok=False,
            error=str(probe),
        )
        for probe in probes
    ]

    successful_latencies = [
        probe.latency_ms
        for probe in normalized_probes
        if probe.ok and probe.latency_ms is not None
    ]
    baseline_latency_ms = max(successful_latencies) if successful_latencies else None
    recommended_timeout_seconds = _adaptive_timeout(timeout_seconds, baseline_latency_ms)

    warnings = [
        probe.mtu_warning
        for probe in normalized_probes
        if probe.mtu_warning
    ]
    proxy_env_present = any(os.getenv(name) for name in _PROXY_ENV_VARS)
    recommend_trust_env, trust_env_reason = await advise_trust_env(
        unlocker_endpoint=unlocker_endpoint,
        proxy_env_present=proxy_env_present,
        probe_timeout_seconds=probe_timeout_seconds,
    )

    result = NetworkPreflightResult(
        probes=normalized_probes,
        dns_probes=dns_probes,
        baseline_latency_ms=baseline_latency_ms,
        recommended_timeout_seconds=recommended_timeout_seconds,
        recommend_trust_env=recommend_trust_env,
        trust_env_reason=trust_env_reason,
        proxy_env_present=proxy_env_present,
        warnings=warnings,
    )
    log_preflight_result(result)
    return result


async def log_baseline_latency(
    host: str = LOCAL_TUN_HOST,
    port: int = LOCAL_TUN_PORT,
    *,
    timeout_seconds: float = 3.0,
) -> float | None:
    """Log a simple TCP-connect latency baseline before an audit run."""
    probe = await tcp_connect_probe(
        "baseline",
        host,
        port,
        timeout_seconds=timeout_seconds,
    )
    if probe.ok:
        logger.info(
            "Network baseline latency: %s:%s %.0fms",
            probe.host,
            probe.port,
            probe.latency_ms or 0,
        )
        if probe.mtu_warning:
            logger.warning("%s", probe.mtu_warning)
        return probe.latency_ms

    logger.warning(
        "Network baseline latency unavailable for %s:%s: %s",
        probe.host,
        probe.port,
        probe.error,
    )
    return None


def test_dns_resolution(host: str) -> DNSProbe:
    """Test local DNS resolution explicitly for diagnostics only."""
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        probe = DNSProbe(
            host=host,
            ok=False,
            error=f"gaierror {exc.errno}: {exc.strerror}",
        )
        logger.warning(
            "Local DNS resolution failed for %s: %s. This is acceptable when "
            "Unlocker traffic is sent through HTTP_PROXY/HTTPS_PROXY.",
            host,
            probe.error,
        )
        return probe
    except Exception as exc:
        probe = DNSProbe(host=host, ok=False, error=f"{type(exc).__name__}: {exc}")
        logger.warning("Local DNS resolution failed for %s: %s", host, probe.error)
        return probe

    addresses = sorted({info[4][0] for info in infos if info[4]})
    logger.info("Local DNS resolution ok for %s: %s", host, ", ".join(addresses))
    return DNSProbe(host=host, ok=True, addresses=addresses)


def local_tun_proxy_status() -> tuple[bool, str]:
    """Check whether HTTP(S)_PROXY is configured for the local VLESS mixed port."""
    http_proxy = os.getenv("HTTP_PROXY") or os.getenv("http_proxy") or ""
    https_proxy = os.getenv("HTTPS_PROXY") or os.getenv("https_proxy") or ""
    http_ok = http_proxy.rstrip("/") == LOCAL_TUN_PROXY
    https_ok = https_proxy.rstrip("/") == LOCAL_TUN_PROXY

    if http_ok and https_ok:
        return True, "HTTP_PROXY and HTTPS_PROXY point to http://127.0.0.1:10808"
    return (
        False,
        "Expected HTTP_PROXY and HTTPS_PROXY to point to "
        f"{LOCAL_TUN_PROXY}; current HTTP_PROXY={http_proxy!r}, HTTPS_PROXY={https_proxy!r}",
    )


def current_proxy_url() -> str | None:
    """Return the active HTTP(S) proxy URL that aiohttp should use explicitly."""
    return (
        os.getenv("HTTPS_PROXY")
        or os.getenv("https_proxy")
        or os.getenv("HTTP_PROXY")
        or os.getenv("http_proxy")
    )


async def tcp_connect_probe(
    name: str,
    host: str,
    port: int,
    *,
    timeout_seconds: float = 3.0,
) -> EndpointProbe:
    start = time.perf_counter()
    try:
        family, socktype, proto, _, sockaddr = socket.getaddrinfo(
            host,
            port,
            type=socket.SOCK_STREAM,
        )[0]
        sock = socket.socket(family, socktype, proto)
        sock.setblocking(False)
        sock.settimeout(timeout_seconds)
        try:
            await asyncio.wait_for(
                asyncio.get_running_loop().sock_connect(sock, sockaddr),
                timeout=timeout_seconds,
            )
            latency_ms = (time.perf_counter() - start) * 1000
            tcp_max_segment = _tcp_max_segment(sock)
            mtu_warning = _mtu_warning(tcp_max_segment)
            return EndpointProbe(
                name=name,
                host=host,
                port=port,
                ok=True,
                latency_ms=latency_ms,
                tcp_max_segment=tcp_max_segment,
                mtu_warning=mtu_warning,
            )
        finally:
            sock.close()
    except Exception as exc:
        return EndpointProbe(
            name=name,
            host=host,
            port=port,
            ok=False,
            error=f"{type(exc).__name__}: {exc}",
        )


async def advise_trust_env(
    *,
    unlocker_endpoint: str,
    proxy_env_present: bool | None = None,
    probe_timeout_seconds: float = 3.0,
) -> tuple[bool, str]:
    """Return whether aiohttp should respect HTTP(S)_PROXY env vars.

    Global TUN VPNs usually route transparently, so env proxies can create
    proxy-on-proxy paths when talking to Bright Data. If proxy env vars exist,
    compare direct vs. trust_env HEAD probes and pick the lower-risk path.
    """
    proxy_env_present = (
        any(os.getenv(name) for name in _PROXY_ENV_VARS)
        if proxy_env_present is None
        else proxy_env_present
    )
    if not proxy_env_present:
        return False, "No HTTP(S)_PROXY/ALL_PROXY env vars detected; keep trust_env=False for TUN routing."

    direct = await _http_probe(unlocker_endpoint, trust_env=False, timeout_seconds=probe_timeout_seconds)
    env = await _http_probe(unlocker_endpoint, trust_env=True, timeout_seconds=probe_timeout_seconds)

    if direct[0] and not env[0]:
        return False, "Direct probe succeeded and env-proxy probe failed; avoid proxy-on-proxy with trust_env=False."
    if env[0] and not direct[0]:
        return True, "Only env-proxy probe succeeded; use trust_env=True for this network."
    if direct[0] and env[0]:
        direct_ms = direct[1] or float("inf")
        env_ms = env[1] or float("inf")
        if env_ms + 100 < direct_ms:
            return True, f"Env proxy path is faster ({env_ms:.0f}ms vs {direct_ms:.0f}ms); use trust_env=True."
        return False, f"Direct path is comparable/faster ({direct_ms:.0f}ms vs {env_ms:.0f}ms); avoid proxy-on-proxy."

    return False, "Both direct and env-proxy HTTP probes failed; defaulting to trust_env=False to avoid proxy chaining."


def log_preflight_result(result: NetworkPreflightResult) -> None:
    baseline = (
        f"{result.baseline_latency_ms:.0f}ms"
        if result.baseline_latency_ms is not None
        else "unavailable"
    )
    logger.info(
        "Network preflight: baseline=%s timeout=%ss trust_env=%s (%s)",
        baseline,
        result.recommended_timeout_seconds,
        result.recommend_trust_env,
        result.trust_env_reason,
    )
    for probe in result.probes:
        if probe.ok:
            logger.info(
                "Network probe ok: %s %s:%s %.0fms mss=%s",
                probe.name,
                probe.host,
                probe.port,
                probe.latency_ms or 0,
                probe.tcp_max_segment,
            )
        else:
            logger.warning(
                "Network probe failed: %s %s:%s %s",
                probe.name,
                probe.host,
                probe.port,
                probe.error,
            )
    for warning in result.warnings:
        logger.warning("%s", warning)
    for probe in result.dns_probes:
        if probe.ok:
            logger.info("DNS probe ok: %s -> %s", probe.host, ", ".join(probe.addresses))
        else:
            logger.warning("DNS probe failed: %s %s", probe.host, probe.error)


def _adaptive_timeout(base_timeout_seconds: int, baseline_latency_ms: float | None) -> int:
    if baseline_latency_ms is None or baseline_latency_ms <= 500:
        return base_timeout_seconds
    latency_seconds = baseline_latency_ms / 1000
    return max(base_timeout_seconds, int(base_timeout_seconds + (latency_seconds * 4) + 5))


async def _http_probe(
    url: str,
    *,
    trust_env: bool,
    timeout_seconds: float,
) -> tuple[bool, float | None, str | None]:
    timeout = aiohttp.ClientTimeout(total=timeout_seconds)
    start = time.perf_counter()
    try:
        async with aiohttp.ClientSession(
            timeout=timeout,
            trust_env=trust_env,
            connector=create_gateway_tcp_connector(),
        ) as session:
            async with session.head(
                url,
                allow_redirects=True,
                proxy=current_proxy_url() if trust_env else None,
            ) as response:
                response.release()
                return True, (time.perf_counter() - start) * 1000, None
    except Exception as exc:
        return False, None, f"{type(exc).__name__}: {exc}"


def _host_from_url(url: str) -> str:
    split = urlsplit(url)
    return split.hostname or url


def _port_from_url(url: str) -> int:
    split = urlsplit(url)
    if split.port:
        return split.port
    return 443 if split.scheme == "https" else 80


def create_gateway_tcp_connector(*, ssl: bool | None = None) -> aiohttp.TCPConnector:
    """Connector policy for a local system gateway / TUN path.

    With trust_env=True and HTTP(S)_PROXY=http://127.0.0.1:10808, aiohttp
    connects to the local gateway and sends the upstream hostname in the CONNECT
    request. That means upstream DNS resolution is handled by the gateway/VPN
    path rather than by the campus network. DNS cache is disabled to avoid stale
    local answers if the proxy environment changes.
    """
    return aiohttp.TCPConnector(
        use_dns_cache=False,
        ttl_dns_cache=0,
        limit_per_host=8,
        enable_cleanup_closed=True,
        ssl=ssl,
    )


def _tcp_max_segment(sock: socket.socket) -> int | None:
    tcp_maxseg = getattr(socket, "TCP_MAXSEG", None)
    if tcp_maxseg is None:
        return None
    try:
        return int(sock.getsockopt(socket.IPPROTO_TCP, tcp_maxseg))
    except OSError:
        return None


def _mtu_warning(tcp_max_segment: int | None) -> str | None:
    if tcp_max_segment is None:
        return None
    if tcp_max_segment < 1200:
        return (
            "MTU sensitivity warning: TCP max segment is "
            f"{tcp_max_segment} bytes, which suggests packet fragmentation risk "
            "on the current TUN path. Consider lowering VPN MTU or enabling MSS clamping."
        )
    return None
