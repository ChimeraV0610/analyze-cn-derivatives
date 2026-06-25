param(
  [string]$Date = (Get-Date -Format 'yyyyMMdd'),
  [string]$Cutoff = (Get-Date -Format 'o'),
  [string]$PythonExe = 'C:\Users\rrzu\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe',
  [string]$SkillDir = '',
  [string]$YfinanceDeps = '.\work\yfinance-0.2.66-deps',
  [int]$MaxFutures = 100,
  [int]$OptionExpiries = 1,
  [string]$SentimentResults = '',
  [switch]$InstallYfinance,
  [switch]$SkipYfinance,
  [switch]$SkipRender
)

$ErrorActionPreference = 'Stop'

function Invoke-Step {
  param([string]$Name, [scriptblock]$Body)
  Write-Host ""
  Write-Host "== $Name =="
  & $Body
}

$Root = (Resolve-Path '.').Path
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if ([string]::IsNullOrWhiteSpace($SkillDir)) {
  $RepoSkillDir = (Resolve-Path (Join-Path $ScriptDir '..') -ErrorAction SilentlyContinue)
  if ($RepoSkillDir -and (Test-Path -LiteralPath (Join-Path $RepoSkillDir.Path 'scripts\run_yfinance_daily.py'))) {
    $SkillDir = $RepoSkillDir.Path
  } else {
    $SkillDir = 'C:\Users\rrzu\.codex\skills\analyze-cn-derivatives'
  }
}
$WorkDir = Join-Path $Root 'work'
$OutDir = Join-Path $Root 'outputs'
$DbWork = Join-Path $WorkDir "commodity-derivatives-$Date.db"
$DbOut = Join-Path $OutDir "commodity-derivatives-$Date.db"
$RawDir = Join-Path $WorkDir "yfinance-raw-$Date"
$CacheDir = Join-Path $WorkDir 'yfinance-cache'
$Brief = Join-Path $OutDir "yfinance-baseline-brief-$Date.txt"
$Pending = Join-Path $OutDir "pending-sentiment-batch-$Date.json"
$Template = Join-Path $OutDir "agent-sentiment-results-template-$Date.json"
$Summary = Join-Path $OutDir "agent-sentiment-summary-$Date.json"
$Report = Join-Path $OutDir "commodity-derivatives-daily-$Date.md"
$Pipeline = Join-Path $ScriptDir 'agent_sentiment_pipeline.py'
if (-not (Test-Path -LiteralPath $Pipeline)) {
  $Pipeline = Join-Path $OutDir 'agent_sentiment_pipeline.py'
}
$RunYfinance = Join-Path $SkillDir 'scripts\run_yfinance_daily.py'
$RenderReport = Join-Path $SkillDir 'scripts\render_daily_report.py'

New-Item -ItemType Directory -Force -Path $WorkDir, $OutDir | Out-Null

Invoke-Step 'Check Python and yfinance dependency' {
  if (-not (Test-Path -LiteralPath $PythonExe)) {
    throw "Python executable not found: $PythonExe"
  }
  if (-not (Test-Path -LiteralPath $YfinanceDeps)) {
    if (-not $InstallYfinance) {
      throw "Missing yfinance deps at $YfinanceDeps. Re-run with -InstallYfinance or install yfinance==0.2.66 there."
    }
    & $PythonExe -m pip install 'yfinance==0.2.66' -t $YfinanceDeps
  }
  $env:PYTHONPATH = (Resolve-Path $YfinanceDeps).Path
  & $PythonExe -c "import yfinance; assert hasattr(yfinance, 'Ticker'); print('yfinance=' + yfinance.__version__)"
}

if (-not $SkipYfinance) {
  Invoke-Step 'Run yfinance ingestion and baseline forecast' {
    $env:PYTHONPATH = (Resolve-Path $YfinanceDeps).Path
    $env:AI_SENTIMENT_PROVIDER = 'agent'
    & $PythonExe $RunYfinance `
      --date $Date `
      --db $DbWork `
      --raw-dir $RawDir `
      --out $Brief `
      --max-futures $MaxFutures `
      --cache-dir $CacheDir `
      --option-expiries $OptionExpiries
  }
} else {
  Write-Host "Skipping yfinance ingestion by request."
}

Invoke-Step 'Create pending agent sentiment batch' {
  & $PythonExe $Pipeline pending `
    --date $Date `
    --db $DbWork `
    --out $Pending `
    --template-out $Template `
    --cutoff $Cutoff `
    --max-items 160 `
    --model-identity 'codex-host-agent'
}

if ([string]::IsNullOrWhiteSpace($SentimentResults)) {
  Write-Host ""
  Write-Host "Pending batch created:"
  Write-Host "  $Pending"
  Write-Host "Template created:"
  Write-Host "  $Template"
  Write-Host ""
  Write-Host "Next step: ask the host agent to fill the template results, then rerun with:"
  Write-Host "  .\outputs\run_daily_agent_report.ps1 -Date $Date -Cutoff '$Cutoff' -SkipYfinance -SentimentResults <filled-results.json>"
  exit 0
}

Invoke-Step 'Apply host-agent sentiment results and update forecasts' {
  & $PythonExe $Pipeline apply `
    --date $Date `
    --db $DbWork `
    --results $SentimentResults `
    --summary-json $Summary `
    --cutoff $Cutoff `
    --model-identity 'codex-host-agent' `
    --forecast-model 'agent-codex-yfinance-v1'
}

if (-not $SkipRender) {
  Invoke-Step 'Render Markdown report' {
    & $PythonExe $RenderReport `
      --date $Date `
      --db $DbWork `
      --sentiment-json $Summary `
      --baseline-brief $Brief `
      --out $Report `
      --cutoff $Cutoff
  }
}

Invoke-Step 'Copy final SQLite database to outputs' {
  Copy-Item -LiteralPath $DbWork -Destination $DbOut -Force
}

if (-not $SkipRender) {
  Invoke-Step 'Annotate data sources in Markdown report' {
    & $PythonExe $Pipeline datasource `
      --date $Date `
      --db $DbOut `
      --report $Report `
      --summary-json $Summary `
      --baseline-brief $Brief `
      --cutoff $Cutoff
  }
}

Invoke-Step 'Verify report structure and database counts' {
  if (-not $SkipRender) {
    & $PythonExe $Pipeline verify --date $Date --db $DbOut --report $Report
  }
}

Write-Host ""
Write-Host "Done."
Write-Host "Database: $DbOut"
Write-Host "Report:   $Report"
Write-Host "Summary:  $Summary"
