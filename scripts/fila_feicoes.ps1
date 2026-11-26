# Fila do E42 (PLANO §20): baixa a camada 1 (feições do OSM) das cidades que faltam, uma de cada vez, e gera o
# relatório de cobertura. Feita para rodar sem ninguém olhando (Agendador de Tarefas do Windows); grava o log em
# outputs/fila_feicoes_<data>.log. Cidade que já tem feições é pulada, então pode rodar de novo sem refazer nada.
#
# Uso manual: powershell -ExecutionPolicy Bypass -File scripts\fila_feicoes.ps1

$ErrorActionPreference = "Continue"
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo
Remove-Item Env:VIRTUAL_ENV -ErrorAction SilentlyContinue  # usa o .venv desta pasta, não o de fora
$env:PYTHONIOENCODING = "utf-8"
$uv = "C:\Users\pedro\.local\bin\uv.exe"
New-Item -ItemType Directory -Force "outputs" | Out-Null
$log = "outputs\fila_feicoes_$(Get-Date -Format 'yyyyMMdd_HHmm').log"

$cities = @(
    @{ place = "london-westminster"; version = "4a6c8f7fc136" },
    @{ place = "cachoeirinha-rs";    version = "f0612278a808" },
    @{ place = "chicago-il";         version = "df261bffb50b" }
)
foreach ($c in $cities) {
    $done = Get-ChildItem "networks\$($c.place)\$($c.version)\feicoes\*\manifesto.json" -ErrorAction SilentlyContinue
    if ($done) { "== $($c.place): já tem feições, pulando" | Tee-Object -FilePath $log -Append; continue }
    "== $($c.place) começou às $(Get-Date -Format 'HH:mm')" | Tee-Object -FilePath $log -Append
    & $uv run urbansim network features --place $c.place --version $c.version *>> $log
    "== $($c.place) terminou às $(Get-Date -Format 'HH:mm') (código $LASTEXITCODE)" | Tee-Object -FilePath $log -Append
}
& $uv run urbansim network coverage *>> $log
"== fim às $(Get-Date -Format 'HH:mm')" | Tee-Object -FilePath $log -Append
