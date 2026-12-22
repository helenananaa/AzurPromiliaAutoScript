"""A TUI can attach to the same loopback service as a browser without loading FastAPI."""

from __future__ import annotations

import json
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException

from .files import ConsoleError, check


class Client:
    def __init__(self, port: int, *, shared=False):
        check(1 <= port <= 65535, "控制台端口无效")
        self.port = port
        self.prefix = "/apas" if shared else ""
        self.session = ""

    def request(self, path: str, command=None):
        connection = HTTPConnection("127.0.0.1", self.port, timeout=25 if command else 4)
        try:
            headers = {"X-Console-Client": "1"}
            if command:
                headers.update({"Content-Type": "application/json", "X-Console-Session": self.session})
            connection.request(
                "POST" if command else "GET",
                self.prefix + "/api/" + path,
                json.dumps(command) if command else None,
                headers,
            )
            response = connection.getresponse()
            data = json.loads(response.read(4 << 20))
        except (OSError, HTTPException, ValueError):
            raise ConsoleError(f"无法访问本机控制台端口 {self.port}，请检查服务") from None
        finally:
            connection.close()
        check(isinstance(data, dict), "控制台响应无效")
        check(response.status == 200, data.get("message", "服务拒绝请求，请重新连接"))
        return data

    def connect(self):
        info = self.request("bootstrap")
        check(info.get("version") == 1 and info.get("session"), "控制台协议版本不兼容")
        self.session = info["session"]
        self.labels = info["labels"]
        return self

    def state(self, index, after=-1):
        packet = self.request(f"state/{index}?after={after}")
        view = packet["view"]
        check(0 <= index < len(self.labels) and view["id"] == index
              and view["name"] == self.labels[index], "实例已变化，请重新连接")
        return packet

    def document(self, index):
        result = self.request(f"settings/{index}")
        check(result["name"] == self.labels[index], "实例已变化，请重新连接")
        return PublicSettings(
            result["name"], result["revision"], result["note"], result["writable"], result["panels"]
        )

    def save(self, index, revision, changes):
        return self.request(
            f"settings/{index}",
            {"action": "save", "confirmed": True, "revision": revision, "changes": changes},
        )


@dataclass
class PublicSettings:
    name: str
    revision: str
    note: str
    writable: bool
    rows: list[dict]

    def panels(self):
        return [(p["name"], p["title"]) for p in self.rows]

    def groups(self, task):
        return next(p["groups"] for p in self.rows if p["name"] == task)
