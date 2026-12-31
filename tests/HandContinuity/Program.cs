// Public order fixtures only. No game, client or live connection.
using System.Text.Json;
using Sts2ModelPlayer;

var guard = new DecisionGuard(0);
var run = new object();
var combat = new object();
var a = new object();
var b = new object();
var c = new object();
var x = new object();
var target = new object();
var prior = new HandOrder([a, b, c], [target]);
guard.Observe(run, combat, "before", true, 0);
guard.Observe(run, combat, "before", true, 300);
long revision = guard.Revision;
guard.Arm(guard.Session, revision, 1, 300);
long source = guard.Begin(guard.Session, revision, "one", 300);
if (source != revision || source == guard.Revision) throw new Exception("wrong source revision");
guard.Finish(true);
guard.Observe(run, combat, "after", true, 310);
guard.Observe(run, combat, "after", true, 610);
if (!guard.Ready || guard.Revision <= source) throw new Exception("not a fresh observation");

var selected = new HandContinuity(source, guard.Combat, prior, null);
var played = new HandContinuity(source, guard.Combat, prior, 0);
var unchanged = new HandOrder([a, b, c], [target]);
var inserted = new HandOrder([b, x, c], [target]);
if (selected.RetainedFrom(unchanged) != revision || selected.PlayStep(unchanged) != null
    || played.RetainedFrom(unchanged) != null
    || selected.RetainedFrom(new([a, x, c], [target])) != null
    || selected.RetainedFrom(new([a, b, c], [x])) != null)
    throw new Exception("selection continuity");
foreach (HandOrder invalid in new HandOrder[] {
    new([c, b], [target]), new([b, c], [x]), new([b, x], [target]),
    new([b, b, c], [target]), new([b, c, a], [target]), new([b], [target])
})
    if (prior.RemainingSlots(invalid, 0) != null) throw new Exception("invalid hand accepted");
if (prior.RemainingSlots(new([x,a,c], [target]), 1) is not [1,2]
    || prior.RemainingSlots(new([a,b,x], [target]), 2) is not [0,1]
    || new HandOrder([a], [target]).RemainingSlots(new([], [target]), 0) is not [])
    throw new Exception("slot recovery");
Console.WriteLine(JsonSerializer.Serialize(new {
    retained_from = selected.RetainedFrom(unchanged),
    hand_step = played.PlayStep(inserted),
    changed = played.PlayStep(new([b, x], [target])),
}));
