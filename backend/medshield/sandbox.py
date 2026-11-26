"""Hostile-input processing outside the API process.

Parsers (PDF, images, OCR, spreadsheets) run in a separate worker process:

* memory capped with RLIMIT_AS and file size with RLIMIT_FSIZE,
* every job bounded by a wall-clock timeout (the worker is killed and
  replaced on timeout, so a decompression bomb cannot wedge the service),
* on Linux, the worker drops into a fresh *network namespace* when the
  kernel allows unprivileged user namespaces: no network egress at all.

The worker receives bytes and returns results; it has no database handle and
no key material.
"""

from __future__ import annotations

import concurrent.futures as cf
import logging
import multiprocessing as mp
import os
import threading
from typing import Any, Callable

from .config import settings

log = logging.getLogger(__name__)

_status = {"mode": "in-process", "network_isolated": False, "memory_limit_mb": None}
_pool: cf.ProcessPoolExecutor | None = None
_lock = threading.Lock()
MEMORY_LIMIT = 4 * 1024**3
_windows_job = None


def _limit_windows_worker_memory() -> None:
    """Enforce the worker memory limit using a Windows job object."""
    import ctypes
    from ctypes import wintypes

    class BasicLimits(ctypes.Structure):
        _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64),
                    ("flags", wintypes.DWORD), ("minimum_working_set", ctypes.c_size_t),
                    ("maximum_working_set", ctypes.c_size_t), ("active_processes", wintypes.DWORD),
                    ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD), ("scheduling", wintypes.DWORD)]

    class IoCounters(ctypes.Structure):
        _fields_ = [(name, ctypes.c_uint64) for name in
                    ("read_ops", "write_ops", "other_ops", "read_bytes", "write_bytes", "other_bytes")]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [("basic", BasicLimits), ("io", IoCounters), ("process_memory", ctypes.c_size_t),
                    ("job_memory", ctypes.c_size_t), ("peak_process_memory", ctypes.c_size_t),
                    ("peak_job_memory", ctypes.c_size_t)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.SetInformationJobObject.restype = wintypes.BOOL
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.AssignProcessToJobObject.restype = wintypes.BOOL
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise RuntimeError("Unable to create the OCR worker memory limit")
    limits = ExtendedLimits()
    # Terminate subprocesses such as Tesseract when a timed-out worker exits.
    limits.basic.flags = 0x100 | 0x2000  # PROCESS_MEMORY | KILL_ON_JOB_CLOSE
    limits.process_memory = MEMORY_LIMIT
    if not kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)) or not kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess()):
        kernel.CloseHandle(job)
        raise RuntimeError("Unable to enforce the OCR worker memory limit")
    global _windows_job
    _windows_job = job  # retain the job handle for the lifetime of this process


def _init_worker(status_q) -> None:  # runs inside the worker process
    isolated = False
    # Native thread pools (OpenMP / OpenBLAS / OpenCV) reserve large virtual address
    # ranges per thread; pin them to one thread so the address-space cap is meaningful.
    for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_THREAD_LIMIT"):
        os.environ[k] = "1"
    os.environ["MALLOC_ARENA_MAX"] = "2"
    if os.name == "nt" and settings().trocr_model_dir:
        _limit_windows_worker_memory()
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT, MEMORY_LIMIT))
        resource.setrlimit(resource.RLIMIT_FSIZE, (256 * 1024**2, 256 * 1024**2))
        if hasattr(resource, "RLIMIT_CPU"):
            resource.setrlimit(resource.RLIMIT_CPU, (settings().job_timeout_s + 10, settings().job_timeout_s + 15))
    except Exception:
        pass
    try:
        if hasattr(os, "unshare"):
            os.unshare(os.CLONE_NEWUSER | os.CLONE_NEWNET)
            isolated = True
    except Exception:
        isolated = False

    # Enforce network denial in Python runtime if unshare was unavailable
    try:
        import socket
        def _no_network(*args, **kwargs):
            raise PermissionError("Network egress denied in worker sandbox")
        socket.socket.connect = _no_network
        socket.create_connection = _no_network
    except Exception:
        pass

    os.environ["MEDSHIELD_WORKER"] = "1"
    # Scrub application secrets from worker process environment
    for secret_key in (
        "MEDSHIELD_MASTER_KEY",
        "MEDSHIELD_DB_PASSWORD",
        "GOOGLE_APPLICATION_CREDENTIALS",
        "FIREBASE_PROJECT_ID",
        "MEDSHIELD_DATABASE_URL",
        "JWT_SECRET",
        "VAULT_TOKEN",
        "VAULT_ADDR",
    ):
        os.environ.pop(secret_key, None)
    try:
        status_q.put(isolated)
    except Exception:
        pass
    # warm the engine once per worker
    from .pipeline import default_engine

    default_engine().analyze_text("warm up")


def _get_pool() -> cf.ProcessPoolExecutor:
    global _pool
    with _lock:
        if _pool is None:
            ctx = mp.get_context("spawn")
            q = ctx.Queue()
            _pool = cf.ProcessPoolExecutor(max_workers=1, mp_context=ctx, initializer=_init_worker, initargs=(q,))
            _pool.submit(int, 0).result(timeout=180)
            try:
                _status["network_isolated"] = bool(q.get(timeout=5))
            except Exception:
                _status["network_isolated"] = False
            _status["mode"] = "worker-process"
            _status["memory_limit_mb"] = MEMORY_LIMIT // 1024**2
        return _pool


def _reset_pool() -> None:
    global _pool
    with _lock:
        if _pool is not None:
            for p in list(getattr(_pool, "_processes", {}).values()):
                try:
                    p.kill()
                except Exception:
                    pass
            _pool.shutdown(wait=False, cancel_futures=True)
        _pool = None


def shutdown() -> None:
    """Release worker processes when the API shuts down."""
    _reset_pool()


class SandboxTimeout(RuntimeError):
    pass


def run(fn: Callable[..., Any], *args: Any) -> Any:
    if not settings().sandbox:
        return fn(*args)
    pool = _get_pool()
    fut = pool.submit(fn, *args)
    try:
        return fut.result(timeout=settings().job_timeout_s)
    except cf.TimeoutError as exc:
        _reset_pool()
        raise SandboxTimeout(f"processing exceeded {settings().job_timeout_s}s and the worker was terminated") from exc
    except cf.process.BrokenProcessPool as exc:
        _reset_pool()
        raise SandboxTimeout("worker crashed (resource limit or malformed input)") from exc


def warm() -> None:
    """Start the worker at boot so the first upload is fast and status is accurate."""
    if settings().sandbox:
        try:
            _get_pool()
        except Exception:  # pragma: no cover
            log.exception("sandbox warm-up failed")


def status() -> dict:
    return dict(_status)
