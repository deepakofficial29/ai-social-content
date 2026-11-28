<#
.SYNOPSIS
    Compares two or more evaluation runs across providers.

.DESCRIPTION
    Performs deep cross-provider comparison across grounding rate, hallucination rate,
    semantic relevance, context relevance, instruction adherence, human review scores,
    latency, and token usage for identical samples.

.PARAMETER RunIds
    Required array. List of two or more evaluation run IDs to compare.

.EXAMPLE
    .\scripts\compare_providers.ps1 -RunIds "7fa30b5c-...", "8db41c6d-..."
    .\scripts\compare_providers.ps1 "7fa30b5c-..." "8db41c6d-..."
#>

param(
    [Parameter(Mandatory = $true, Position = 0, ValueFromRemainingArguments = $true)]
    [string[]]$RunIds
)

$ErrorActionPreference = "Stop"

# Clean any commas or whitespace from arguments
$cleanedRunIds = @($RunIds | ForEach-Object { $_.Trim().TrimEnd(',') } | Where-Object { $_ -ne "" })

if ($cleanedRunIds.Count -lt 2) {
    Write-Error "Comparison requires at least two evaluation run IDs."
    exit 1
}

Set-Location (Split-Path -Parent $PSScriptRoot)

$argsList = @("-m", "app.evaluation.real_runner", "--compare") + $cleanedRunIds

& .\.venv\Scripts\python.exe $argsList
