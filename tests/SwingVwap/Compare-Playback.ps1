# Compare overlapping, completed sessions of two independent annual Playback101 runs.
# Speeds are supplied by the operator. The CSV has no speed field.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$MaxLog,
    [Parameter(Mandatory)][string]$ControlLog,
    [string]$Through = '2026-01-05'
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$null = [datetime]::ParseExact($Through, 'yyyy-MM-dd', [cultureinfo]::InvariantCulture)

function Read-ReplaySample([string]$Path) {
    if ([IO.Path]::GetFileName($Path) -notmatch '^V6E2-(\d\d-\d\d)-') { throw "Keep the original V6E2 filename for $Path" }
    $expiry = $Matches[1]
    $rows = @(Import-Csv -LiteralPath $Path)
    if (!$rows.Count -or $rows[0].Event -ne 'Armed' -or $rows[0].Detail -notmatch ' mode=Playback101 .* study=([\w-]+) next=(\d{8}) ') {
        throw "Expected a named, armed annual run in $Path"
    }
    $id = $Matches[1]
    $next = [datetime]::ParseExact($Matches[2], 'yyyyMMdd', [cultureinfo]::InvariantCulture).ToString('yyyy-MM-dd')
    $settings = $rows[0].Detail -replace ' study=[\w-]+ ', ' '
    $days = [ordered]@{}
    $current = ''
    $checkpoint = ''
    $last = ''
    foreach ($row in ($rows | Select-Object -Skip 1)) {
        $date = $row.TimeET.Substring(0,10)
        if ($date -gt $Through) { break }
        if ($row.Event -eq 'Terminated') { continue }
        if ($row.Event -in 'Halt','Gap','Observe','Preview','Armed') { throw "$date $($row.Event) $($row.Detail) in $Path" }
        if ($row.Event -eq 'Session') {
            if ($current -or $date -ne $next -or $days.Contains($date)) { throw "Missing, incomplete or duplicate session near $date in $Path" }
            $current = $date
            $days[$date] = [Collections.Generic.List[string]]::new()
        }
        if ($current -ne $date) { throw "Unexpected event outside session on $date in $Path" }
        if ($row.Event -eq 'Checkpoint') {
            if ($checkpoint) { throw "Duplicate checkpoint on $date in $Path" }
            $checkpoint = $row.Detail
        }
        if ($row.Event -eq 'Close') {
            if (!$checkpoint -or $row.Detail -notmatch '^Gap=False Minutes=540 LateNQ=\d+ LateMNQ=\d+$') {
                throw "Unverified close on $date in $Path"
            }
            if ($checkpoint -match '^Next (\d{4}-\d\d-\d\d) MNQ ') { $next = $Matches[1] }
            elseif ($checkpoint -eq 'Complete') { $next = '' }
            else { throw "Invalid checkpoint on $date in $Path" }
            $last = $date
            $checkpoint = ''
            $current = ''
        }
        $days[$date].Add("$($row.TimeET) $($row.Event) $($row.Detail) $($row.Net) $($row.BestClose) $($row.RemainingAtFlat)")
    }
    if ($last -ne $Through -or $current) { throw "Need a complete flat checkpoint and close through $Through in $Path" }
    return @{Id=$id; Settings=$settings; Expiry=$expiry; Days=$days}
}
$fast = Read-ReplaySample $MaxLog
$slow = Read-ReplaySample $ControlLog
if ($fast.Id -eq $slow.Id) { throw 'Use a fresh, independent annual study ID for the control.' }
if ($fast.Settings -cne $slow.Settings -or $fast.Expiry -ne $slow.Expiry) { throw 'Different build, expiry, start or settings.' }
if (($fast.Days.Keys -join ',') -ne ($slow.Days.Keys -join ',')) { throw 'Session coverage differs.' }
$differences = 0
$fills = 0
foreach ($date in $fast.Days.Keys) {
    $a = $fast.Days[$date]
    $b = $slow.Days[$date]
    $fills += @($a | Where-Object { $_ -match '^[\d-]+ [\d:.]+ Fill ' }).Count
    for ($i=0; $i -lt [Math]::Max($a.Count,$b.Count); $i++) {
        $left = if ($i -lt $a.Count) { $a[$i] } else { '<missing>' }
        $right = if ($i -lt $b.Count) { $b[$i] } else { '<missing>' }
        if ($left -cne $right) {
            Write-Warning "First difference on $date at event $($i+1). Max [$left] Control [$right]"
            $differences++
            break
        }
    }
}
if ($differences) { throw "Review $differences differing session(s). Event order or timestamps alone may differ." }
if (!$fills) { throw 'No executions to compare in this sample.' }
"Identical logged events across $($fast.Days.Count) complete session(s), $fills fills through $Through. This only tests the sampled playback."
