"""Outbound callback client for POST /ai/algo/callback/eval-result."""

from __future__ import annotations

import asyncio
import logging

import httpx

from .config import Settings
from .schemas import DetectCallback
from .store import Store

logger = logging.getLogger(__name__)


class CallbackClient:
    def __init__(self, settings: Settings, store: Store) -> None:
        self.url = settings.platform_callback_url
        self.token = settings.platform_token
        self.retries = settings.callback_retries
        self.timeout = settings.callback_timeout
        self.backoff = settings.callback_backoff
        self.store = store

    async def send(self, payload: DetectCallback) -> bool:
        body = payload.model_dump(exclude_none=True)

        # Development mode: no platform URL configured, keep the payload locally
        # so it can be inspected through GET /debug/callbacks.
        if not self.url:
            await self.store.add_callback(body, "local")
            logger.info("未配置 PLATFORM_CALLBACK_URL，回调已本地留存（taskId=%s）", _task_ids(body))
            return True

        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(self.retries + 1):
                try:
                    response = await client.post(self.url, json=body, headers=headers)
                    if response.status_code == 200:
                        try:
                            data = response.json()
                        except ValueError:
                            data = {}
                        if data.get("code", 200) == 200:
                            await self.store.add_callback(body, "sent")
                            return True
                        logger.warning("回调返回业务失败: %s", data)
                    else:
                        logger.warning("回调 HTTP %s: %s", response.status_code, response.text[:200])
                except Exception as exc:  # noqa: BLE001 - retry on any transport error
                    logger.warning("回调请求异常（第 %s 次）: %s", attempt + 1, exc)

                if attempt < self.retries:
                    delay = self.backoff[min(attempt, len(self.backoff) - 1)]
                    await asyncio.sleep(delay)

        await self.store.add_callback(body, "failed")
        logger.error("回调最终失败，taskId=%s", _task_ids(body))
        return False


def _task_ids(body: dict) -> str:
    return ",".join(item.get("taskId", "?") for item in body.get("results", []))
