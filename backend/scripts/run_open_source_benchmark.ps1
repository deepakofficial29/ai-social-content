<#
.SYNOPSIS
    Runs the Open-Source / Hugging Face Multimodal AI Evaluation Benchmark.

.DESCRIPTION
    Executes real-media evaluation using open-source / open-weight models (Qwen2-VL,
    Qwen2.5-Instruct, SmolVLM, Whisper, etc.) via hosted API or local execution.

.PARAMETER Provider
    The open-source provider adapter to evaluate: 'hf-hosted', 'hf-local', 'open-source', or 'mock'. Defaults to 'hf-hosted'.

.PARAMETER SampleId
    Optional single sample identifier to evaluate (e.g. 'REAL_IMG_001'). If omitted, runs all verified samples.

.PARAMETER Live
    Optional switch. Enables live execution using Hugging Face API or local weights.

.PARAMETER ModelId
    Optional model override (e.g. 'Qwen/Qwen2.5-1.5B-Instruct', 'HuggingFaceTB/SmolVLM-Instruct').

.PARAMETER DatasetPath
    Optional path to real evaluation dataset JSON.

.EXAMPLE
    .\scripts\run_open_source_benchmark.ps1 -Provider "hf-hosted" -SampleId "REAL_IMG_001" -Live
    .\scripts\run_open_source_benchmark.ps1 -Provider "hf-local" -SampleId "REAL_IMG_001"
#>

param(
    [Parameter(Mandatory = $false, Position = 0)]
    [ValidateSet("hf-hosted", "hf-local", "open-source", "huggingface", "mock")]
    [string]$Provider = "hf-hosted",

    [Parameter(Mandatory = $false)]
    [string]$SampleId,

    [Parameter(Mandatory = $false)]
    [switch]$Live,

    [Parameter(Mandatory = $false)]
    [string]$ModelId,

    [Parameter(Mandatory = $false)]
    [string]$DatasetPath
)

$ErrorActionPreference = "Stop"

if ($DatasetPath -and (Test-Path $DatasetPath)) {
    $DatasetPath = (Resolve-Path $DatasetPath).Path
}

Set-Location (Split-Path -Parent $PSScriptRoot)

$pyArgs = @("-m", "app.evaluation.real_runner", "--provider", $Provider)

if ($Live) {
    $pyArgs += "--live"
}

if ($SampleId) {
    $pyArgs += @("--sample-id", $SampleId)
}

if ($ModelId) {
    $pyArgs += @("--model-id", $ModelId)
}

if ($DatasetPath) {
    $pyArgs += @("--dataset-path", $DatasetPath)
}

Write-Host "Running Open-Source Benchmark: Provider=$Provider (Live=$Live) Model=$ModelId" -ForegroundColor Cyan
& .\.venv\Scripts\python.exe @pyArgs
