"""Synthetic catalog integration exercise. Default mode needs only Python."""
import re
import subprocess
import sys
import time
import unittest
from contextlib import contextmanager

IMAGE = "redis:7.4.7"
TTL = 10000


def read(cache, origin, tenant, revision):
    # Trusted routing metadata, not caller-supplied authorization.
    if tenant not in ("blue", "gold") or type(revision) is not int or revision < 1:
        raise ValueError("invalid scope")
    key = f"lab:{tenant}:sku42:v{revision}"
    try:
        value = cache("GET", key)
    except TimeoutError:
        return origin[(tenant, revision)], "bypass"
    if value:
        if re.fullmatch("[0-9]{1,8}", value):
            return int(value), "hit"
        outcome = "repair"
    else:
        outcome = "miss"
    price = origin[(tenant, revision)]
    try:
        if cache("SET", key, str(price), "PX", str(TTL)) != "OK":
            raise RuntimeError("unexpected SET reply")
    except TimeoutError:
        return price, "fill-unknown"
    return price, outcome


class Memory:
    def __init__(self):
        self.now = 0
        self.rows = {}

    def __call__(self, op, key, *args):
        if op == "GET":
            price, end = self.rows.get(key, ("", 0))
            return price if self.now < end else ""
        if op == "SET" and args[1] == "PX":
            self.rows[key] = (args[0], self.now + int(args[2]))
            return "OK"
        raise ValueError(op)


def scenario(cache):
    origin = {("blue", 1): 1250, ("gold", 1): 990, ("blue", 2): 1300}
    return [read(cache, origin, *scope) for scope in
            [("blue", 1), ("blue", 1), ("gold", 1), ("blue", 2),
             ("blue", 1), ("blue", 2)]]


EXPECTED = [(1250, "miss"), (1250, "hit"), (990, "miss"),
            (1300, "miss"), (1250, "hit"), (1300, "hit")]


class Contract(unittest.TestCase):
    def test_routing(self):
        self.assertEqual(scenario(Memory()), EXPECTED)

    def test_expiry(self):
        cache = Memory()
        scenario(cache)
        cache.now = TTL
        self.assertEqual(scenario(cache), EXPECTED)

    def test_bypass(self):
        def down(*args):
            raise TimeoutError
        self.assertEqual(read(down, {("blue", 1): 0}, "blue", 1), (0, "bypass"))

    def test_lost_reply(self):
        cache = Memory()

        def lost(*args):
            reply = cache(*args)
            if args[0] == "SET":
                raise TimeoutError
            return reply

        self.assertEqual(read(lost, {("blue", 1): 44}, "blue", 1), (44, "fill-unknown"))
        self.assertEqual(read(cache, {}, "blue", 1), (44, "hit"))

    def test_repair(self):
        cache = Memory()
        cache("SET", "lab:blue:sku42:v1", "bad", "PX", "100")
        self.assertEqual(read(cache, {("blue", 1): 5}, "blue", 1), (5, "repair"))
        self.assertEqual(read(cache, {}, "blue", 1), (5, "hit"))

    def test_invalid_scope(self):
        with self.assertRaises(ValueError):
            read(Memory(), {}, "unknown", 1)

    def test_missing_origin(self):
        cache = Memory()
        with self.assertRaises(KeyError):
            read(cache, {}, "blue", 1)
        self.assertFalse(cache.rows)


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=15).strip()


@contextmanager
def isolated():
    cid = docker("run", "--pull=never", "--rm", "-d", "--network", "none",
                 IMAGE, "redis-server", "--bind", "127.0.0.1",
                 "--save", "", "--appendonly", "no")
    if not re.fullmatch("[0-9a-f]{64}", cid):
        raise RuntimeError("unexpected container id")
    print("Lab container", cid, flush=True)

    def cli(*args):
        return docker("exec", cid, "redis-cli", "--raw", "-e", *args)

    try:
        for _ in range(20):
            try:
                if cli("PING") == "PONG":
                    break
            except subprocess.CalledProcessError:
                pass
            time.sleep(0.2)
        else:
            raise RuntimeError("Redis unavailable")
        yield cli
    finally:
        docker("stop", "-t", "3", cid)


def live():
    with isolated() as cli:
        print(cli("INFO", "server").split("redis_version:")[1].splitlines()[0])
        result = scenario(cli)
        if result != EXPECTED:
            raise RuntimeError(result)
        key = "lab:blue:sku42:v2"
        remaining = int(cli("PTTL", key))
        if not 0 < remaining <= TTL:
            raise RuntimeError(remaining)
        time.sleep(remaining / 1000 + 0.2)
        if cli("PTTL", key) != "-2" or cli("GET", key) != "":
            raise RuntimeError("expected absent key")
        if read(cli, {("blue", 2): 1300}, "blue", 2) != (1300, "miss"):
            raise RuntimeError("expected refill")
    print("Live routing, expiry and refill passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--live"]:
        live()
    else:
        unittest.main(verbosity=2)
