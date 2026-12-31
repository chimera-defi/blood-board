#!/usr/bin/env python3
"""Power-cut test: can a post be acknowledged and then lost or torn?

Runs the server under strace while 16 clients post to a channel and to the bus, and records every
write, truncate, sync and reply. Then it rebuilds the database files as a power cut could leave them
at many points: everything synced is there, and each write since the last sync is kept, dropped or
torn at a 512-byte sector, at random. Each image is opened with stock SQLite (every tenth one is
recovered by the board first) and must pass integrity_check and hold, unchanged, every post whose
reply was sent before the cut. Clients repeat a post that failed, with the same key, until it is taken.

FAULT=eio:N   the Nth disk sync fails, and half of what it should have saved is gone for good.
FAULT=dead:N  as eio:N, and the server is killed as the sync fails, then started again.
FAULT=kill:N  the server is killed at its Nth disk sync, before it happens, and started again.
BETWEEN=1     runs `board backup` on the files after the kill, before the restart.
IGNORE_SYNCS=1 treats no write as synced: the test must then fail.

usage: board_powercut.py BOARD_BINARY [POSTS_PER_CLIENT=80] [CUTS=400] [SEED=1]     needs strace
"""
import http.client, json, os, pathlib, random, re, shutil, signal, socket, sqlite3, subprocess, sys, tempfile, threading, time

binary = os.path.abspath(sys.argv[1])
posts, cuts, seed = (int(sys.argv[i]) if len(sys.argv) > i else d for i, d in ((2, 80), (3, 400), (4, 1)))
fault, _, nth = os.environ.get("FAULT", "").partition(":")
rnd = random.Random(seed)
top = pathlib.Path(tempfile.mkdtemp(prefix="powercut-", dir="/dev/shm" if os.path.isdir("/dev/shm") else None))
data = top / "data"
sent, repeats = {}, []  # message id -> text; one entry per repeated request


def record():
    subprocess.run([binary, "init", "--data-dir", data], check=True, stdout=subprocess.DEVNULL)
    token = (data / "operator.token").read_text().strip()
    start = {n: (data / n).read_bytes() if (data / n).exists() else b"" for n in ("board.db", "board.db-wal")}
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    calls = "openat,pwrite64,pwritev,write,writev,ftruncate,fallocate,fsync,fdatasync,sync_file_range,msync,sendto,sendmsg,rename,unlink,unlinkat"
    servers = []

    def launch():
        # The first server gets the fault; a killed one is followed by a clean one.
        trace = ["-e", "trace=" + calls]
        if fault and not servers:
            trace += ["-e", f"inject=fsync,fdatasync:error=EIO{':signal=SIGKILL' if fault != 'eio' else ''}:when={nth}"]
        servers.append(subprocess.Popen(["strace", "-f", "-y", "-xx", "-s", "1000000", *trace, "-o", top / f"trace{len(servers)}",
                                         binary, "--db", data / "board.db", "serve", "--data-dir", data, "--port", str(port)],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        for _ in range(200):
            try:
                http.client.HTTPConnection("127.0.0.1", port, timeout=5).request("GET", "/v1/health")
                break
            except OSError:
                time.sleep(0.1)

    def admin():
        # An admin command run on the crashed files, traced like a server.
        servers.append(subprocess.Popen(["strace", "-f", "-y", "-xx", "-s", "1000000", "-e", "trace=" + calls, "-o", top / f"trace{len(servers)}",
                                         binary, "backup", "--db", data / "board.db", "--out", top / "backup.db"], stdout=subprocess.DEVNULL))
        assert servers[-1].wait() == 0, "the admin command failed"

    launch()
    try:
        done = threading.Event()

        def keep_up():
            while not done.wait(0.1):
                if servers[-1].poll() is not None and len(servers) < 3:
                    if os.environ.get("BETWEEN"):
                        admin()
                    launch()

        keeper = threading.Thread(target=keep_up)
        keeper.start()
        bad = []

        def client(n):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
            head = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
            for i in range(posts):
                text = f"{n}-{i} " + "x" * rnd.randrange(20, 3000)
                if n % 2:
                    ask = ("/v1/channels/general/messages", json.dumps({"body": text}), head | {"Idempotency-Key": f"k{n}-{i}"})
                else:
                    text = text[:900]
                    ask = ("/v1/bus/post", json.dumps({"sender": f"s{n}", "key": f"k{i}", "recipient": "bob", "kind": "note", "summary": text, "evidence": []}), head)
                for attempt in range(200):
                    try:
                        c.request("POST", *ask)
                        r = c.getresponse()
                        status, answer = r.status, r.read()
                    except (OSError, http.client.HTTPException):
                        c.close()
                        status = 0
                    if status in (200, 201):
                        sent[message_id(json.loads(answer))] = text
                        break
                    if not fault:
                        break
                    repeats.append(status)
                    time.sleep(0.1)
                if status != 201 and not (fault and status == 200):
                    bad.append(status)

        threads = [threading.Thread(target=client, args=(n,)) for n in range(16)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        assert not bad, f"posts refused: {bad[:5]}"
    finally:
        done.set()
        keeper.join()
        for server in servers:
            kids = subprocess.run(["ps", "-o", "pid=", "--ppid", str(server.pid)], capture_output=True, text=True).stdout.split()
            for k in kids:
                os.kill(int(k), signal.SIGKILL)
            server.wait()
    return start, len(servers)


def message_id(reply):
    m = reply.get("message", reply)
    return m.get("message_id") or m["id"]


def run_events(trace):
    """Yields (kind, file, offset, bytes) in the order the calls finished."""
    held = {}
    for line in open(trace):
        pid, rest = line.split(None, 1)
        if rest.rstrip().endswith("<unfinished ...>"):
            held[pid] = rest[: rest.rindex("<unfinished ...>")]
            continue
        m = re.match(r"<\.\.\. \w+ resumed>(.*)", rest, re.S)
        if m:
            rest = held.pop(pid) + m[1]
        m = re.match(r"(\w+)\((.*)\)\s+= (-?\d+)", rest, re.S)
        if m and fault == "eio" and m[1] in ("fsync", "fdatasync") and "(INJECTED)" in rest:
            yield "failed sync", None, 0, b""
        if not m or int(m[3]) < 0:
            continue
        call, args, ret = m[1], m[2], int(m[3])
        raw = lambda: bytes.fromhex(re.search(r'"((?:\\x[0-9a-f]{2})*)"', args)[1].replace("\\x", ""))
        if call == "sendto":
            yield "reply", None, 0, raw()[:ret]
            continue
        name = re.match(r"\d+<([^>]*)>", args)
        name = bytes.fromhex(name[1].replace("\\x", "")).decode() if name and name[1].startswith("\\x") else name[1] if name else ""
        f = os.path.basename(name)
        if f not in ("board.db", "board.db-wal"):
            continue
        if call == "pwrite64":
            yield "write", f, int(args.rsplit(",", 1)[1]), raw()[:ret]
        elif call == "ftruncate":
            yield "cut", f, int(args.rsplit(",", 1)[1]), b""
        elif call in ("fsync", "fdatasync"):
            yield "sync", f, 0, b""
        elif call != "openat":
            raise SystemExit(f"unmodelled call on {f}: {rest[:120]}")


def apply(img, op):
    kind, _, at, b = op
    if kind == "cut":
        del img[at:]
        img.extend(bytes(at - len(img)))
    else:
        img.extend(bytes(max(0, at + len(b) - len(img))))
        img[at : at + len(b)] = b


def damaged(img, pending):
    img = bytearray(img)
    keep = rnd.choice((0.0, 0.1, 0.5, 0.9, 1.0))
    for op in pending:
        if rnd.random() >= keep:
            continue
        if op[0] == "write" and rnd.random() < 0.3:
            _, f, at, b = op
            for s in range(0, len(b), 512):
                if rnd.random() < 0.5:
                    apply(img, ("write", f, at + s, b[s : s + 512]))
        else:
            apply(img, op)
    return img


def main():
    start, runs = record()
    evs, restarts = [], []
    for run in range(runs):
        if run == 1 and fault == "dead":
            evs.append(("failed sync", None, 0, b""))
        restarts += [len(evs)] if run else []
        evs += run_events(top / f"trace{run}")
    synced = {f: bytearray(b) for f, b in start.items()}
    pending = {f: [] for f in start}
    near = [i for i, e in enumerate(evs) if e[0] == "cut"]
    points = set(rnd.sample(range(len(evs)), min(cuts, len(evs)))) | {len(evs)}  # and once after the last reply
    points |= {min(len(evs) - 1, i + rnd.randrange(-3, 12)) for i in near for _ in range(12) if i >= 3}
    points |= {i + n for i in restarts for n in range(60) if i + n < len(evs)}  # the first repeats are answered here
    acked, checked, worst = {}, 0, 0
    for i, e in enumerate(evs + [None]):
        if i in points:
            at = top / "image"
            shutil.rmtree(at, ignore_errors=True)
            at.mkdir()
            for f in start:
                (at / f).write_bytes(damaged(synced[f], pending[f]))
            image = at / "board.db"
            if checked % 10 == 0:
                # The board's own recovery, then stock SQLite on the copy it verified.
                subprocess.run([binary, "backup", "--db", image, "--out", at / "copy.db"], check=True, stdout=subprocess.DEVNULL)
                image = at / "copy.db"
            db = sqlite3.connect(image)
            ok = db.execute("PRAGMA integrity_check").fetchone()[0]
            rows = dict(db.execute("SELECT id, body FROM messages")) | dict(db.execute("SELECT message_id, summary FROM coordination_messages"))
            db.close()
            lost = [k for k, v in acked.items() if k not in rows]
            torn = [k for k, v in acked.items() if k in rows and rows[k] != v]
            if ok != "ok" or lost or torn:
                raise SystemExit(f"FAIL at event {i} of {len(evs)} ({e and e[:2]}): integrity {ok}, {len(lost)} lost, {len(torn)} torn of {len(acked)} acknowledged; kept in {at}")
            checked += 1
            worst = max(worst, sum(map(len, pending.values())))
        if not e:
            break
        kind, f, _, b = e
        if kind == "reply":
            if re.match(rb"HTTP/1.1 20[01] ", b) and b"_id\"" in b:
                m = message_id(json.loads(b.split(b"\r\n\r\n", 1)[1]))
                acked[m] = sent[m]
        elif kind == "failed sync":
            for f in pending:
                pending[f] = [op for op in pending[f] if op[0] == "cut" or rnd.random() < 0.5]
        elif kind == "sync" and not os.environ.get("IGNORE_SYNCS"):
            for op in pending[f]:
                apply(synced[f], op)
            pending[f] = []
        elif kind != "sync":
            pending[f].append(e)
    if fault:
        assert repeats, "the fault never happened"
    n = {k: sum(e[0] == k for e in evs) for k in ("write", "sync", "cut")}
    assert len(acked) == 16 * posts, f"saw {len(acked)} replies, expected {16 * posts}"
    print(f"board_powercut: PASS  {checked} power cuts, {len(acked)} acknowledged posts, {n['write']} writes, {n['sync']} syncs, {n['cut']} truncates, up to {worst} unsynced writes at a cut, {len(repeats)} repeated posts, {runs - 1} restarts, seed {seed}")
    shutil.rmtree(top)


try:
    main()
except BaseException:
    shutil.copytree(top, tempfile.mkdtemp(prefix="powercut-fail-"), dirs_exist_ok=True) if os.environ.get("KEEP") else None
    shutil.rmtree(top, ignore_errors=True)
    raise
