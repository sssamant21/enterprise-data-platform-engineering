# Chapter 039 lab — monitor synthetic publication windows

Use CPython 3.13.15 as tested. From the repository root run:

```sh
cd labs/chapter-039
python -V
python -B -m tabnanny monitor.py
python -B monitor.py
```

Expect no indentation diagnostics, seven passing tests and OK. In test_deadline compare seconds 419 and 420 for the window ending at 300. In test_monitor_silence, compare the observation times with the 60-second limit. A future observation is also unknown. The simulated role is a fixture input. All state is in memory and process exit completes cleanup.

[Chapter](../../chapters/039-pipeline-security-and-observability.md) · [Evidence](VALIDATION.txt)
