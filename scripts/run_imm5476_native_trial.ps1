# Run the native .NET XFA experiment with an official blank downloaded
# yourself from IRCC in a normal Windows browser. No client data.
# Example:
#   .\scripts\run_imm5476_native_trial.ps1 -OfficialBlank C:\IRCC\imm5476e.pdf
param(
    [string]$OfficialBlank = "",
    [string]$OutputDirectory = ""
)

$ErrorActionPreference = "Stop"
$expected = "aca5c476b93d1c496b1afbc2cfe843499e852e31dcf0c192153bd01f8d6c56c4"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$project = Join-Path $projectRoot "experiments\AsposeXfaTrial\AsposeXfaTrial.csproj"
$checker = Join-Path $projectRoot "scripts\verify_xfa_trial_readback.py"

if ([string]::IsNullOrWhiteSpace($OfficialBlank)) {
    # Search a bounded set of the user's common folders. Never search all
    # drives, upload the document, or silently substitute another revision.
    $folders = @(
        (Join-Path $HOME "Downloads"),
        (Join-Path $HOME "Desktop"),
        (Join-Path $HOME "Documents"),
        (Join-Path $HOME "OneDrive\Downloads"),
        (Join-Path $HOME "OneDrive\Desktop"),
        (Join-Path $HOME "OneDrive\Documents")
    )
    $verifiedPaths = @()
    foreach ($folder in $folders) {
        if (-not (Test-Path -LiteralPath $folder -PathType Container)) { continue }
        foreach ($item in @(Get-ChildItem -LiteralPath $folder -Filter "imm5476*.pdf" -File -Recurse -ErrorAction SilentlyContinue)) {
            if ($item.Length -gt 12582912) { continue }
            $candidateSha = (Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
            if ($candidateSha -eq $expected) { $verifiedPaths += $item.FullName }
        }
    }
    $verifiedPaths = @($verifiedPaths | Sort-Object -Unique)
    if ($verifiedPaths.Count -eq 0) {
        throw "IRCC_OFFICIAL_BLANK_MISSING: No checksum-matched IMM 5476 found in Downloads/Desktop/Documents or OneDrive. Run with -OfficialBlank followed by the exact PDF path."
    }
    if ($verifiedPaths.Count -gt 1) {
        throw "MULTIPLE_VERIFIED_OFFICIAL_BLANKS: Supply -OfficialBlank with the exact path to select the intended file."
    }
    $OfficialBlank = $verifiedPaths[0]
    Write-Host "Found exact checksum-matched IMM 5476 blank: $OfficialBlank"
}
if (-not (Test-Path -LiteralPath $OfficialBlank -PathType Leaf)) {
    throw "IRCC_OFFICIAL_BLANK_MISSING: File not found at supplied path. Right-click the official PDF and use Copy as path."
}
$source = (Resolve-Path -LiteralPath $OfficialBlank).Path
if ((Get-Item -LiteralPath $source).Length -gt 12582912) {
    throw "OFFICIAL_FIXTURE_TOO_LARGE"
}
$sha = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash.ToLowerInvariant()
if ($sha -ne $expected) {
    throw "OFFICIAL_FIXTURE_SHA256_MISMATCH: the supplied blank is not the pinned IMM 5476 11-2025 PDF."
}
if ([string]::IsNullOrWhiteSpace($OutputDirectory)) {
    $OutputDirectory = Join-Path $env:TEMP ("imm5476-xfa-trial-" + [Guid]::NewGuid().ToString("N"))
}
New-Item -Path $OutputDirectory -ItemType Directory -Force | Out-Null
$folder = (Resolve-Path -LiteralPath $OutputDirectory).Path
if ($source.StartsWith($folder + [IO.Path]::DirectorySeparatorChar,
         [StringComparison]::OrdinalIgnoreCase)) {
    throw "Original official PDF must not be inside the generated output folder"
}
$filled = Join-Path $folder "IMM5476-ASPOSE-NATIVE-FICTIONAL-UNVALIDATED.pdf"
$report = Join-Path $folder "aspose-native-report.json"
$readback = Join-Path $folder "independent-readback.json"
if (Test-Path -LiteralPath $filled) {
    throw "Refusing to overwrite existing trial output"
}
# Check local prerequisites *before* starting the vendor engine. Keep the
# original PDF untouched and produce a clear, actionable diagnostic.
if (-not (Get-Command dotnet -ErrorAction SilentlyContinue)) {
    throw "DOTNET_SDK_MISSING: Install the .NET 8 SDK from dotnet.microsoft.com."
}
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "PYTHON_MISSING: Install Python 3.12 and enable python on PATH."
}
python -c "import pypdf; assert int(pypdf.__version__.split('.')[0]) == 6"
if ($LASTEXITCODE -ne 0) {
    throw "PYPDF_MISSING_OR_UNSUPPORTED: Run python -m pip install 'pypdf>=6,<7' and retry."
}
Write-Host "Exact official IMM5476 source checksum confirmed."
Write-Host "Building Aspose .NET trial; original PDF will not be overwritten."
dotnet restore $project
if ($LASTEXITCODE -ne 0) { throw "ASPOSE_RESTORE_FAILED" }
dotnet build $project --no-restore -c Release
if ($LASTEXITCODE -ne 0) { throw "ASPOSE_BUILD_FAILED" }
dotnet run --no-build --project $project --configuration Release -- $source $filled $report
if ($LASTEXITCODE -ne 0) {
    Write-Warning "Native engine did not produce an independently validated output. See $report"
    exit 2
}
if (-not (Test-Path -LiteralPath $filled -PathType Leaf)) {
    throw "ASPOSE_OUTPUT_MISSING"
}
python $checker --original $source --output $filled --report $readback --expected-input-sha256 $expected --official-imm5476
if ($LASTEXITCODE -ne 0) {
    Write-Warning "XFA or AcroForm readback failed; see $readback"
    exit 2
}
Write-Host "Four-field technical readback PASSED; Adobe Reader, licences and IRCC submission remain UNVERIFIED."
Write-Host "Technical results: $readback"
