"""Проверить LaTeX локальным сервером LTeX+ по протоколу LSP через stdin/stdout."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def send(server, **message):
    body = json.dumps({"jsonrpc": "2.0", **message}, ensure_ascii=False).encode()
    server.stdin.write(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
    server.stdin.flush()


def receive(server):
    length = None
    while line := server.stdout.readline():
        if line.startswith(b"Content-Length:"):
            length = int(line.split(b":")[1])
        if not line.strip() and length:
            return json.loads(server.stdout.read(length))
    raise RuntimeError("Сервер LTeX+ завершился без ответа.")


def wait_for(server, config, *, response=None, document=None):
    # Сервер может запросить настройки каждого файла или прислать диагностику
    # уже закрытой главы, пока мы ждём ответ для текущей.
    while True:
        message = receive(server)
        method = message.get("method")
        params = message.get("params", {})
        if method == "workspace/configuration":
            result = []
            for item in params["items"]:
                section = config
                for part in filter(None, item.get("section", "").split(".")):
                    section = section.get(part, {})
                result.append(section)
            send(server, id=message["id"], result=result)
        elif method == "textDocument/publishDiagnostics" and params["uri"] == document:
            return params["diagnostics"]
        elif method is None and message["id"] == response:
            if "error" in message:
                raise RuntimeError(message["error"]["message"])
            return message["result"]
        elif method and "id" in message:
            send(server, id=message["id"], error={"code": -32601, "message": method})


def check(server, config):
    send(server, method="initialize", id=1, params={
        "processId": os.getpid(), "rootUri": Path.cwd().as_uri(), "capabilities": {},
        "initializationOptions": {"settings": config},
    })
    wait_for(server, config, response=1)
    send(server, method="initialized", params={})
    send(server, method="workspace/didChangeConfiguration", params={"settings": config})
    problems = 0
    for path in [Path("thesis.tex"), *sorted(Path("chapters").glob("*.tex"))]:
        uri = path.resolve().as_uri()
        send(server, method="textDocument/didOpen", params={"textDocument": {
            "uri": uri, "version": 1, "languageId": "latex", "text": path.read_text(encoding="utf-8"),
        }})
        for issue in wait_for(server, config, document=uri):
            start = issue["range"]["start"]
            print(f"{path.as_posix()}:{start['line'] + 1}:{start['character'] + 1}: "
                  f"{issue['message']} [{issue['code']}]")
            problems += 1
        send(server, method="textDocument/didClose", params={"textDocument": {"uri": uri}})
    send(server, method="shutdown", params=None, id=2)
    wait_for(server, config, response=2)
    send(server, method="exit", params=None)
    return problems


def main():
    executable = shutil.which("ltex-ls-plus")
    if not executable:
        sys.exit("Не найден ltex-ls-plus в PATH.")
    config = json.loads(Path("ltex.json").read_text(encoding="utf-8"))
    log_path = Path("build/ltex.log")
    with log_path.open("wb") as log, subprocess.Popen(
        [executable], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log
    ) as server:
        try:
            problems = check(server, config)
            return server.wait(timeout=15) or int(bool(problems))
        except (RuntimeError, BrokenPipeError) as exc:
            lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
            sys.exit(f"{exc}\n" + "\n".join(line[:300] for line in lines[-8:]))
        finally:
            if server.poll() is None:
                server.kill()


if __name__ == "__main__":
    sys.exit(main())
