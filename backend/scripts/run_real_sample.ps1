<#
.SYNOPSIS
    Runs a single real-media evaluation sample through the multimodal pipeline.

.DESCRIPTION
    Executes an end-to-end evaluation for exactly one sample in the verified real dataset.
    Connects real fixture loading, deep inspection, media understanding, unified evidence,
    caption generation, grounding validation, quality evaluation, and database persistence.

.PARAMETER SampleId
    Required. The unique sample identifier (e.g. 'REAL_IMG_001').

.PARAMETER Provider
    Optional. The AI provider to evaluate: 'mock', 'gemini', or 'openai'. Defaults to 'mock'.

.PARAMETER Live
    Optional switch. Enables live paid API calls to the selected provider. Requires valid API keys.

.PARAMETER ModelId
    Optional. Specific model override (e.g. 'gemini-2.0-flash', 'gpt-4o-mini').

.PARAMETER DisableVariants
    Optional switch. When set, generates exactly 1 variant instead of multiple variants.

.PARAMETER DatasetPath
    Optional. Path to a custom real evaluation dataset JSON file.

.EXAMPLE
    .\scripts\run_real_sample.ps1 -SampleId "REAL_IMG_001" -Provider "mock"
    .\scripts\run_real_sample.ps1 -SampleId "REAL_IMG_001" -Provider "gemini" -Live
#>

param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string]$SampleId,

    [Parameter(Mandatory = $false, Position = 1)]
    [ValidateSet("mock", "gemini", "openai", "hf-hosted", "hf-local", "open-source", "huggingface")]
    [string]$Provider = "mock",

    [Parameter(Mandatory = $false)]
    [switch]$Live,

    [Parameter(Mandatory = $false)]
    [string]$ModelId,

    [Parameter(Mandatory = $false)]
    [switch]$DisableVariants,

    [Parameter(Mandatory = $false)]
    [string]$DatasetPath
)

$ErrorActionPreference = "Stop"

# Resolve DatasetPath relative to caller's current directory before changing location
if ($DatasetPath -and (Test-Path $DatasetPath)) {
    $DatasetPath = (Resolve-Path $DatasetPath).Path
}

Set-Location (Split-Path -Parent $PSScriptRoot)

$argsList = @("-m", "app.evaluation.real_runner", "--sample-id", $SampleId, "--provider", $Provider)

if ($Live) {
    $argsList += "--live"
}

if ($ModelId) {
    $argsList += @("--model-id", $ModelId)
}

if ($DisableVariants) {
    $argsList += "--disable-variants"
}

if ($DatasetPath) {
    $argsList += @("--dataset-path", $DatasetPath)
}

& .\.venv\Scripts\python.exe $argsList
