# Run from any directory. Only the disposable test project is started and removed.
$ErrorActionPreference = "Stop"
$project = "job_pipeline_tests_" + [guid]::NewGuid().ToString("N")
$composeArgs = @("-p", $project, "-f", (Join-Path $PSScriptRoot "docker-compose.test.yml"))
try {
    docker compose @composeArgs run --build --rm tests python -m pytest -q -p no:cacheprovider --tb=short -rs @args
    $result = $LASTEXITCODE
} finally {
    docker compose @composeArgs down
}
if ($LASTEXITCODE -ne 0) { throw "Test stack cleanup failed for $project" }
if ($result -ne 0) { throw "PostgreSQL tests failed with exit code $result" }
