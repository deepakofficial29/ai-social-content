<#
.SYNOPSIS
    Runs the full verified real-media evaluation dataset.

.DESCRIPTION
    Iterates through all verified samples in the real evaluation dataset, running
    media understanding, evidence construction, caption generation, grounding,
    and quality metrics for each sample, persisting results to the database.

.PARAMETER Provider
    Optional. The AI provider to evaluate: 'mock', 'gemini', or 'openai'. Defaults to 'mock'.

.PARAMETER Live
    Optional switch. Enables live paid API calls to the selected provider. Requires valid API keys.

.PARAMETER ModelId
    Optional. Specific model override (e.g. 'gemini-2.0-flash', 'gpt-4o-mini').

.PARAMETER DatasetPath
    Optional. Path to a custom real evaluation dataset JSON file.

.EXAMPLE
    .\scripts\run_real_evaluation.ps1 -Provider "mock"
    .\scripts\run_real_evaluation.ps1 -Provider "gemini" -Live
#>

param(
    [Parameter(Mandatory = $false, Position = 0)]
    [ValidateSet("mock", "gemini", "openai", "hf-hosted", "hf-local", "open-source", "huggingface")]
    [string]$Provider = "mock",

    [Parameter(Mandatory = $false)]
    [switch]$Live,

    [Parameter(Mandatory = $false)]
    [string]$ModelId,

    [Parameter(Mandatory = $false)]
    [string]$DatasetPath
)

$ErrorActionPreference = "Stop"

# Resolve DatasetPath relative to caller's current directory before changing location
if ($DatasetPath -and (Test-Path $DatasetPath)) {
    $DatasetPath = (Resolve-Path $DatasetPath).Path
}

Set-Location (Split-Path -Parent $PSScriptRoot)

$argsList = @("-m", "app.evaluation.real_runner", "--provider", $Provider)

if ($Live) {
    $argsList += "--live"
}

if ($ModelId) {
    $argsList += @("--model-id", $ModelId)
}

if ($DatasetPath) {
    $argsList += @("--dataset-path", $DatasetPath)
}

& .\.venv\Scripts\python.exe $argsList
