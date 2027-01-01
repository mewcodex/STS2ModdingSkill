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

The single-player bridge now uses native seed generation, seeded act selection
and a verified launch receipt for new games and native resumes. Version 0.2.39
adds explicit merchant potion targets and bounded, logged navigation.

The portable A10 kit includes the shop fix for relics that open nested card selections. The bridge source is under src/. Build instructions are in [the single-player guide](docs/single-player.md).
