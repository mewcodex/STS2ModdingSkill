using System.Reflection;
using System.Runtime.CompilerServices;
using System.Runtime.Loader;
using Sts2CoopPlayer;

// Pure admission tests. No process attachment, game startup, sockets or saves.
static void Check(bool ok, string what)
{
    if (!ok) throw new Exception(what);
    Console.WriteLine($"PASS {what}");
}

var roster = new (ulong Id, string Character)[] { (10, "A"), (11, "A"), (12, "B"), (13, "C"), (14, "D"), (15, "E") };
var previous = new RejoinGuard(14, 13, "ABC", "Standard", 10, roster);
bool SameSave(ulong hostId = 14, ulong myId = 13, string seed = "ABC", string mode = "Standard",
    int difficulty = 10, (ulong Id, string Character)[]? order = null) =>
    previous.Matches(hostId, myId, seed, mode, difficulty, order ?? roster);
Check(previous.IsHost(14) && !previous.IsHost(10) && SameSave(), "same six seats, nonzero host and local slot");
Check(!SameSave(hostId: 10) && !SameSave(myId: 11) && !SameSave(seed: "XYZ") && !SameSave(seed: ""),
    "different host, seat or seed stops rejoin");
Check(!SameSave(mode: "Dread") && !SameSave(difficulty: 9) && !SameSave(order: roster[..5]) &&
    !SameSave(order: [roster[1], roster[0], ..roster[2..]]) && !SameSave(order: [..roster[..5], (15,"A")]),
    "mode, difficulty, seat order, roster and characters all checked");
bool MayAck(string body = "left", string ok = "OK", bool? report = false, bool only = true, string title = "net") =>
    RejoinGuard.HostLeft(title, body, ok, report, only, "net", "left", "OK");
Check(MayAck() && !MayAck(body: "timeout") && !MayAck(title: "save") && !MayAck(ok: "details"),
    "only native localized quit message and OK");
Check(!MayAck(report: true) && !MayAck(report: null) && !MayAck(only: false),
    "no feedback, unclear or cancelable prompts");

var pair = new object[] { new string('a',1), new string('a',1) };
var enemyRefs = new object[] { new(), new() };
var testCombat = new object();
var receipt = new HandReceipt("ok", testCombat, pair, enemyRefs, 0, 100);
Check(receipt.Resolve(testCombat, [new object(),pair[1]], enemyRefs, 105)?.slots is [-1,1],
    "original hand follows insertion even with equal names");
Check(receipt.Resolve(testCombat, [pair[0]], enemyRefs, 106) == null &&
    receipt.Resolve(testCombat, [new string('a',1)], enemyRefs, 107) == null &&
    receipt.Resolve(testCombat, [pair[1],pair[1]], enemyRefs, 108) == null,
    "return, replacement or ambiguous card stops flow");
Check(receipt.Resolve(testCombat, [pair[1]], [enemyRefs[1],enemyRefs[0]], 110) == null &&
    receipt.Resolve(new object(), [pair[1]], enemyRefs, 111) == null &&
    receipt.Resolve(testCombat, [pair[1]], enemyRefs, 30101) == null,
    "reordered enemies, different fight or expired receipt");
var gate = new DecisionGuard();
var run = new object();
var combat = new object();
gate.Observe(run, combat, "team A", true, 0);
gate.Observe(run, combat, "team A", true, 220);
var (session, rev) = (gate.Session, gate.Revision);
gate.Arm(session, rev, 1, 220);
gate.Observe(run, combat, "team B", true, 221);
gate.Observe(run, combat, "team B", true, 450);
bool rejected = false;
try { gate.Begin(session, rev, "old", 451); }
catch (InvalidOperationException e) when (e.Message == "stale_or_not_ready") { rejected = true; }
Check(rejected && !gate.Busy, "team changed after arm, old command rejected");
gate.Arm(session, gate.Revision, 1, 460);
gate.Begin(session, gate.Revision, "fresh", 461);
Check(gate.Busy && !gate.Armed(462), "one action per arm");
gate.Finish(true);
gate.Observe(run, combat, "voted", false, 470);
gate.Observe(run, combat, "voted", false, 900);
Check(!gate.Ready, "voted seat stays non-actionable");
gate.Observe(new object(), null, "joined", true, 950);
Check(session != gate.Session && !gate.Armed(950), "new run invalidates session");

var keys = new Dictionary<string,int> { ["0:0"]=0, ["0:1"]=0, ["1"]=1, ["2:@0"]=2 };
SequenceRules.Validate(["0:1","1","2:@0","e"], keys);
SequenceRules.Validate(["e"], keys);
foreach (var invalid in new string[][] { [], ["0:0","0:1"], ["e","1"], ["3"], ["0:3"], ["e","e"] })
{
    try { SequenceRules.Validate(invalid,keys); throw new Exception("accepted invalid order"); }
    catch (InvalidOperationException) { }
}
Check(true,"original slots, target and final end-turn syntax");
var seq = new DecisionGuard();
seq.Observe(run,combat,"ally changed",false,0);
seq.BeginSequence("batch",100);
seq.Finish(true);
try { seq.BeginSequence("batch",1500); throw new Exception("replayed batch"); }
catch (InvalidOperationException e) when(e.Message=="duplicate_request") { }
Check(!seq.Busy && !seq.Armed(1501),"one-use batch independent of ally revision");

if (args.Length is < 1 or > 2) throw new ArgumentException("Pass the installed game directory and optionally QuickSL.dll");
var lib = Path.GetFullPath(Path.Combine(args[0], "data_sts2_windows_x86_64"));
AssemblyLoadContext.Default.Resolving += (ctx, id) => {
    var file = Path.Combine(lib, id.Name + ".dll");
    return File.Exists(file) ? ctx.LoadFromAssemblyPath(file) : null;
};
var game = AssemblyLoadContext.Default.LoadFromAssemblyPath(Path.Combine(lib, "sts2.dll"));
// Populate only fields read by the native pure predicate. No global game state is created.
Type T(string name) => game.GetType("MegaCrit.Sts2.Core." + name, true)!;
object Empty(string name) => RuntimeHelpers.GetUninitializedObject(T(name));
void Field(object obj, string name, object value)
{
    for (var type = obj.GetType(); type != null; type = type.BaseType)
    {
        var f = type.GetField(name, BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.DeclaredOnly);
        if (f == null) continue;
        f.SetValue(obj, f.FieldType.IsEnum ? Enum.Parse(f.FieldType, (string)value) : value);
        return;
    }
    throw new MissingFieldException(name);
}
var source = Empty("Entities.Creatures.Creature");
var ally = Empty("Entities.Creatures.Creature");
var victim = Empty("Entities.Creatures.Creature");
var other = Empty("Entities.Creatures.Creature");
var actor = Empty("Entities.Players.Player");
var mark = Empty("Models.Powers.TagTeamPower");
var card = Empty("Models.Cards.Bash");
foreach (var model in new[] {mark,card}) Field(model,"<IsMutable>k__BackingField",true);
Field(mark,"_owner",victim);
Field(mark,"_applier",source);
Field(mark,"_amount",1);
Field(card,"_owner",actor);
int Plays(string target, object? selected, object dealer, string category = "Attack")
{
    Field(actor,"<Creature>k__BackingField",dealer);
    Field(card,"<Type>k__BackingField",category);
    Field(card,"<TargetType>k__BackingField",target);
    return (int)mark.GetType().GetMethod("ModifyCardPlayCount")!.Invoke(mark,[card,selected,1])!;
}
Check(Plays("AnyEnemy",victim,ally)==2,"native teammate hits marked enemy");
Check(Plays("AnyEnemy",victim,source)==1,"native applier excluded");
Check(Plays("AnyEnemy",other,ally)==1,"native other enemy excluded");
Check(Plays("AllEnemies",null,ally)==2,"native AOE consumes mark");
Check(Plays("RandomEnemy",null,ally)==1,"native random target excluded");
Check(Plays("AnyEnemy",victim,ally,"Skill")==1,"native skill excluded");

// Exercise the compiled bridge with three runtime players. Combat enumeration
// deliberately differs from stable run order, and twins have no character IDs.
var bridge = AssemblyLoadContext.Default.LoadFromAssemblyPath(Path.GetFullPath(
    Path.Combine(AppContext.BaseDirectory,"../../../../src/bin/Release/net9.0/Sts2CoopPlayer.dll")));
var service = bridge.GetType("STS2AIAgent.Game.GameStateService",true)!;
object? Call(string name, params object[] values) =>
    service.GetMethods(BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static)
        .Single(m => m.Name == name && m.GetParameters()[0].ParameterType == values[0].GetType())
        .Invoke(null, values);
object ListOf(string typeName,params object[] values)
{
    var list = (System.Collections.IList)Activator.CreateInstance(typeof(List<>).MakeGenericType(T(typeName)))!;
    foreach (var v in values) list.Add(v);
    return list;
}
object Seat(ulong net, object creature, int hp)
{
    var player = Empty("Entities.Players.Player");
    Field(player,"<NetId>k__BackingField",net);
    Field(player,"<Creature>k__BackingField",creature);
    Field(creature,"<Player>k__BackingField",player);
    Field(creature,"_currentHp",hp);
    return player;
}
var host = Seat(11,source,42);
var mine = Seat(22,ally,65);
var third = Seat(33,other,0);
var rs = Empty("Runs.RunState");
var cs = Empty("Combat.CombatState");
Field(rs,"_players",ListOf("Entities.Players.Player",host,mine,third));
Field(cs,"<RunState>k__BackingField",rs);
Field(cs,"_allies",ListOf("Entities.Creatures.Creature",other,ally,source));
Field(cs,"_enemies",ListOf("Entities.Creatures.Creature",victim));
var localId = T("Context.LocalContext").GetProperty("NetId")!;
localId.SetValue(null,22UL);
Check(Call("GetLocalPlayer",rs)==mine && Call("GetLocalPlayer",cs)==mine,"native local seat 1, not host");
Check(((int[])Call("GetTargetablePlayerIndices",cs,mine,false)!).SequenceEqual([0]),"AnyAlly skips self and dead seats");
Check(((int[])Call("GetTargetablePlayerIndices",cs,mine,true)!).SequenceEqual([0,1]),"AnyPlayer includes self");
Check(Call("ResolvePlayerTarget",cs,0)==source && Call("ResolvePlayerTarget",cs,2)==null,"preserve run seat, skip dead target");
Check((int?)Call("Seat",rs,ally)==1 && Call("Seat",rs,victim)==null,"slot mapping excludes monsters");
// Godot cctors need the engine. Check the public target and button contracts
// without constructing any live nodes in this managed-only probe.
var site = T("Nodes.Rooms.NRestSiteRoom");
var avatar = T("Nodes.RestSite.NRestSiteCharacter");
Check(site.GetField("characterAnims")!.FieldType.GenericTypeArguments.Single() == avatar &&
    avatar.GetProperty("Player")!.PropertyType == mine.GetType(), "native rest avatars expose player identity");
Check(site.GetMethod("GetButtonForOption")!.ReturnType.GetMethod("ForceClick") != null,
    "native rest button can drive post-selection UI");

// A client must use the inventory of its current seat, even when the host has
// an identically numbered entry or the shop was left and later re-entered.
var merchant = Empty("Multiplayer.Game.MerchantSynchronizer");
var myShop = Empty("Entities.Merchant.MerchantInventory");
var hostShop = Empty("Entities.Merchant.MerchantInventory");
var previousShop = Empty("Entities.Merchant.MerchantInventory");
Field(myShop,"<Player>k__BackingField",mine);
Field(previousShop,"<Player>k__BackingField",mine);
Field(hostShop,"<Player>k__BackingField",host);
Field(merchant, "_runState", rs);
Field(merchant, "_inventories", ListOf("Entities.Merchant.MerchantInventory",hostShop,myShop));
var actions = bridge.GetType("STS2AIAgent.Game.GameActionService",true)!;
var matchMerchant = actions.GetMethod("MatchesMerchant", BindingFlags.Static|BindingFlags.NonPublic)!;
bool Matches(object shop, object item) => (bool)matchMerchant.Invoke(null,[merchant,shop,item])!;
foreach (var kind in new[]{"Card","Relic","Potion","CardRemoval"})
{
    var entry = Empty("Entities.Merchant.Merchant" + kind + "Entry");
    Field(entry,"_player",mine);
    Check(!Matches(myShop,entry), $"{kind}: unregistered entry cannot be submitted");
    entry.GetType().GetProperty("Id")!.SetValue(entry,1u);
    Check(Matches(myShop,entry) && !Matches(previousShop,entry), $"{kind}: live local inventory only");
    Field(entry,"_player",host);
    Check(!Matches(myShop,entry) && !Matches(hostShop,entry), $"{kind}: neither another player nor their inventory");
}

localId.SetValue(null,11UL);
Check(Call("GetLocalPlayer",cs)==host,"native local seat 0 as host");

var consent = bridge.GetType("Sts2CoopPlayer.QuickSlConsent",true)!;
var approve = consent.GetMethod("ApproveIncoming", BindingFlags.Static | BindingFlags.NonPublic)!;
bool Vote(bool client, string role, ulong id) =>
    (bool)approve.Invoke(null, [client, Enum.Parse(approve.GetParameters()[1].ParameterType,role),
        22UL,id,new ulong[]{11,22,33}])!;
Check(Vote(true,"Client",0) && Vote(true,"Client",33), "QuickSL host or teammate asks client");
Check(Vote(false,"Host",11) && !Vote(false,"Host",0), "QuickSL client asks host");
Check(!Vote(true,"Client",22) && !Vote(false,"Host",44) && !Vote(true,"Host",11), "QuickSL skips self, unknown sender, wrong role");
Check(!(bool)consent.GetProperty("Enabled", BindingFlags.Static | BindingFlags.NonPublic)!.GetValue(null)!, "QuickSL starts disabled");
if (args.Length == 2)
{
    AssemblyLoadContext.Default.LoadFromAssemblyPath(Path.GetFullPath(args[1]));
    consent.GetMethod("Prepare")!.Invoke(null,null);
    Check((bool)consent.GetField("installed",BindingFlags.Static|BindingFlags.NonPublic)!.GetValue(null)!,
        "QuickSL client and host hooks installed in offline probe");
}
