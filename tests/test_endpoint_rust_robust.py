"""The Rust endpoint keeps serving through resource errors, and releases fixed answers on time."""
import asyncio
import json
import os
import resource
import shutil
import socket
import statistics
import subprocess
import time

import pytest

from conftest import ROOT, TINY, TINY_X
from pge.protocol import Wire, frame, read_frame
from test_endpoint_rust import ezkl, free_port, rust_bin  # noqa: F401
from test_service import FakeProver
from prover.server import Server


async def start(binary, bundle, work, extra=(), nofile=None, log=None):
    work.mkdir()
    for name, source in (("settings.json", bundle.settings), ("vk.key", bundle.vk), ("kzg.srs", bundle.srs)):
        shutil.copy(source, work / name)
    server = Server(FakeProver(bundle.spec))
    upstream = await asyncio.start_server(server.handle, "127.0.0.1", 0)
    port, logpath = free_port(), work / "endpoint.log"
    args = [str(binary), "--listen", f"127.0.0.1:{port}", "--server", f"127.0.0.1:{upstream.sockets[0].getsockname()[1]}",
            "--bundle", str(work), "--pins", str(ROOT / "device/tiny.sha256"), "--domain", str(TINY / "domain.json"),
            "--proof-bytes", "3072", "--log", str(log or logpath), *extra]
    limit = (lambda: resource.setrlimit(resource.RLIMIT_NOFILE, (nofile, nofile))) if nofile else None
    proc = await asyncio.create_subprocess_exec(*args, stderr=asyncio.subprocess.PIPE, preexec_fn=limit)
    for _ in range(100):
        try:
            _, w = await asyncio.open_connection("127.0.0.1", port)
            w.close()
            break
        except OSError:
            await asyncio.sleep(0.05)
    await asyncio.sleep(0.3)
    return proc, port, logpath, upstream, server


async def stop(proc, upstream, server):
    if proc.returncode is None:
        proc.kill()
        await proc.wait()
    upstream.close()
    await upstream.wait_closed()
    server.pool.shutdown(wait=True)


async def log_records(logpath, done, timeout=10):
    """The endpoint's log records once done(records) holds, reading only complete lines.

    Getting a reply doesn't mean its log record has been written yet."""
    end = time.monotonic() + timeout
    while True:
        text = logpath.read_text() if logpath.exists() else ""
        records = [json.loads(line) for line in text.split("\n")[:-1] if line]
        if done(records) or time.monotonic() > end:
            return records
        await asyncio.sleep(0.05)


async def log_words(logpath, done, timeout=10):
    records = await log_records(logpath, lambda r: done([x["result"] for x in r]), timeout)
    return [x["result"] for x in records]


async def ask(port, wire, cid=1, timeout=10):
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    sent = time.monotonic()
    writer.write(frame(wire.encode_request(cid, [TINY_X])))
    await writer.drain()
    reply = wire.parse_reply(await asyncio.wait_for(read_frame(reader, 65536), timeout))
    took = time.monotonic() - sent
    writer.close()
    return reply, took


def test_running_out_of_descriptors_does_not_stop_the_endpoint(rust_bin, tiny_bundle, tmp_path):  # noqa: F811
    async def go():
        proc, port, logpath, upstream, server = await start(rust_bin, tiny_bundle, tmp_path / "rs", nofile=24)
        wire, held = Wire.for_spec(tiny_bundle.spec), []
        try:
            # More connections than the endpoint has descriptors for: accept() starts failing.
            for _ in range(40):
                try:
                    held.append((await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port), 2))[1])
                except (OSError, asyncio.TimeoutError):
                    break
            await asyncio.sleep(0.5)
            assert proc.returncode is None, "endpoint exited when accept() failed"
            for w in held:
                w.close()
            await asyncio.sleep(1.5)
            reply, _ = await ask(port, wire)
            assert reply["ok"] and proc.returncode is None
            words = await log_words(logpath, lambda w: "accept" in w)
            assert "accept_failed" in words
        finally:
            await stop(proc, upstream, server)
    asyncio.run(go())


def test_requests_on_open_connections_are_answered_while_descriptors_run_out(rust_bin, tiny_bundle, tmp_path):  # noqa: F811
    async def go():
        proc, port, logpath, upstream, server = await start(rust_bin, tiny_bundle, tmp_path / "rs", nofile=24)
        wire, held = Wire.for_spec(tiny_bundle.spec), []
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            for _ in range(40):
                try:
                    held.append((await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port), 2))[1])
                except (OSError, asyncio.TimeoutError):
                    break
            await log_words(logpath, lambda w: "accept_failed" in w)
            # Pressure stays on: the existing client still gets an answer, ok or not.
            writer.write(frame(wire.encode_request(1, [TINY_X])))
            await writer.drain()
            data = await asyncio.wait_for(read_frame(reader, 65536), 15)
            assert data is not None, "connection closed without a reply: the endpoint exited"
            assert wire.parse_reply(data)["id"] == 1
            assert proc.returncode is None, "endpoint exited under descriptor pressure"
        finally:
            for w in held:
                w.close()
            await stop(proc, upstream, server)
    asyncio.run(go())


def is_static(path):
    """True if an ELF file has no program interpreter (64-bit little-endian only)."""
    data = open(path, "rb").read()
    if data[:4] != b"\x7fELF":
        return False
    phoff = int.from_bytes(data[32:40], "little")
    size, count = int.from_bytes(data[54:56], "little"), int.from_bytes(data[56:58], "little")
    return all(int.from_bytes(data[phoff + i * size:phoff + i * size + 4], "little") != 3 for i in range(count))


@pytest.mark.skipif(not os.path.exists("/proc/self/status"), reason="reads /proc (Linux)")
def test_the_running_endpoint_is_confined(rust_bin, tiny_bundle, tmp_path):  # noqa: F811
    if not is_static(rust_bin):
        pytest.skip("only the static (device) build confines itself")

    async def go():
        proc, port, logpath, upstream, server = await start(rust_bin, tiny_bundle, tmp_path / "rs")
        try:
            assert proc.returncode is None
            status = dict(line.split(":", 1) for line in open(f"/proc/{proc.pid}/status") if ":" in line)
            assert status["NoNewPrivs"].strip() == "1" and status["Seccomp"].strip() == "2"
            # Each proof is still checked in a fresh child after the endpoint confined itself.
            wire = Wire.for_spec(tiny_bundle.spec)
            reply, _ = await ask(port, wire)
            assert reply["ok"]
        finally:
            await stop(proc, upstream, server)
    asyncio.run(go())


@pytest.mark.skipif(not hasattr(os, "sched_getaffinity") or len(os.sched_getaffinity(0)) < 2,
                    reason="needs Linux and two CPUs")
def test_release_cpu_keeps_one_cpu_for_the_event_loop(rust_bin, tiny_bundle, tmp_path):  # noqa: F811
    cpu = max(os.sched_getaffinity(0))

    async def go():
        proc, port, logpath, upstream, server = await start(rust_bin, tiny_bundle, tmp_path / "rs",
                                                            extra=("--release-cpu", str(cpu)))
        try:
            assert proc.returncode is None
            status = dict(line.split(":", 1) for line in open(f"/proc/{proc.pid}/status") if ":" in line)
            assert status["Cpus_allowed_list"].strip() == str(cpu)
            # The check thread moves to the other CPUs first; if it couldn't, the answer would fail.
            reply, _ = await ask(port, Wire.for_spec(tiny_bundle.spec))
            assert reply["ok"]
        finally:
            await stop(proc, upstream, server)
    asyncio.run(go())


@pytest.mark.skipif(not hasattr(os, "sched_getaffinity"), reason="needs Linux")
def test_release_cpu_must_leave_another_cpu(rust_bin, tiny_bundle, tmp_path):  # noqa: F811
    async def go():
        proc, port, logpath, upstream, server = await start(rust_bin, tiny_bundle, tmp_path / "rs",
                                                            extra=("--release-cpu", "1023"))
        try:
            assert await asyncio.wait_for(proc.wait(), 5) != 0
        finally:
            await stop(proc, upstream, server)
    asyncio.run(go())


@pytest.mark.skipif(not os.path.exists("/dev/full"), reason="needs /dev/full (Linux)")
def test_a_log_that_cannot_be_written_does_not_stop_answers(rust_bin, tiny_bundle, tmp_path):  # noqa: F811
    async def go():
        proc, port, _, upstream, server = await start(rust_bin, tiny_bundle, tmp_path / "rs", log="/dev/full")
        try:
            wire = Wire.for_spec(tiny_bundle.spec)
            for cid in (1, 2, 3):
                reply, _ = await ask(port, wire, cid)
                assert reply["ok"] and reply["id"] == cid
            assert proc.returncode is None
        finally:
            await stop(proc, upstream, server)
    asyncio.run(go())


def test_concurrent_clients_each_get_their_own_answer(rust_bin, tiny_bundle, tmp_path):  # noqa: F811
    async def go():
        proc, port, _, upstream, server = await start(rust_bin, tiny_bundle, tmp_path / "rs")
        try:
            wire = Wire.for_spec(tiny_bundle.spec)
            replies = await asyncio.gather(*(ask(port, wire, cid, timeout=30) for cid in range(1, 9)))
            assert [(r["id"], r["ok"]) for r, _ in replies] == [(cid, True) for cid in range(1, 9)]
        finally:
            await stop(proc, upstream, server)
    asyncio.run(go())


def cpu_seconds(pid):
    """CPU time used by a process so far, from ps ([[dd-]hh:]mm:ss[.ff], Linux and macOS)."""
    out = subprocess.run(["ps", "-o", "time=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    days, _, rest = out.rpartition("-")
    total = 0.0
    for part in rest.split(":"):
        total = total * 60 + float(part)
    return total + (int(days) * 86400 if days else 0)


def test_a_client_that_never_reads_does_not_spin_the_endpoint(rust_bin, tiny_bundle, tmp_path):  # noqa: F811
    async def go():
        extra = ["--idle", "1", "--deadline", "1"]
        proc, port, logpath, upstream, server = await start(rust_bin, tiny_bundle, tmp_path / "rs", extra)
        wire = Wire.for_spec(tiny_bundle.spec)
        sock = socket.socket()
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        sock.connect(("127.0.0.1", port))
        sock.setblocking(False)
        bad = frame(wire.encode_request(1, [[1e30, 0.0, 0.0, 0.0]]))
        try:
            # Requests the endpoint answers at once with bad_request; the replies are never read,
            # so the endpoint's output buffer for this client fills and it stops reading.
            cid, blocked_since = 1, None
            while cid < 40000:
                try:
                    sock.send(frame(wire.encode_request(cid, [[1e30, 0.0, 0.0, 0.0]])))
                    cid, blocked_since = cid + 1, None
                except BlockingIOError:
                    blocked_since = blocked_since or time.monotonic()
                    if time.monotonic() - blocked_since > 0.5:
                        break
                    await asyncio.sleep(0.01)
                except (BrokenPipeError, ConnectionResetError):
                    break
            assert cid > 2000 and len(bad) > 0
            await asyncio.sleep(1.5)  # past the idle time, inside the drain time
            before = cpu_seconds(proc.pid)
            await asyncio.sleep(3)
            used = cpu_seconds(proc.pid) - before
            assert proc.returncode is None
            assert used < 0.5, f"endpoint used {used:.2f} s of CPU in 3 s with an unread client"
            # The endpoint gives up on the client after the idle time plus the drain time.
            closed = False
            for _ in range(100):
                try:
                    sock.send(bad)
                except BlockingIOError:
                    pass
                except (BrokenPipeError, ConnectionResetError):
                    closed = True
                    break
                await asyncio.sleep(0.05)
            assert closed, "the endpoint never closed the client that stopped reading"
            reply, _ = await ask(port, wire)
            assert reply["ok"]
        finally:
            sock.close()
            await stop(proc, upstream, server)
    asyncio.run(go())


@pytest.mark.skipif(not os.environ.get("PGE_TIMING"), reason="timing check; set PGE_TIMING=1 on a quiet machine")
def test_fixed_release_with_spin_is_on_time(rust_bin, tiny_bundle, tmp_path):  # noqa: F811
    async def go():
        deadline = 0.5
        extra = ["--release", "fixed", "--deadline", str(deadline), "--spin-ms", "5"]
        proc, port, logpath, upstream, server = await start(rust_bin, tiny_bundle, tmp_path / "rs", extra)
        wire, late = Wire.for_spec(tiny_bundle.spec), []
        try:
            for cid in range(30):
                reply, took = await ask(port, wire, cid + 1)
                assert reply["ok"]
                late.append((took - deadline) * 1000)
        finally:
            await stop(proc, upstream, server)
        return sorted(late)
    late = asyncio.run(go())
    # Measured from the client, so admission comes after sending: never early means late >= 0.
    assert late[0] >= 0
    assert statistics.median(late) < 1.0 and late[int(0.9 * len(late))] < 1.5, late


@pytest.mark.skipif(not os.environ.get("PGE_TIMING"), reason="timing check; set PGE_TIMING=1 on a quiet machine")
def test_fixed_release_sends_silent_and_rejected_failures_alike(rust_bin, tiny_bundle, tmp_path):  # noqa: F811
    # K58, found by review on 23 Nov: a deadline used to be decided after the release time and sent
    # without the spin, so a silent server's `unavailable` left later than a rejected one.
    async def go():
        extra = ["--release", "fixed", "--deadline", "0.5", "--spin-ms", "5"]
        proc, port, logpath, upstream, server = await start(rust_bin, tiny_bundle, tmp_path / "rs", extra)
        wire = Wire.for_spec(tiny_bundle.spec)
        try:
            for cid in range(20):
                server.mode = "drop" if cid % 2 else "tamper_output"
                reply, _ = await ask(port, wire, cid + 1)
                assert not reply["ok"]
            done = lambda r: sum(x.get("result") in ("deadline", "reject") for x in r) >= 20  # noqa: E731
            records = await log_records(logpath, done)
        finally:
            await stop(proc, upstream, server)
        late = {}
        for r in records:
            if r.get("result") in ("deadline", "reject"):
                late.setdefault(r["result"], []).append((r["trace"]["sent"] - r["trace"]["target"]) / 1e6)
        return late
    late = asyncio.run(go())
    assert len(late["deadline"]) == len(late["reject"]) == 10
    # On the endpoint's own clock; before the fix deadlines were about a millisecond later.
    md, mr = statistics.median(late["deadline"]), statistics.median(late["reject"])
    assert md < 0.5 and mr < 0.5 and abs(md - mr) < 0.25, f"median lateness: deadline {md:.3f} ms, reject {mr:.3f} ms"
