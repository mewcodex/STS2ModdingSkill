#requires -Version 7.4
param([string]$GameDir=$env:STS2_GAME_DIR,[string]$Character,[string[]]$ModDir=@(),[switch]$ContinueIsolated,[switch]$Headless,[switch]$CheckOnly,[switch]$LiteAtlases,
      [ValidateRange(1024,65535)][int]$BridgePort=18276,[switch]$LowMemory,
      [string]$EffectChoicePanel='',[switch]$AllowTacticalReload,[string]$Seed,[switch]$LegacyDefaultActs,[switch]$LegacyFirstVisit)
$ErrorActionPreference='Stop'
$explicitSeed=$PSBoundParameters.ContainsKey('Seed')
if($ContinueIsolated -and ($explicitSeed -or $LegacyDefaultActs -or $LegacyFirstVisit)){throw 'Resume uses the native save. Do not override its seed or opening.'}
if($LegacyDefaultActs -and $LegacyFirstVisit){throw 'Choose only one legacy opening.'}
if(($LegacyDefaultActs -or $LegacyFirstVisit) -and !$explicitSeed){throw 'A legacy opening requires -Seed for a historical replay.'}
if($explicitSeed){
    $Seed=$Seed.Trim()
    if($Seed -cnotmatch '\A[A-Za-z0-9]{1,12}\z'){throw 'Pass 1-12 ASCII letters or digits as -Seed.'}
    $Seed=$Seed.ToUpperInvariant().Replace('O','0').Replace('I','1')
}
$policy=if($LegacyDefaultActs){'legacy-default'}elseif($LegacyFirstVisit){'legacy-first-visit'}else{'standard-discovered-v1'}
function Test-EffectPanelName([string]$Name) {
    if($Name -and $Name -cnotmatch '\A[A-Za-z][A-Za-z0-9_]{0,78}EffectChoice\z'){throw 'Expected a single root control name ending in EffectChoice.'}
}
Test-EffectPanelName $EffectChoicePanel
function Assert-PlayResumeMods($Recorded, $Loaded) {
    # Sessions predating the native receipt have no mod list. A compatible bridge
    # update is allowed, but other mod versions and the complete load order must match.
    if ($null -eq $Recorded) { return }
    $old = @($Recorded)
    $now = @($Loaded)
    if ($old.Count -ne $now.Count -or !$now.Count) { throw 'Loaded mod list differs from the original session.' }
    for ($i = 0; $i -lt $old.Count; $i++) {
        if (!$old[$i].id -or $old[$i].id -cne $now[$i].id -or
            ($old[$i].id -cne 'Sts2ModelPlayer' -and $old[$i].version -cne $now[$i].version)) {
            throw "Loaded mod ID, version or order differs from the original session at index $i."
        }
    }
}
function New-PlayRuntimeLink([IO.FileInfo]$Source, [string]$Destination, [string]$Pool) {
    # Reuse Steam's files until NTFS refuses another link. Do not mask other errors.
    $target = $Source.FullName
    $hash = $null
    for ($generation = 1; ; $generation++) {
        try {
            New-Item -ItemType HardLink -Path $Destination -Target $target -ErrorAction Stop | Out-Null
            return
        } catch {
            if ($_.Exception.NativeErrorCode -ne 1142 -and ($_.Exception.HResult -band 65535) -ne 1142) { throw }
        }
        if (!$hash) {
            $hash = (Get-FileHash -LiteralPath $Source.FullName -Algorithm SHA256).Hash
            New-Item -ItemType Directory -Path $Pool -Force | Out-Null
        }
        $target = Join-Path $Pool "$hash-$generation.bin"
        if (!(Test-Path -LiteralPath $target -PathType Leaf)) {
            # Publish only complete copies, even if two games start together.
            $tempFile = Join-Path $Pool ([guid]::NewGuid().ToString('N') + '.tmp')
            try {
                [IO.File]::Copy($Source.FullName, $tempFile)
                if ((Get-FileHash -LiteralPath $tempFile -Algorithm SHA256).Hash -ne $hash) { throw 'Game file changed during copy.' }
                try {
                    [IO.File]::Move($tempFile, $target)
                    continue
                } catch [IO.IOException] {
                    if (!(Test-Path -LiteralPath $target -PathType Leaf)) { throw }
                }
            } finally {
                if (Test-Path -LiteralPath $tempFile -PathType Leaf) { Remove-Item -LiteralPath $tempFile -Force }
            }
        }
        if ((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -ne $hash) { throw "Unexpected runtime copy: $target" }
    }
}
if ($LiteAtlases -and !$Headless) { throw '-LiteAtlases requires -Headless.' }
if(!$GameDir){
    $steam=(Get-ItemProperty -LiteralPath 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue).SteamPath
    if($steam){
        $libraries=@($steam)
        $vdf=Join-Path $steam 'steamapps/libraryfolders.vdf'
        if(Test-Path -LiteralPath $vdf){
            foreach($line in Get-Content -LiteralPath $vdf){
                if($line -match '"path"\s+"([^"]+)"'){$libraries+=$Matches[1].Replace('\\','\')}
            }
        }
        foreach($library in $libraries){
            $candidate=Join-Path $library 'steamapps/common/Slay the Spire 2'
            if(Test-Path -LiteralPath (Join-Path $candidate 'SlayTheSpire2.exe')){$GameDir=$candidate;break}
        }
    }
}
if(!$GameDir){throw 'Game unavailable. Set STS2_GAME_DIR or supply -GameDir.'}
$steamGame=(Resolve-Path -LiteralPath $GameDir).Path
$mods=@()
$names=@('Sts2ModelPlayer')
foreach($folder in $ModDir){
    $item=Get-Item -LiteralPath $folder
    if(!$item.PSIsContainer -or !(Get-ChildItem -LiteralPath $item.FullName -File -Filter '*.json')){throw 'Each mod directory must contain its manifest.'}
    if($item.Name -in $names){throw 'Use separate folders with unique names for each mod.'}
    $names+=$item.Name
    $mods+=$item
}
$client=Join-Path $PSScriptRoot 'client'
$meta=Join-Path $client 'session.json'
$version=(Get-Content -LiteralPath "$steamGame\release_info.json" -Raw|ConvertFrom-Json).version
if($version -ne 'v0.115.0'){throw "Expected v0.115.0, got $version"}
foreach($f in @("$steamGame\SlayTheSpire2.exe","$steamGame\data_sts2_windows_x86_64\sts2.dll","$PSScriptRoot\mods\Sts2ModelPlayer\Sts2ModelPlayer.dll","$PSScriptRoot\mods\Sts2ModelPlayer\Sts2ModelPlayer.json")){
 if(!(Test-Path -LiteralPath $f -PathType Leaf)){throw "Missing $f"}
}
python -c "import sys;assert sys.version_info>=(3,10)"
if($LASTEXITCODE){throw 'Python 3.10+ required'}
if($CheckOnly -and !$ContinueIsolated){Write-Output "OK: $version, game and mod files, Python";return}
if(!$ContinueIsolated -and !$Character){throw 'Supply -Character with a character ID.'}
if($ContinueIsolated -and ($ModDir.Count -or $Character)){throw 'Resume uses the original character and mods.'}
if($ContinueIsolated){
 if(!(Test-Path -LiteralPath $meta -PathType Leaf)){throw 'Missing original client/session.json.'}
 $info=Get-Content -LiteralPath $meta -Raw|ConvertFrom-Json
 if(($null -ne $info.game_version -and $info.game_version -cne $version) -or
    ($null -ne $info.ascension -and $info.ascension -ne 10) -or !$info.character){
     throw 'Original game version, A10 or character metadata does not match.'
 }
 $savedPanel=[string]$info.effect_choice_panel
 Test-EffectPanelName $savedPanel
 if ($PSBoundParameters.ContainsKey('EffectChoicePanel') -and $EffectChoicePanel -cne $savedPanel) {throw 'Resume uses the original effect panel.'}
 $EffectChoicePanel=$savedPanel
 $savedPort=if ($null -eq $info.bridge_port) {18276} else {$info.bridge_port}
 if ($PSBoundParameters.ContainsKey('BridgePort') -and $BridgePort -ne $savedPort) {throw 'Resume uses the original bridge port.'}
 $BridgePort=$savedPort
 $profile=$info.profile
 if($profile -notmatch '^Agent115-[a-f0-9]{32}$'){throw 'Invalid profile'}
 $Seed=[string]$info.seed
 if($Seed -cnotmatch '\A[0-9A-HJ-NP-Z]{1,12}\z'){throw 'Invalid saved session seed.'}
 $policy=if($null -eq $info.start_policy){'legacy-default'}else{[string]$info.start_policy}
 if($policy -cnotin @('legacy-default','legacy-first-visit','standard-discovered-v1')){throw 'Unknown opening policy.'}
 $Character=$info.character
}else{
 if(Test-Path -LiteralPath $meta){throw 'Session already exists. Extract a fresh copy for another run.'}
 $profile='Agent115-'+[guid]::NewGuid().ToString('N')
}
$runtime=Join-Path (Split-Path (Split-Path $steamGame)) "STS2Play-Isolated\$profile"
if($ContinueIsolated -and !(Test-Path -LiteralPath "$runtime\mods\Sts2ModelPlayer")){throw 'Original runtime unavailable.'}
$exe=Join-Path $runtime 'SlayTheSpire2.exe'
$saveRoot = Join-Path $env:APPDATA "$profile\default\1"
$activeSaves = Join-Path $saveRoot 'modded\profile1\saves'
$continueSave = Join-Path $activeSaves 'current_run.save'
if ($ContinueIsolated -and !(Test-Path -LiteralPath $continueSave -PathType Leaf)) {
    throw 'There is no active save in this isolated test folder'
}
if($CheckOnly){Write-Output "OK: $version, session metadata, runtime and original save exist. Loaded mods and seed are checked on launch.";return}
if(Test-Path -LiteralPath "$client\stop-test"){throw 'Rename the client/stop-test marker before resuming.'}
if (!$ContinueIsolated -and ((Test-Path -LiteralPath $continueSave) -or (Test-Path -LiteralPath (Join-Path $client 'manual-trajectory.jsonl')))) {
    throw 'This run folder already has a save or a trajectory. Preserve it before starting another run.'
}
if (Get-NetTCPConnection -LocalPort $BridgePort -State Listen -ErrorAction SilentlyContinue) { throw "Playtest bridge port $BridgePort is already in use" }
New-Item -ItemType Directory -Path $runtime, $activeSaves -Force | Out-Null
foreach ($file in Get-ChildItem -LiteralPath $steamGame -File | Where-Object Extension -in '.exe','.dll','.pck') {
    $destination = Join-Path $runtime $file.Name
    if (!(Test-Path -LiteralPath $destination)) {
        New-PlayRuntimeLink $file $destination (Join-Path (Split-Path $runtime) '.links')
    }
}
$data = 'data_sts2_windows_x86_64'
if (!(Test-Path -LiteralPath (Join-Path $runtime $data))) {
    New-Item -ItemType Junction -Path (Join-Path $runtime $data) -Target (Join-Path $steamGame $data) | Out-Null
}
Copy-Item -LiteralPath (Join-Path $steamGame 'release_info.json') -Destination $runtime -Force

if(!$ContinueIsolated){
    $modRoot=New-Item -ItemType Directory -Path "$runtime/mods" -Force
    foreach($mod in $mods){Copy-Item -LiteralPath $mod.FullName -Destination $modRoot.FullName -Recurse}
}
$dir=New-Item -ItemType Directory "$runtime\mods\Sts2ModelPlayer" -Force
Copy-Item -LiteralPath "$PSScriptRoot\mods\Sts2ModelPlayer\Sts2ModelPlayer.json","$PSScriptRoot\mods\Sts2ModelPlayer\Sts2ModelPlayer.dll" -Destination $dir
'{"language":"zhs","mod_settings":{"mods_enabled":true},"seen_ea_disclaimer":true,"fullscreen":false,"window_size":{"X":1280,"Y":720}}' | Set-Content -LiteralPath (Join-Path $saveRoot 'settings.save') -Encoding utf8NoBOM
@('[application]','config/use_custom_user_dir=true',('config/custom_user_dir_name="{0}"' -f $profile),'','[threading]','worker_pool/max_threads=2') | Set-Content -LiteralPath (Join-Path $runtime 'override.cfg') -Encoding utf8NoBOM
$log = Join-Path $client 'trial.log'
$argsForGame = @('--force-steam','off','--log-file',('"{0}"' -f $log),'--rendering-method','gl_compatibility','--max-fps','30','--windowed','--resolution','1280x720')
if ($ContinueIsolated) { $argsForGame += '--agent-a10-resume' }
else {
    $argsForGame += '--agent-a10'
    if($explicitSeed){$argsForGame += "--fullrun-seed=$Seed"}
}
if ($Headless) { $argsForGame += @('--headless','--time-scale','4') }
if ($LiteAtlases) { $argsForGame += '--agent-lite-atlases' }
$stop = Join-Path $client 'stop-test'
$gameEnv = @{ STS2_PLAY_CHARACTER=$Character; STS2_MODEL_PLAYER_PORT="$BridgePort"; STS2_MODEL_PLAYER_MIN_INTERVAL_MS='0' }
$gameEnv.STS2_PLAY_EFFECT_PANEL=$EffectChoicePanel
$gameEnv.STS2_PLAY_PROFILE=$profile
$gameEnv.STS2_PLAY_OPENING=$policy
if ($LowMemory) {
    $gameEnv.DOTNET_gcServer='0'
    $gameEnv.DOTNET_GCConserveMemory='7'
    $gameEnv.DOTNET_PROCESSOR_COUNT='2'
}
$slOwner = Join-Path $client '.sl-owner.json'
$slRequest = Join-Path $client '.sl-request.json'
$slError = Join-Path $client '.sl-error.json'
$slTool = Join-Path $client 'tactical.py'
if ($AllowTacticalReload) {
    if (!(Test-Path -LiteralPath $slTool -PathType Leaf)) { throw 'Missing client/tactical.py' }
    foreach ($path in @($slOwner,$slRequest,$slError)) {
        if (Test-Path -LiteralPath $path) { throw 'Previous reload state exists. Check the prior launcher and archive it first.' }
    }
    if($ContinueIsolated){$originalSession = (Get-FileHash -LiteralPath $meta -Algorithm SHA256).Hash.ToLowerInvariant()}
}
$deadline = [DateTime]::UtcNow.AddMinutes(150)
do {
    $accepted = $null
    if (Test-Path -LiteralPath $stop) { break }
    $resuming = $argsForGame -contains '--agent-a10-resume'
    $launchId = [guid]::NewGuid().ToString('N')
    $gameEnv.STS2_PLAY_START_ID=$launchId
    $receipt=Join-Path $env:APPDATA "$profile\sts2-play-$launchId.json"
    $started = Start-Process -FilePath $exe -WorkingDirectory $runtime -ArgumentList $argsForGame -Environment $gameEnv -WindowStyle $(if ($Headless) { "Hidden" } else { "Normal" }) -RedirectStandardOutput (Join-Path $client 'stdout.log') -RedirectStandardError (Join-Path $client 'stderr.log') -PassThru
    try {
        $started.PriorityClass='BelowNormal'
        # Read the real single-player RunStarted identity. A save/SL must never re-roll the seed.
        $startLimit=[DateTime]::UtcNow.AddSeconds(120)
        while(!(Test-Path -LiteralPath $receipt -PathType Leaf)){
            if(Test-Path -LiteralPath $stop){break}
            if($started.HasExited -or (Test-Path -LiteralPath "$receipt.error") -or [DateTime]::UtcNow -ge $startLimit){
                throw 'Game did not confirm the isolated A10 start. Check client/trial.log before retrying.'
            }
            Start-Sleep -Milliseconds 100
        }
        if(Test-Path -LiteralPath $stop){break}
        $actual=Get-Content -LiteralPath $receipt -Raw|ConvertFrom-Json
        if($actual.pid -ne $started.Id -or $actual.profile -cne $profile -or $actual.resume -ne $resuming -or
           $actual.character -ne $Character -or $actual.ascension -ne 10 -or !$actual.standard -or
           $actual.policy -cne $policy -or !$actual.first_act -or $actual.seed -cnotmatch '\A[0-9A-HJ-NP-Z]{1,12}\z' -or
           (($resuming -or $explicitSeed) -and $actual.seed -cne $Seed) -or
           (!$resuming -and !$explicitSeed -and $actual.seed.Length -ne 12)){
            throw 'Native launch identity differs from the requested session.'
        }
        if(!$resuming){
            $Seed=$actual.seed
            $info=[ordered]@{profile=$profile;seed=$Seed;character=$actual.character;bridge_port=$BridgePort
                game_version=$version;ascension=10;start_policy=$policy;first_act=$actual.first_act
                seed_source=$(if($explicitSeed){'specified'}else{'native'});mods=$actual.mods
                wongo_start=$actual.wongo_start;tutorial=$actual.tutorial;bosses_seen=$actual.bosses_seen}
            if($EffectChoicePanel){$info.effect_choice_panel=$EffectChoicePanel}
            $pending=Join-Path $client ".session-$launchId.tmp"
            $info|ConvertTo-Json -Depth 5|Set-Content -LiteralPath $pending -Encoding utf8NoBOM
            [IO.File]::Move($pending,$meta)
            if($AllowTacticalReload){$originalSession=(Get-FileHash -LiteralPath $meta -Algorithm SHA256).Hash.ToLowerInvariant()}
        }else{
            if($info.first_act -and $actual.first_act -cne $info.first_act){
                throw 'Native save has a different first act.'
            }
            Assert-PlayResumeMods $info.mods $actual.mods
        }
        Remove-Item -LiteralPath $receipt
        Write-Output "A10 $Character seed=$Seed act1=$($actual.first_act) policy=$policy"
        Set-Content -LiteralPath (Join-Path $client 'pid.txt') -Value $started.Id -Encoding ascii
        $started.Id
        if ($AllowTacticalReload) {
            $identity = @{pid=$started.Id; launch=$launchId; session=$originalSession}
            $ownerTemp = Join-Path $client ".sl-$launchId.tmp"
            $identity | ConvertTo-Json -Compress | Set-Content -LiteralPath $ownerTemp -Encoding utf8NoBOM
            [IO.File]::Move($ownerTemp,$slOwner)
        }
        $waitMs = if ($AllowTacticalReload) { 500 } else { 2000 }
        $declined = $false
        while (!$started.WaitForExit($waitMs) -and !(Test-Path -LiteralPath $stop)) {
            if ([DateTime]::UtcNow -ge $deadline) { throw 'The isolated playtest reached its time limit' }
            if ($AllowTacticalReload -and !$declined -and (Test-Path -LiteralPath $slRequest -PathType Leaf)) {
                # Validate before closing anything. A rejected request keeps this game running.
                try {
                    $digest = & python -X utf8 -B $slTool verify $started.Id $launchId
                    if ($LASTEXITCODE -or $digest -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid reload request' }
                    if ($started.HasExited -or (Test-Path -LiteralPath $stop)) { break }
                    $accepted = $digest
                    break
                } catch {
                    $declined = $true
                    Write-Warning "Reload declined. Current game unchanged. $_"
                    '{"phase":"declined"}' | Set-Content -LiteralPath $slError -Encoding utf8NoBOM -ErrorAction Continue
                }
            }
        }
    } finally {
        if (!$started.HasExited -and (!$started.CloseMainWindow() -or !$started.WaitForExit(6000))) {
            $started.Kill()
            if (!$started.WaitForExit(5000)) { throw 'The isolated game did not exit' }
        }
        # Timed WaitForExit can return before the two redirected log streams finish draining.
        $started.WaitForExit()
        $gamePid=$started.Id
        "Game $gamePid exited with code $($started.ExitCode)"
        $started.Dispose()
    }
    if (!$accepted -or (Test-Path -LiteralPath $stop)) { break }
    try {
        # Only the Process object returned by this launcher has been stopped.
        # Keep its exact executable, mods, port, environment and original deadline.
        $archive = & python -X utf8 -B $slTool archive $gamePid $launchId $accepted
        if ($LASTEXITCODE -or $archive -cnotmatch '^sl-[0-9]+$') { throw 'Reload archive verification failed' }
        if ([DateTime]::UtcNow -ge $deadline) { throw 'Playtest expired during reload' }
        if (!(Test-Path -LiteralPath $continueSave -PathType Leaf)) { throw 'No native save' }
        if (Get-NetTCPConnection -LocalPort $BridgePort -State Listen -ErrorAction SilentlyContinue) {
            throw 'Bridge port still occupied'
        }
        $argsForGame = @($argsForGame | Where-Object { $_ -ne '--agent-a10' -and $_ -ne '--agent-a10-resume' -and $_ -notlike '--fullrun-seed=*' })
        $argsForGame += '--agent-a10-resume'
        Write-Output "Resuming isolated game after $archive"
    } catch {
        '{"phase":"stopped"}' | Set-Content -LiteralPath $slError -Encoding utf8NoBOM -ErrorAction Continue
        throw
    }
} while ($true)
