"""The few API calls the harness makes, through the official SDK.

Two choices protect the money. The SDK retries a failed POST twice by default. A batch whose response was
lost may exist already, and sending it again would pay for it twice, so calls that create paid work are sent
once and the caller decides what a failure means. The address is passed explicitly, because the SDK would
otherwise take it from ANTHROPIC_BASE_URL and could send this project's key somewhere else.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from tollgate.live.config import Config
from tollgate.live.keys import Secret

BATCH_CREATE_SECONDS = 300


class NotCreated(RuntimeError):
    """The API answered with an error, so nothing was created and nothing is charged."""

    def __init__(self, message: str, status: int, retryable: bool):
        super().__init__(message)
        self.status, self.retryable = status, retryable


class OutcomeUnknown(RuntimeError):
    """No usable answer came back. The request may or may not have been carried out."""


class Unavailable(RuntimeError):
    """A free call failed after the SDK's own retries. Waiting and asking again costs nothing."""


@dataclass(frozen=True)
class Timed:
    """One synchronous answer: the message as returned, and how long it took on this machine."""

    message: dict
    first_text_seconds: float | None
    total_seconds: float


class Api:
    def __init__(self, key: Secret, config: Config, http_client=None):
        # These would add headers or debug logging to every request without this code asking for them.
        for name in ("ANTHROPIC_CUSTOM_HEADERS", "ANTHROPIC_LOG"):
            os.environ.pop(name, None)
        import anthropic
        import httpx2

        self._errors, self._transport_error = anthropic, httpx2.TransportError
        self._client = anthropic.Anthropic(api_key=key.reveal(), base_url=config.api["base_url"],
                                           open_telemetry=False, http_client=http_client)
        self._once = self._client.with_options(max_retries=0)
        sent, checked = self._client.default_headers["anthropic-version"], config.api["version"]
        if sent != checked:
            raise RuntimeError(f"the SDK sends API version {sent}, but live.toml was checked against {checked}")

    # Free calls.

    def model(self, model_id: str) -> dict:
        with self._free():
            return self._client.models.retrieve(model_id).to_dict(mode="json")

    def count_tokens(self, params: dict) -> int:
        counted = {k: v for k, v in params.items() if k != "max_tokens"}
        with self._free():
            return self._client.messages.count_tokens(**counted).input_tokens

    def get_batch(self, batch_id: str) -> dict:
        with self._free():
            return self._client.messages.batches.retrieve(batch_id).to_dict(mode="json")

    def list_batches(self) -> Iterator[dict]:
        """Newest first, every page."""
        with self._free():
            for batch in self._client.messages.batches.list(limit=100):
                yield batch.to_dict(mode="json")

    def batch_results(self, batch_id: str) -> Iterator[bytes]:
        """The results file, byte for byte."""
        with self._free(), self._client.messages.batches.with_streaming_response.results(batch_id) as response:
            yield from response.iter_bytes()

    # Calls that cost money. Each is sent once.

    def create_batch(self, requests: list[dict]) -> dict:
        try:
            batch = self._once.messages.batches.create(requests=requests, timeout=BATCH_CREATE_SECONDS)
            return batch.to_dict(mode="json")
        except self._errors.APIStatusError as err:
            # A 4xx answer means the batch was refused. A 5xx can arrive after the batch was made.
            if err.status_code < 500:
                raise _refused(err) from err
            raise OutcomeUnknown(f"{type(err).__name__} {err.status_code}") from err
        except self._errors.APIConnectionError as err:
            raise OutcomeUnknown(type(err).__name__) from err

    def create(self, params: dict) -> Timed:
        start = time.perf_counter()
        try:
            raw = self._once.messages.with_raw_response.create(**params)
        except self._errors.APIStatusError as err:
            raise _refused(err) from err
        except self._errors.APIConnectionError as err:
            raise OutcomeUnknown(type(err).__name__) from err
        return Timed(json.loads(raw.http_response.content), None, time.perf_counter() - start)

    def stream(self, params: dict) -> Timed:
        """Time to first text token counts from just before the request is sent. Thinking comes before it."""
        first, started = None, False
        start = time.perf_counter()
        try:
            with self._once.messages.stream(**params) as stream:
                for event in stream:
                    started = True
                    if first is None and event.type == "content_block_delta" and event.delta.type == "text_delta":
                        first = time.perf_counter() - start
                total = time.perf_counter() - start
                message = stream.get_final_message().to_dict(mode="json")
        except self._errors.APIStatusError as err:
            if started:
                raise OutcomeUnknown(f"the stream broke off: {type(err).__name__}") from err
            raise _refused(err) from err
        except (self._errors.APIConnectionError, self._transport_error) as err:
            raise OutcomeUnknown(type(err).__name__) from err
        return Timed(message, first, total)

    @contextmanager
    def _free(self):
        try:
            yield
        except self._errors.APIStatusError as err:
            if err.status_code == 429 or err.status_code >= 500:
                raise Unavailable(f"{type(err).__name__} {err.status_code}") from err
            raise _refused(err) from err
        except (self._errors.APIConnectionError, self._transport_error) as err:
            raise Unavailable(type(err).__name__) from err


def _refused(err) -> NotCreated:
    error = err.body.get("error", {}) if isinstance(err.body, dict) else {}
    return NotCreated(f"{err.status_code} {error.get('type', '')}: {error.get('message') or type(err).__name__}",
                      err.status_code, retryable=err.status_code in (408, 429) or err.status_code >= 500)
