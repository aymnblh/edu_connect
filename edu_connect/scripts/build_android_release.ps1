param(
    [string]$DartDefineFile = "config/production.json"
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Push-Location $ProjectRoot
try {
$AabPath = "build/app/outputs/bundle/release/app-release.aab"

function Fail($Message) {
    Write-Error $Message
    exit 1
}

if (!(Test-Path $DartDefineFile)) {
    Fail "$DartDefineFile missing. Copy config/production.example.json to config/production.json and update it."
}
if (!(Test-Path "android/key.properties")) {
    Fail "android/key.properties missing. Copy android/key.properties.example."
}
if (!(Test-Path "android/app/upload-keystore.jks")) {
    Fail "android/app/upload-keystore.jks missing. Generate the upload keystore."
}
if ((Get-Content "android/key.properties" -Raw) -match "REPLACE_WITH_") {
    Fail "android/key.properties still contains placeholder values."
}

Write-Host "[INFO] Using Dart defines: $DartDefineFile"
flutter pub get
dart run tool/validate_mobile_config.dart $DartDefineFile
flutter analyze --no-pub
flutter test --no-pub
flutter build appbundle --release --no-pub --obfuscate --split-debug-info=build/debug-info --dart-define-from-file="$DartDefineFile"

if (!(Test-Path $AabPath)) {
    Fail "AAB not found at $AabPath"
}

Write-Host "[INFO] Android production AAB ready: $AabPath"
} finally {
    Pop-Location
}
