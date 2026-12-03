#!/usr/bin/env python3
"""一键启动草莓果实识别算法服务（FastAPI）与前端驾驶舱（Vite）。

用法：
    python setup.py                 # 启动后端 + 前端
    python setup.py --install       # 缺少依赖时自动安装后再启动
    python setup.py --backend-only  # 只启动后端（或 --frontend-only）

默认后端 127.0.0.1:8000，前端 127.0.0.1:5173；前端通过 Vite 代理访问后端。
按 Ctrl+C 会同时停止两个进程。
"""

from __future__ import annotations

import argparse
import atexit
import importlib.util
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
WEBTASK_DIR = PROJECT_ROOT / "webtask"
FRONTEND_DIR = PROJECT_ROOT / "strawberry-ai-dashboard"

PYTHON_MODULES = (
    ("fastapi", "fastapi"),
    ("uvicorn", "uvicorn"),
    ("httpx", "httpx"),
    ("multipart", "python-multipart"),
    ("lap", "lap"),
    ("ultralytics", "ultralytics"),
)

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class SetupError(RuntimeError):
    """启动过程中可直接展示给用户的错误。"""


def _log(message: str) -> None:
    print(f"[setup] {message}", flush=True)


def _ensure_utf8_console() -> None:
    """避免中文在 Windows 默认代码页下变成乱码。"""
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.kernel32.SetConsoleOutputCP(65001)
    except (AttributeError, OSError):
        pass
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


_CTRL_HANDLER_REF: list[object] = []
_JOB_HANDLE: object | None = None
_STOP_REQUESTED = threading.Event()


def _check_stop() -> None:
    """控制台信号由独立线程处理，主线程需据此退出各轮询循环。"""
    if _STOP_REQUESTED.is_set():
        raise KeyboardInterrupt


def _install_ctrl_handlers(on_signal) -> None:
    """确保 Ctrl+C / Ctrl+Break / 关闭窗口 / SIGTERM 都能触发清理回调。"""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            prototype = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)

            def _handle(_event: int) -> int:
                _STOP_REQUESTED.set()
                try:
                    on_signal()
                finally:
                    os._exit(0)

            # 必须保留引用，否则回调被回收后会被 GC 释放导致进程崩溃
            _CTRL_HANDLER_REF.append(prototype(_handle))
            kernel32 = ctypes.windll.kernel32
            if not kernel32.SetConsoleCtrlHandler(_CTRL_HANDLER_REF[-1], True):
                raise OSError("SetConsoleCtrlHandler 注册失败")
        except (AttributeError, OSError, ImportError):
            pass
        return

    def _raise_interrupt(_signum, _frame):
        _STOP_REQUESTED.set()
        raise KeyboardInterrupt

    for name in ("SIGTERM", "SIGHUP"):
        sig = getattr(signal, name, None)
        if sig is not None:
            try:
                signal.signal(sig, _raise_interrupt)
            except (OSError, ValueError):
                pass


def _install_kill_on_close_job() -> None:
    """Windows 上把本进程与子进程放入一个 job，父进程消失时子进程被系统回收。"""
    global _JOB_HANDLE
    if os.name != "nt" or _JOB_HANDLE is not None:
        return
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        class _BasicLimits(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_longlong),
                ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class _IOCounters(ctypes.Structure):
            _fields_ = [(name, ctypes.c_ulonglong) for name in (
                "ReadOperationCount",
                "WriteOperationCount",
                "OtherOperationCount",
                "ReadTransferCount",
                "WriteTransferCount",
                "OtherTransferCount",
            )]

        class _ExtendedLimits(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", _BasicLimits),
                ("IoInfo", _IOCounters),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return
        info = _ExtendedLimits()
        info.BasicLimitInformation.LimitFlags = 0x2000  # KILL_ON_JOB_CLOSE
        ok = kernel32.SetInformationJobObject(
            job, 9, ctypes.byref(info), ctypes.sizeof(info)  # ExtendedLimitInformation
        )
        if ok and kernel32.AssignProcessToJobObject(job, kernel32.GetCurrentProcess()):
            _JOB_HANDLE = job
        else:
            kernel32.CloseHandle(job)
    except (AttributeError, OSError, ImportError):
        pass


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="一次性启动 yolo_strawberry_d110 的后端与前端",
    )
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1）")
    parser.add_argument("--backend-port", type=int, default=8000, help="后端端口（默认 8000）")
    parser.add_argument("--frontend-port", type=int, default=5173, help="前端端口（默认 5173）")
    parser.add_argument("--backend-only", action="store_true", help="只启动后端")
    parser.add_argument("--frontend-only", action="store_true", help="只启动前端")
    parser.add_argument("--install", action="store_true", help="缺少 Python 依赖时自动 pip 安装")
    parser.add_argument("--no-install", action="store_true", help="不自动执行 npm install")
    parser.add_argument(
        "--api-url",
        default=None,
        help="前端代理的后端地址（默认由 --host/--backend-port 推导）",
    )
    parser.add_argument("--backend-timeout", type=float, default=180.0, help="等待后端就绪的秒数")
    parser.add_argument("--frontend-timeout", type=float, default=90.0, help="等待前端就绪的秒数")
    args = parser.parse_args(argv)
    if args.backend_only and args.frontend_only:
        parser.error("--backend-only 与 --frontend-only 不能同时使用")
    return args


def _probe_host(host: str) -> str:
    return "127.0.0.1" if host in {"0.0.0.0", "::"} else host


def _port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def _http_json(url: str, timeout: float = 2.0) -> dict | None:
    try:
        with _OPENER.open(url, timeout=timeout) as response:
            raw = response.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError):
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _missing_python_modules() -> list[str]:
    missing: list[str] = []
    for module, package in PYTHON_MODULES:
        try:
            found = importlib.util.find_spec(module) is not None
        except (ImportError, ValueError):
            found = False
        if not found:
            missing.append(package)
    return missing


def _npm_command() -> str:
    names = ("npm.cmd", "npm.exe", "npm") if os.name == "nt" else ("npm",)
    for name in names:
        path = shutil.which(name)
        if path:
            return path
    raise SetupError("未找到 npm，请先安装 Node.js 20.19+ 或 22.12+ 并加入 PATH")


def _install_python_deps() -> None:
    req_files = [WEBTASK_DIR / "requirements.txt", PROJECT_ROOT / "requirements.txt"]
    existing = [str(path) for path in req_files if path.is_file()]
    if not existing:
        raise SetupError("未找到 requirements.txt")
    _log("正在安装 Python 依赖（torch 可能较大，请耐心等待）...")
    cmd = [sys.executable, "-m", "pip", "install", *sum((["-r", path] for path in existing), [])]
    subprocess.run(cmd, cwd=str(PROJECT_ROOT), check=False)


def _prepare_backend(args: argparse.Namespace) -> None:
    missing = _missing_python_modules()
    if missing:
        if not args.install:
            raise SetupError(
                "缺少 Python 依赖: "
                + ", ".join(missing)
                + "\n请执行 `pip install -r webtask/requirements.txt -r requirements.txt`，"
                "或使用 `python setup.py --install`"
            )
        _install_python_deps()
        missing = _missing_python_modules()
        if missing:
            raise SetupError("依赖安装后仍缺少: " + ", ".join(missing))


def _prepare_frontend(args: argparse.Namespace) -> None:
    if not FRONTEND_DIR.is_dir():
        raise SetupError(f"未找到前端目录: {FRONTEND_DIR}")
    npm = _npm_command()
    if (FRONTEND_DIR / "node_modules").is_dir():
        return
    if args.no_install:
        raise SetupError("前端依赖未安装，请先在 strawberry-ai-dashboard 执行 `npm install`")
    _log("未检测到 node_modules，正在执行 npm install ...")
    result = subprocess.run([npm, "install"], cwd=str(FRONTEND_DIR), check=False)
    if result.returncode != 0:
        raise SetupError("npm install 失败，请检查网络或 Node.js 版本")


def _wait_for_external_backend(url: str, timeout: float) -> dict:
    """端口已被占用时，短暂等待其就绪；确认是本项目后端则复用。"""
    deadline = time.monotonic() + min(timeout, 15.0)
    while True:
        _check_stop()
        health = _http_json(url)
        if health and health.get("status") == "ok":
            return health
        if time.monotonic() >= deadline:
            raise SetupError(
                "该端口已被其他程序占用（不是本项目的后端），"
                "请关闭占用进程或使用 --backend-port 指定其他端口"
            )
        time.sleep(1.0)


def _wait_for_backend(proc: subprocess.Popen[str], url: str, timeout: float) -> dict:
    deadline = time.monotonic() + timeout
    print("[setup] 等待后端加载模型", end="", flush=True)
    while True:
        _check_stop()
        if proc.poll() is not None:
            print()
            raise SetupError(
                f"后端进程已退出（exit code {_exit_code(proc.returncode)}），请查看上方日志"
            )
        health = _http_json(url)
        if health and health.get("status") == "ok":
            print(" 就绪")
            return health
        if time.monotonic() >= deadline:
            print()
            raise SetupError(f"等待后端超时（{timeout:.0f}s），请查看上方日志")
        print(".", end="", flush=True)
        time.sleep(1.0)


def _wait_for_frontend(proc: subprocess.Popen[str], host: str, port: int, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    print("[setup] 等待 Vite 启动", end="", flush=True)
    while True:
        _check_stop()
        if proc.poll() is not None:
            print()
            raise SetupError(
                f"前端进程已退出（exit code {_exit_code(proc.returncode)}），请查看上方日志"
            )
        if _port_open(host, port):
            print(" 就绪")
            return
        if time.monotonic() >= deadline:
            print()
            raise SetupError(f"等待前端超时（{timeout:.0f}s），请查看上方日志")
        print(".", end="", flush=True)
        time.sleep(0.5)


class Launcher:
    """启动并托管多个子进程，负责输出前缀与整棵进程树的停止。"""

    def __init__(self) -> None:
        self._procs: list[tuple[str, subprocess.Popen[str]]] = []
        self._threads: list[threading.Thread] = []
        self._lock = threading.Lock()
        self._done = threading.Event()

    def spawn(self, name: str, cmd: list[str], cwd: Path, extra_env: dict[str, str] | None = None) -> subprocess.Popen[str]:
        env = os.environ.copy()
        if extra_env:
            env.update(extra_env)
        kwargs: dict = {
            "cwd": str(cwd),
            "env": env,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            "bufsize": 1,
            "encoding": "utf-8",
            "errors": "replace",
        }
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            kwargs["start_new_session"] = True
        proc = subprocess.Popen(cmd, **kwargs)
        self._procs.append((name, proc))
        thread = threading.Thread(target=self._pump, args=(name, proc), daemon=True)
        thread.start()
        self._threads.append(thread)
        return proc

    @staticmethod
    def _pump(name: str, proc: subprocess.Popen[str]) -> None:
        prefix = f"[{name}] "
        assert proc.stdout is not None
        try:
            for line in iter(proc.stdout.readline, ""):
                print(prefix + line.rstrip(), flush=True)
        except (ValueError, OSError):
            pass
        finally:
            try:
                proc.stdout.close()
            except OSError:
                pass

    def has_children(self) -> bool:
        return bool(self._procs)

    def wait(self) -> tuple[str, int]:
        while True:
            _check_stop()
            for name, proc in self._procs:
                code = proc.poll()
                if code is not None:
                    return name, code
            time.sleep(0.5)

    @staticmethod
    def _terminate(proc: subprocess.Popen[str]) -> None:
        if proc.poll() is not None:
            return
        try:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                    capture_output=True,
                    check=False,
                )
            else:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except (OSError, ProcessLookupError):
            proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()

    def shutdown(self) -> None:
        # 控制台信号在独立线程触发，主线程也会在 finally 中调用：只有一方真正清理，
        # 另一方等待其完成，避免提前返回留下存活进程。
        if self._done.is_set() or not self._lock.acquire(blocking=False):
            self._done.wait(timeout=20)
            return
        try:
            if self._procs:
                _log("正在停止服务 ...")
            for name, proc in reversed(self._procs):
                if proc.poll() is not None:
                    continue
                _log(f"停止 {name} (pid {proc.pid})")
                self._terminate(proc)
            for thread in self._threads:
                thread.join(timeout=2)
            self._procs.clear()
        finally:
            self._done.set()
            self._lock.release()


def _exit_code(code: int) -> int:
    # Windows 对被杀进程可能回传 32 位无符号值（如 4294967295），还原为 -1。
    return code - (1 << 32) if code >= (1 << 31) else code


def _banner(host: str, backend_port: int, frontend_port: int, backend_on: bool, frontend_on: bool, health: dict | None) -> None:
    probe = _probe_host(host)
    print()
    print("=" * 62)
    if backend_on:
        print(f" 后端 API      : http://{probe}:{backend_port}/docs")
        print(f" 健康检查      : http://{probe}:{backend_port}/healthz")
        if health:
            print(f" 模型 / 设备   : {health.get('modelVersion')} / {health.get('device')}")
    if frontend_on:
        print(f" 前端驾驶舱    : http://{probe}:{frontend_port}/")
    print(" 按 Ctrl+C 停止全部服务")
    print("=" * 62)
    print()


def _main(argv: list[str] | None = None) -> int:
    _ensure_utf8_console()
    args = _parse_args(argv)
    probe = _probe_host(args.host)
    backend_url = f"http://{probe}:{args.backend_port}"
    api_url = args.api_url or backend_url
    launcher = Launcher()
    atexit.register(launcher.shutdown)
    _install_kill_on_close_job()
    _install_ctrl_handlers(launcher.shutdown)
    health: dict | None = None
    backend_on = not args.frontend_only
    frontend_on = not args.backend_only

    try:
        if backend_on:
            _prepare_backend(args)
            if _port_open(probe, args.backend_port):
                _log(f"端口 {args.backend_port} 已被占用，检查是否为本项目后端 ...")
                health = _wait_for_external_backend(
                    f"{backend_url}/healthz", args.backend_timeout
                )
                _log(f"检测到后端已在 {backend_url} 运行，直接复用")
            else:
                _log("启动后端: uvicorn webtask.app.main:app")
                proc = launcher.spawn(
                    "backend",
                    [
                        sys.executable,
                        "-m",
                        "uvicorn",
                        "webtask.app.main:app",
                        "--host",
                        args.host,
                        "--port",
                        str(args.backend_port),
                    ],
                    PROJECT_ROOT,
                    {"PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"},
                )
                health = _wait_for_backend(proc, f"{backend_url}/healthz", args.backend_timeout)

        if frontend_on:
            _prepare_frontend(args)
            if _port_open(probe, args.frontend_port):
                raise SetupError(
                    f"端口 {args.frontend_port} 已被占用，请先关闭占用的进程或使用 --frontend-port"
                )
            npm = _npm_command()
            _log(f"启动前端: npm run dev（代理 {api_url}）")
            proc = launcher.spawn(
                "frontend",
                [
                    npm,
                    "run",
                    "dev",
                    "--",
                    "--host",
                    args.host,
                    "--port",
                    str(args.frontend_port),
                    "--strictPort",
                ],
                FRONTEND_DIR,
                {"STRAWBERRY_API_URL": api_url},
            )
            _wait_for_frontend(proc, probe, args.frontend_port, args.frontend_timeout)

        _banner(args.host, args.backend_port, args.frontend_port, backend_on, frontend_on, health)

        if not launcher.has_children():
            _log("没有需要托管的新进程，退出")
            return 0

        try:
            name, code = launcher.wait()
        except KeyboardInterrupt:
            print()
            _log("收到 Ctrl+C，正在停止服务 ...")
            return 0
        if _exit_code(code) != 0:
            print()
            _log(f"{name} 异常退出（exit code {_exit_code(code)}），正在停止其余服务")
            return 1
        _log(f"{name} 已退出，正在停止其余服务")
        return 0
    except KeyboardInterrupt:
        print()
        _log("收到 Ctrl+C，正在停止服务 ...")
        return 0
    except SetupError as exc:
        print()
        print(f"[setup] 错误: {exc}", file=sys.stderr, flush=True)
        return 1
    finally:
        launcher.shutdown()


if __name__ == "__main__":
    raise SystemExit(_main())
