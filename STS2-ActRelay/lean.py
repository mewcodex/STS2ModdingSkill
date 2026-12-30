"""Shared single-player console plus a local relay cost hint. No game policy."""
import contextlib
import io
import json
import math
import quick
import chains

NOTES = chains.NOTES


class Console(quick.Console):
    def __init__(self, api, hide=False, reward_text=False):
        super().__init__(api, hide, reward_text, lean=True)


def capture(fn, *args, **kwargs):
    """Used by the separate offline trajectory verifier."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        fn(*args, **kwargs)
    return out.getvalue()


def traffic(path, start):
    """Approximate only the current leg's public terminal traffic, no live introspection."""
    if not path.is_file():
        return 0
    total = 0
    try:
        with path.open('rb') as f:
            f.seek(start)
            for line in f:
                row = json.loads(line)
                if row["command"] != ".":
                    total += 40 + len((row["command"]+row["display"]).encode("utf8")) / 2.4
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return 0
    return total


def handoff_hint(path, start, *, director=False):
    total = traffic(path,start) or 0
    if total < 1000:
        return ""
    # At equal starting context: extra dispatch, worker preparation and note
    # cost ~0.924 versus 0.40 per million cached input tokens (sample model).
    # The nested coordinator estimate is provisional. This is a hint, not
    # a decision or a reason to change a mandatory handoff.
    cost = .14 if director else .924
    calls = math.ceil(cost / (.40e-6 * total))
    prefix = "Director 试算 " if director else ""
    return f"{prefix}本段终端约{total/1000:.1f}k token。同等启动量下，预计还需约{calls}次模型调用才抵消交接成本。"
