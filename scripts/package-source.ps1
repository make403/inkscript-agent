param(
  [string]$Version = ""
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$packagePath = Join-Path $root "package.json"
$packageJson = Get-Content -LiteralPath $packagePath -Raw -Encoding UTF8 | ConvertFrom-Json

if (-not $Version) {
  $Version = [string]$packageJson.version
}
if (-not $Version) {
  throw "Package version is empty"
}

function Get-Sha256Hex {
  param([string]$Path)
  $sha = [System.Security.Cryptography.SHA256]::Create()
  $stream = [System.IO.File]::OpenRead($Path)
  try {
    $hash = $sha.ComputeHash($stream)
    return (($hash | ForEach-Object { $_.ToString("x2") }) -join "").ToUpperInvariant()
  } finally {
    $stream.Dispose()
    $sha.Dispose()
  }
}

$outputDir = Join-Path $root "release-source"
$null = New-Item -ItemType Directory -Path $outputDir -Force
$stagingRoot = Join-Path ([System.IO.Path]::GetTempPath()) (
  "inkscript-source-$Version-" + [Guid]::NewGuid().ToString("N")
)
$null = New-Item -ItemType Directory -Path $stagingRoot -Force

try {
  $directories = @(
    "electron",
    "server",
    "renderer\src",
    "presets",
    "scripts",
    "skills",
    "resources"
  )
  foreach ($relative in $directories) {
    $source = Join-Path $root $relative
    if (-not (Test-Path -LiteralPath $source)) {
      throw "Required source directory is missing: $relative"
    }
    $destination = Join-Path $stagingRoot $relative
    $parent = Split-Path -Parent $destination
    $null = New-Item -ItemType Directory -Path $parent -Force
    Copy-Item -LiteralPath $source -Destination $destination -Recurse -Force
  }

  $rootFiles = @(
    ".gitignore",
    "package.json",
    "package-lock.json",
    "vite.config.mjs",
    "README.md",
    "CHANGELOG.md",
    "DEVELOPER_GUIDE.md"
  )
  foreach ($name in $rootFiles) {
    $source = Join-Path $root $name
    if (Test-Path -LiteralPath $source) {
      Copy-Item -LiteralPath $source -Destination (Join-Path $stagingRoot $name) -Force
    }
  }

  $docFiles = @(
    "InkScript 墨剧工坊产品需求文档V1.md",
    "InkScript 墨剧工坊技术架构总纲V2.md",
    "Agent工具接入清单V1.md",
    "代码签名配置.md"
  )
  $stagingDocs = Join-Path $stagingRoot "docs"
  $null = New-Item -ItemType Directory -Path $stagingDocs -Force
  foreach ($name in $docFiles) {
    $source = Join-Path (Join-Path $root "docs") $name
    if (Test-Path -LiteralPath $source) {
      Copy-Item -LiteralPath $source -Destination (Join-Path $stagingDocs $name) -Force
    }
  }

  Get-ChildItem -LiteralPath $stagingRoot -Recurse -Directory |
    Where-Object { $_.Name -in @("__pycache__", ".cache") } |
    Sort-Object { $_.FullName.Length } -Descending |
    ForEach-Object {
      if ([System.IO.Directory]::Exists($_.FullName)) {
        [System.IO.Directory]::Delete($_.FullName, $true)
      }
    }

  $manifest = @(
    "InkScript 墨剧工坊源码包",
    "版本: $Version",
    "生成时间: $((Get-Date).ToString('yyyy-MM-dd HH:mm:ss'))",
    "",
    "已排除: node_modules, release, release-test, release-source, renderer/dist,",
    "logs, log, artifacts, 数据库, 运行配置, 截图和 .smoke-* 测试目录。"
  ) -join [Environment]::NewLine
  Set-Content -LiteralPath (Join-Path $stagingRoot "SOURCE_PACKAGE_INFO.txt") -Value $manifest -Encoding UTF8

  $archiveName = "InkScript 墨剧工坊-源码-v$Version.zip"
  $archivePath = Join-Path $outputDir $archiveName
  Compress-Archive -LiteralPath (Get-ChildItem -LiteralPath $stagingRoot -Force | Select-Object -ExpandProperty FullName) `
    -DestinationPath $archivePath -CompressionLevel Optimal -Force

  $archive = Get-Item -LiteralPath $archivePath
  [pscustomobject]@{
    Version = $Version
    Archive = $archive.FullName
    SizeMB = [math]::Round($archive.Length / 1MB, 2)
    Sha256 = (Get-Sha256Hex -Path $archive.FullName)
  } | Format-List
} finally {
  $tempRoot = [System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath())
  $resolvedStage = [System.IO.Path]::GetFullPath($stagingRoot)
  if (
    $resolvedStage.StartsWith($tempRoot, [System.StringComparison]::OrdinalIgnoreCase) -and
    (Split-Path -Leaf $resolvedStage).StartsWith("inkscript-source-") -and
    [System.IO.Directory]::Exists($resolvedStage)
  ) {
    [System.IO.Directory]::Delete($resolvedStage, $true)
  }
}
