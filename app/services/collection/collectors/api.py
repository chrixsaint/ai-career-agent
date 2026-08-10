"""Asynchronous base collector for public REST APIs."""

from __future__ import annotations

import logging
from abc import abstractmethod
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Generic, TypeAlias, TypeVar

import httpx

from app.services.collection.base import BaseCollector
from app.services.collection.constants import DEFAULT_HTTP_TIMEOUT_SECONDS
from app.services.collection.exceptions import CollectionRequestError

T_ApiRaw = TypeVar("T_ApiRaw")
JSONValue: TypeAlias = (
    dict[str, "JSONValue"] | list["JSONValue"] | str | int | float | bool | None
)


class APICollector(BaseCollector[T_ApiRaw], Generic[T_ApiRaw]):
    """Shared async HTTP behavior for API-backed collectors."""

    def __init__(
        self,
        *,
        client: httpx.AsyncClient | None = None,
        timeout_seconds: float = DEFAULT_HTTP_TIMEOUT_SECONDS,
    ) -> None:
        super().__init__()
        self._client = client
        self._timeout_seconds = timeout_seconds
        self.logger = logging.getLogger(self.__class__.__name__)

    async def request_json(
        self,
        method: str,
        url: str,
        *,
        redact_values: Sequence[str] = (),
        **kwargs: object,
    ) -> JSONValue:
        """Send an HTTP request and parse the response payload as JSON."""
        if self._client is None:
            async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                return await self._send(
                    client,
                    method,
                    url,
                    redact_values=redact_values,
                    **kwargs,
                )
        return await self._send(
            self._client,
            method,
            url,
            redact_values=redact_values,
            **kwargs,
        )

    async def _send(
        self,
        client: httpx.AsyncClient,
        method: str,
        url: str,
        *,
        redact_values: Sequence[str] = (),
        **kwargs: object,
    ) -> JSONValue:
        try:
            with self._redact_httpx_logs(redact_values):
                response = await client.request(method=method, url=url, **kwargs)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as exc:
            raise CollectionRequestError(
                f"HTTP request failed for source '{self.source_name}'"
            ) from exc
        except ValueError as exc:
            raise CollectionRequestError(
                f"Response JSON decode failed for source '{self.source_name}'"
            ) from exc

    @abstractmethod
    async def fetch_raw_data(self) -> T_ApiRaw:
        """Retrieve API-specific raw payload for normalization."""

    @contextmanager
    def _redact_httpx_logs(self, redact_values: Sequence[str]) -> Iterator[None]:
        """Temporarily mask sensitive tokens in httpx logger output."""

        values = tuple(value for value in redact_values if value)
        if not values:
            yield
            return

        class _HttpxRedactionFilter(logging.Filter):
            def __init__(self, sensitive_values: tuple[str, ...]) -> None:
                super().__init__()
                self._sensitive_values = sensitive_values

            def filter(self, record: logging.LogRecord) -> bool:
                message = record.getMessage()
                for value in self._sensitive_values:
                    message = message.replace(value, "[REDACTED]")
                record.msg = message
                record.args = ()
                return True

        httpx_logger = logging.getLogger("httpx")
        redaction_filter = _HttpxRedactionFilter(values)
        httpx_logger.addFilter(redaction_filter)
        try:
            yield
        finally:
            httpx_logger.removeFilter(redaction_filter)
