"""Exclusive ownership of a single MuMu session, shared by both launch paths."""

import re
from contextlib import ExitStack, contextmanager

from autoscript.files import atomic_json, check, fingerprint, lease, read_json


def _read(path):
    # Preserve the old on-disk envelope and lock keys. Older APAS versions must
    # also refuse to start over a live or interrupted session created here.
    data, _ = read_json(path, "设备会话记录", limit=2 << 20)
    key = path.stem.removeprefix("node-")
    checksum = data.pop("checksum", None)
    check(checksum == fingerprint(data)
          and data.get("schema") == "alas-headless.node-state/v1"
          and data.get("node") == key, "设备会话记录损坏或版本不匹配")
    claims = data.get("claims")
    records = data.get("records")
    identities = data.get("identities")
    check(isinstance(claims, list) and all(isinstance(c, str) and re.fullmatch("[0-9a-f]{64}", c)
                                           for c in claims)
          and isinstance(records, dict) and set(records) == {key}
          and isinstance(identities, dict) and set(identities) == {key}, "设备会话归属记录不完整")
    record = records[key]
    check(isinstance(record, dict), "设备会话记录无效")
    token = record.get("token")
    phase = record.get("phase")
    check(isinstance(token, str) and (
        (phase in ("starting", "busy", "idle", "draining", "blocked") and re.fullmatch("[0-9a-f]{32}", token))
        or (phase in ("paused", "failed", "queued", "sleeping") and not token)
    ), "设备会话标识与状态不匹配")
    return token, identities[key], set(claims)


class SessionGuard:
    """Persist a token before launch. Never adopt a previous worker."""

    def __init__(self, driver):
        self.key = driver.instance.key
        self.path = driver.directory / f"node-{self.key}.json"
        resources = {*driver.resources, "account:apas/" + self.key.lower()}
        self.identity = fingerprint(sorted(resources) + ["apas", driver.binding])
        self.claims = {fingerprint(r) for r in resources}
        self.locks = self.claims | {fingerprint("node:" + self.key.lower())}
        self.token = ""
        self._owned = False

    @contextmanager
    def own(self):
        directory = self.path.parent
        directory.mkdir(parents=True, exist_ok=True)
        with ExitStack() as stack:
            for name in sorted(self.locks):
                stack.enter_context(lease(directory / (name + ".lock")))
            self.token = ""
            for path in directory.glob("node-*.json"):
                token, identity, claims = _read(path)
                if path == self.path:
                    check(not token or (identity == self.identity and claims == self.claims),
                          "设备身份发生变化，请先核对原会话")
                    self.token = token
                else:
                    check(not token or not claims.intersection(self.claims),
                          "其他未释放的会话仍在使用此设备或端口")
            self._owned = True
            try:
                yield self
            finally:
                self._owned = False

    def _save(self, token):
        check(self._owned, "未持有设备归属锁")
        data = {
            "schema": "alas-headless.node-state/v1",
            "node": self.key,
            "identities": {self.key: self.identity},
            "claims": sorted(self.claims),
            "records": {self.key: {"phase": "starting" if token else "paused", "token": token}},
        }
        atomic_json(self.path, dict(data, checksum=fingerprint(data)))
        self.token = token

    def reserve(self, token):
        check(not self.token and re.fullmatch("[0-9a-f]{32}", token), "无法登记设备会话")
        self._save(token)

    def clear(self, token):
        check(token and self.token == token and _read(self.path) == (token, self.identity, self.claims),
              "设备会话记录已变化，保留现场")
        self._save("")

    def reconcile(self, driver):
        check(self.token, "没有待核对的会话")
        check(driver.prove_stopped(self.token) is True, "未确认实例已停止，保留原会话")
        self.clear(self.token)
