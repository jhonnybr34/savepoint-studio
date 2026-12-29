# Cria o ambiente, baixa as dependencias e confere o programa. Sem acentos: o PowerShell 5 le este arquivo como ANSI.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$python = Join-Path $root '.venv\Scripts\python.exe'
Push-Location $root
try {
    if (-not (Test-Path $python)) {
        Write-Host 'Criando o ambiente...'
        if (Get-Command py -ErrorAction SilentlyContinue) { & py -3.14 -m venv .venv } else { & python -m venv .venv }
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path $python)) {
            throw 'Nao achei o Python 3.14. Baixe em https://www.python.org/downloads/ e rode de novo.'
        }
    }
    & $python -c "import sys; sys.exit(sys.version_info[:2] != (3, 14) or sys.maxsize < 2**32)"
    if ($LASTEXITCODE -ne 0) { throw 'Precisa do Python 3.14 de 64 bits. Apague a pasta .venv, instale essa versao e rode de novo.' }

    Write-Host 'Baixando as dependencias. Pode levar alguns minutos...'
    & $python -m pip install --disable-pip-version-check -q -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'O download das dependencias falhou. Confira a internet e rode de novo.' }

    Write-Host 'Conferindo o programa...'
    & $python -m savepoint.studio --verificar
    if ($LASTEXITCODE -ne 0) { throw 'A conferencia falhou. Veja diagnostico.json em %LOCALAPPDATA%\Save Point Studio.' }

    Write-Host ''
    Write-Host 'Pronto. Para abrir:'
    Write-Host '  .venv\Scripts\python.exe -m savepoint.studio'
    Write-Host ''
    Write-Host 'Para ligar a sua IA, rode um destes:'
    Write-Host '(ou abra o Studio e use Conexoes > Ver como ligar)'
    foreach ($app in 'codex', 'claude') {
        $scope = if ($app -eq 'claude') { ' --scope user' } else { '' }
        Write-Host "  $app mcp add$scope save-point-studio --env `"PYTHONPATH=$root`" -- `"$python`" -m savepoint.ponte"
    }
}
finally { Pop-Location }
