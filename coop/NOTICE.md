# Source provenance

`Game/GameStateService.cs`, `Game/GameActionService.cs`, `Game/GameThread.cs`,
`Server/ApiException.cs`, and `Server/JsonHelper.cs` are adapted from STS2 AI
Agent v0.5.2.
Their original namespace is retained to make provenance clear.

This derivative mod is provided under GNU AGPL v3; see LICENSE. The new server
does not use the upstream MCP server, HTTP router, or event broadcaster.
Changes include current-game API compatibility, a restricted loopback contract,
public-information projection, and guarded single-flight action execution.
Source for this modified mod accompanies the local package. If distributing
or serving this mod to other users, make its corresponding source available
under the same license.

Combat Solver's local `SolverController` deployment flow was read as a design
reference for separating native action execution/completion from action pacing.
No Combat Solver search, simulator, Random Foreseer code, or assembly is copied
or linked into this mod. The new monotonic operation gate and HTTP contract
tests are independently implemented; there is no Solver decision dependency.

2026-12-15 playtest variant: isolated configurable A10 start/resume, multi-card selection and Crystal Sphere support.

The portable A10 kit includes the shop fix for relics that open nested card selections. The bridge source is under src/. Build instructions are in README.md.

Co-op edition 0.3.0 is derived from the sts2-play distribution at 2d722d1.
It removes the isolated A10 bootstrap, requires opt-in on a connected co-op
seat, and adds team observations, votes, targeting and replay protection for
a teammate's Tag Team effect. The client and offline probes are provided in
client/ and tests/. No base game DLL or other mod is distributed.

Co-op edition 0.4.1 adds native lobby navigation, compact observations,
turn-bound card queues and optional consent for incoming QuickSL prompts.
QuickSL is optional and is not included in this package.

Co-op edition 0.5.0 adds a persistent console, guarded manual sequences with
visible-hand receipts, and optional local handoff at the next act entrance.
The controller and native checks are in client/, src/ and tests/.

Co-op edition 0.5.1 routes purchases and card removal through the native
multiplayer merchant synchronizer. The client detects older shop interfaces.
Campfire actions use the native option buttons and support teammate targeting.

Co-op edition 0.5.2 adds an explicit same-run rejoin command, bounded local
navigation, merchant potion targeting and seat-based campfire healing.
