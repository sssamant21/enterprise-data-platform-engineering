# A timeout with two possible histories

Use Python 3.13.15 with its standard library. From the repository root:

```sh
cd labs/chapter-008
python -B reserve.py
python -B -m unittest -v reserve
```

Expected demonstration:

```text
outcome unknown
retry: ('granted', 1)
follower before catch-up: (0, 5)
follower after catch-up: (1, 3)
```

The tuple displayed for a follower is (applied revision, remaining units). Four tests exercise request loss, reply loss, changed intent and a stale reader followed by a declined request. Compare the authority snapshot at the two injected timeouts. Copying a snapshot simulates catch-up in one process. All state disappears at exit and no cleanup is needed.
