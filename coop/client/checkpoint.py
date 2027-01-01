"""Voluntary same-seat handoff only on the unvoted entrance map of act 2 or 3."""
from contextlib import contextmanager
import json
import os
import uuid


@contextmanager
def owner(folder, pid):
    # The OS releases the lease even if the terminal is interrupted. Never unlink a live lock.
    with (folder / f".coop-{pid}.lock").open("a+b") as f:
        if f.tell() == 0:
            f.write(b"\0")
            f.flush()
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("another co-op controller is active") from exc
        yield


def entrance(obs):
    ctl, frame = obs["control"], obs["frame"]
    raw = frame.get("raw") or {}
    ctx, layout = raw.get("context") or {}, raw.get("map") or {}
    team = raw.get("team") or []
    seat = raw.get("self_slot")
    votes = [v for v in raw.get("map_votes", []) if v["slot"] == seat]
    choices = sorted([o["command"]["args"]["row"], o["command"]["args"]["col"]]
                     for o in frame["options"] if o["command"]["action"] == "select_map_node")
    if (not ctl["ready"] or ctl.get("busy") or ctl.get("armed") or not ctl["session"]
            or frame.get("reason") != "decision_available" or raw.get("decision") != "map_select"
            or ctx.get("act") not in (2, 3) or ctx.get("floor") != 0 or not choices
            or not layout.get("rows") or layout.get("current_coord") is not None
            or any(n.get("visited") or n.get("current") for row in layout["rows"] for n in row)
            or seat is None or [p["slot"] for p in team if p.get("self")] != [seat]
            or len(votes) != 1 or any(votes[0].get(k) is not None for k in ("col", "row"))):
        return None
    return dict(session=ctl["session"], act=ctx["act"], seat=seat, role=raw.get("network_role"),
                roster=sorted([p["slot"], p["character"]] for p in team), choices=choices)


class Relay:
    def __init__(self, folder, pid, budget):
        self.path = folder / f".coop-{pid}.json"
        self.budget = budget
        self.used = 0
        self.start = None
        self.announced = set()

    def projection(self, obs):
        raw = obs["frame"].get("raw") or {}
        act = (raw.get("context") or {}).get("act")
        if self.start is None or act not in (2, 3) or self.start >= act or not entrance(obs):
            return None
        # Count only our own text. This is not the model's remaining context.
        projected = self.used + self.used // (act - self.start)
        return projected if projected >= self.budget else None

    def hint(self, obs):
        raw = obs["frame"].get("raw") or {}
        act = (raw.get("context") or {}).get("act")
        if self.start is None and act in (1, 2, 3):
            self.start = act
        if act in self.announced or not entrance(obs) or self.start >= act:
            return ""
        self.announced.add(act)
        projected = self.projection(obs)
        if projected is None:
            return ""
        return (f"换幕前核对上下文。本段终端约{self.used}字，按已过幕均值再打一幕约{projected}字。"
                "默认留任。宿主余量不足且获准换人时才用 handoff 计划。")

    def send(self, obs, confirmed, plan, lean, reward_text):
        point = entrance(obs)
        if not point or point != entrance(confirmed):
            raise ValueError("need same unvoted act 2/3 entrance")
        if not 1 <= len(plan.strip()) <= 500:
            raise ValueError("handoff needs 1..500 characters")
        marker = uuid.uuid4().hex[:12]
        data = dict(point=point, marker=marker, plan=plan.strip(), lean=lean,
                    reward_text=reward_text, budget=self.budget)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)
        return f'COOP_READY {point["act"]} after={marker}'

    def receive(self, obs, act, marker):
        point = entrance(obs)
        if not act:
            if self.path.exists() and point and self.read()["point"] == point:
                raise ValueError("handoff pending, use --next and --after with the previous receipt")
            return None
        data = self.read()
        if (not point or point != data["point"] or act != point["act"] or not marker
                or data["marker"] != marker):
            raise ValueError("wrong or stale handoff, check local seat and live map")
        self.budget = data["budget"]
        self.path.unlink()
        return data

    def read(self):
        return json.loads(self.path.read_text(encoding="utf-8"))
