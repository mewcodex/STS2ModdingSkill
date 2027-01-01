"""Exercise the shipped PowerShell argument checks. Never launch a game or touch a real save."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


@unittest.skipUnless(shutil.which("pwsh"), "PowerShell 7.4+ is needed for the launcher")
class SeededStart(unittest.TestCase):
    def test_seed_policy_and_rejected_inputs(self):
        source = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            game = root / "dummy game"
            for file in (game / "SlayTheSpire2.exe", game / "data_sts2_windows_x86_64/sts2.dll",
                         root / "mods/Sts2ModelPlayer/Sts2ModelPlayer.dll",
                         root / "mods/Sts2ModelPlayer/Sts2ModelPlayer.json"):
                file.parent.mkdir(parents=True, exist_ok=True)
                file.touch()
            (game / "release_info.json").write_text(json.dumps({"version": "v0.115.0"}))
            shutil.copyfile(source / "Start-Play.ps1", root / "Start-Play.ps1")
            program = r"""
$ErrorActionPreference='Stop'
if($PSVersionTable.PSVersion -lt [version]'7.4'){exit 77}
function Test-SeedPolicy([hashtable]$Options,[string]$Expected,[string]$Mode){
    . ./Start-Play.ps1 -CheckOnly -GameDir './dummy game' @Options
    if($Seed -cne $Expected -or $policy -cne $Mode){throw "Wrong seed or policy: $Seed / $policy"}
}
function Test-SeedRejection([hashtable]$Options,[string]$Reason){
    try { & ./Start-Play.ps1 -CheckOnly -GameDir './dummy game' @Options }
    catch {
        if($_.Exception.Message.Contains($Reason)){return}
        throw
    }
    throw 'Accepted an invalid launch'
}
Test-SeedPolicy @{} '' 'standard-discovered-v1'
Test-SeedPolicy @{Seed=' 0oIab34x '} '001AB34X' 'standard-discovered-v1'
Test-SeedPolicy @{Seed='ABCDEFGH'} 'ABCDEFGH' 'standard-discovered-v1'
Test-SeedPolicy @{Seed='ABCDEFGH'; LegacyDefaultActs=$true} 'ABCDEFGH' 'legacy-default'
Test-SeedPolicy @{Seed='01234567'; LegacyFirstVisit=$true} '01234567' 'legacy-first-visit'
Test-SeedPolicy @{Seed='0123456789AB'} '0123456789AB' 'standard-discovered-v1'
foreach($invalid in @('',' ','too long','A=B','0123456789ABC','a-b','abc!')){
    Test-SeedRejection @{Seed=$invalid} '1-12'
}
Test-SeedRejection @{LegacyDefaultActs=$true} 'requires -Seed'
Test-SeedRejection @{LegacyFirstVisit=$true} 'requires -Seed'
Test-SeedRejection @{LegacyFirstVisit=$true; LegacyDefaultActs=$true; Seed='ABC'} 'only one'
Test-SeedRejection @{ContinueIsolated=$true; LegacyFirstVisit=$true} 'native save'
Test-SeedRejection @{ContinueIsolated=$true; Seed='ABC'} 'native save'
Test-SeedRejection @{ContinueIsolated=$true; LegacyDefaultActs=$true} 'native save'
Test-SeedRejection @{ContinueIsolated=$true} 'Missing original'
. ./Start-Play.ps1 -CheckOnly -GameDir './dummy game'
$original = @(@{id='Dependency';version='1'},@{id='Sts2ModelPlayer';version='old'},@{id='Hero';version='2'})
$updated = @($original[0],@{id='Sts2ModelPlayer';version='new'},$original[2])
Assert-PlayResumeMods $original $updated
Assert-PlayResumeMods $null $updated
function Test-ModRejection($Changed){
    try { Assert-PlayResumeMods $original $Changed }
    catch {
        if($_.Exception.Message.StartsWith('Loaded mod')){return}
        throw
    }
    throw 'Missing, reordered or changed mod was accepted'
}
Test-ModRejection @($updated[0],$updated[1])
Test-ModRejection @($updated[2],$updated[1],$updated[0])
Test-ModRejection @($updated[0],$updated[1],@{id='Hero';version='3'})
Test-ModRejection @($updated[0],$updated[1],@{id='Other';version='2'})
"""
            result = subprocess.run(["pwsh", "-NoLogo", "-NonInteractive", "-Command", program],
                                    cwd=root, capture_output=True, timeout=60)
            if result.returncode == 77:
                self.skipTest("PowerShell before 7.4")
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
            self.assertFalse((root / "client/session.json").exists())
