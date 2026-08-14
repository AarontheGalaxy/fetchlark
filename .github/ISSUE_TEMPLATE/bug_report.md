---
name: Bug report
about: Report something that does not work as documented
title: "bug: "
labels: ["bug"]
---

## Summary

A clear, one-paragraph description of what went wrong.

## Steps to reproduce

1.
2.
3.

Use a placeholder URL such as `https://example.com/watch?v=PLACEHOLDER` or an
openly licensed source. Do not paste URLs for commercial content.

## Expected behaviour

What you expected to happen.

## Actual behaviour

What actually happened, including the exact message shown in the interface.

## Log output

Attach the relevant portion of the log file. Paths:

- Linux: `~/.local/state/fetchlark/log/fetchlark.log`
- macOS: `~/Library/Logs/fetchlark/fetchlark.log`
- Windows: `%LOCALAPPDATA%\fetchlark\Logs\fetchlark.log`

```text
paste log output here
```

## Environment

- Fetchlark version:
- Python version (`python --version`):
- Operating system and version:
- yt-dlp version (`uv run python -c "import yt_dlp; print(yt_dlp.version.__version__)"`):
- FFmpeg version (`ffmpeg -version | head -n 1`):
- Interface used: GUI / CLI

## Checklist

- [ ] I upgraded yt-dlp and the problem persists
- [ ] FFmpeg is installed and on PATH
- [ ] This report does not ask for access-control, DRM, or restriction bypass
