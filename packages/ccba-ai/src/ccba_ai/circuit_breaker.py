"""Local Fast-Fail Circuit Breaker for CCBA AI Gateway.

Provides in-memory circuit breaker protection to fail fast when AI Gateway
or Tailscale VPN connectivity is broken, preventing batch pipeline hangs.
"""

from __future__ import annotations

import threading
import time
from enum import Enum
from typing import Any

from ccba_ai.exceptions import CCBAErrorCode, format_error_json


class CircuitState(str, Enum):
    """Circuit Breaker States."""

    CLOSED = "CLOSED"  # Normal operation: all requests allowed
    OPEN = "OPEN"  # Fast-fail: connection failed repeatedly, reject calls immediately
    HALF_OPEN = "HALF_OPEN"  # Probe mode: test if gateway recovered with a single trial request


class CircuitBreakerOpenError(Exception):
    """Raised when request is rejected because Circuit Breaker is OPEN."""

    def __init__(
        self,
        message: str = "AI Gateway is currently unreachable. Circuit breaker is OPEN (fast-fail mode).",
        suggestion: str = "Check Tailscale VPN status (AI_GATEWAY_URL :8090) or wait for cooldown period.",
        extra: dict[str, Any] | None = None,
    ) -> None:
        self.code = CCBAErrorCode.CIRCUIT_BREAKER_OPEN
        self.message = message
        self.suggestion = suggestion
        self.extra = extra or {}
        self.json_output = format_error_json(self.code, self.message, self.suggestion, self.extra)
        super().__init__(self.json_output)

    def to_json(self) -> str:
        """Return JSON formatted error string."""
        return self.json_output


class CircuitBreaker:
    """In-memory Fast-Fail Circuit Breaker with Recovery Cooldown."""

    def __init__(
        self,
        failure_threshold: int = 3,
        recovery_timeout: float = 30.0,
    ) -> None:
        """Initialize Circuit Breaker.

        Args:
            failure_threshold: Number of consecutive connection failures before opening circuit.
            recovery_timeout: Cooldown time in seconds before attempting probe in HALF_OPEN.
        """
        self.failure_threshold = max(1, failure_threshold)
        self.recovery_timeout = max(0.001, recovery_timeout)
        self.state: CircuitState = CircuitState.CLOSED
        self.failure_count: int = 0
        self._last_state_change: float = time.time()
        self._state_changed_mono: float = time.monotonic()
        self.last_failure_time: float = 0.0
        self._half_open_probe_in_flight: bool = False
        self._lock = threading.Lock()

    @property
    def last_state_change(self) -> float:
        """Wall-clock timestamp of the most recent state transition."""
        with self._lock:
            return self._last_state_change

    @last_state_change.setter
    def last_state_change(self, value: float) -> None:
        """Update wall-clock timestamp and align monotonic baseline for external adjustments."""
        with self._lock:
            self._last_state_change = value
            self._state_changed_mono = time.monotonic() - (time.time() - value)

    def _allow_request_locked(self, now_mono: float, now_wall: float) -> bool:
        """Evaluate and transition breaker state while holding self._lock."""
        if self.state == CircuitState.CLOSED:
            return True

        if self.state == CircuitState.OPEN:
            if now_mono - self._state_changed_mono >= self.recovery_timeout:
                self.state = CircuitState.HALF_OPEN
                self._last_state_change = now_wall
                self._state_changed_mono = now_mono
                self._half_open_probe_in_flight = True
                return True
            return False

        # HALF_OPEN admits a single trial probe; abandoned probes recover after recovery_timeout.
        if (
            not self._half_open_probe_in_flight
            or now_mono - self._state_changed_mono >= self.recovery_timeout
        ):
            self._half_open_probe_in_flight = True
            self._last_state_change = now_wall
            self._state_changed_mono = now_mono
            return True
        return False

    def allow_request(self) -> bool:
        """Check whether a request is allowed through the circuit breaker.

        Returns:
            True if request should proceed, False if circuit is OPEN and within cooldown
            or a HALF_OPEN probe is already in flight.
        """
        with self._lock:
            return self._allow_request_locked(time.monotonic(), time.time())

    def check_allowed(self) -> None:
        """Ensure requests are allowed, or raise CircuitBreakerOpenError immediately."""
        with self._lock:
            now_mono = time.monotonic()
            now_wall = time.time()
            if self._allow_request_locked(now_mono, now_wall):
                return
            remaining = max(
                0.0, round(self.recovery_timeout - (now_mono - self._state_changed_mono), 1)
            )
            state_val = self.state.value
            failures = self.failure_count
        raise CircuitBreakerOpenError(
            message=f"AI Gateway connection failure threshold reached ({failures} consecutive errors). Circuit is OPEN.",
            suggestion=f"Wait {remaining}s for cooldown or check Tailscale connection to Server Spark.",
            extra={
                "state": state_val,
                "consecutive_failures": failures,
                "cooldown_remaining_sec": remaining,
            },
        )

    def record_success(self) -> None:
        """Record a successful API response and close circuit."""
        with self._lock:
            self.failure_count = 0
            self._half_open_probe_in_flight = False
            if self.state != CircuitState.CLOSED:
                self.state = CircuitState.CLOSED
                self._last_state_change = time.time()
                self._state_changed_mono = time.monotonic()

    def record_failure(self, exc: Exception | None = None) -> None:
        """Record a connection or timeout failure.

        Args:
            exc: The exception caught during the API call.
        """
        with self._lock:
            now_wall = time.time()
            now_mono = time.monotonic()
            self.last_failure_time = now_wall
            self.failure_count += 1

            if self.state == CircuitState.HALF_OPEN:
                # Probe request failed -> trip back to OPEN immediately
                self.state = CircuitState.OPEN
                self._last_state_change = now_wall
                self._state_changed_mono = now_mono
                self._half_open_probe_in_flight = False
            elif self.state == CircuitState.CLOSED:
                if self.failure_count >= self.failure_threshold:
                    self.state = CircuitState.OPEN
                    self._last_state_change = now_wall
                    self._state_changed_mono = now_mono
                    self._half_open_probe_in_flight = False

    def reset(self) -> None:
        """Manually reset the circuit breaker to CLOSED state."""
        with self._lock:
            self.state = CircuitState.CLOSED
            self.failure_count = 0
            self._last_state_change = time.time()
            self._state_changed_mono = time.monotonic()
            self.last_failure_time = 0.0
            self._half_open_probe_in_flight = False
