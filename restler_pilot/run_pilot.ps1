# RESTler pilot: complete spec, seq ids, deny mode.
# Run in PowerShell from this folder, with the testbed already running on port 3001.
$spec = "..\target-api\openapi.json"
Copy-Item $spec .\openapi_restler.json
docker run --rm -v "${PWD}:/work" -w /work restler sh -c "dotnet /RESTler/restler/Restler.dll compile --api_spec /work/openapi_restler.json && dotnet /RESTler/restler/Restler.dll fuzz-lean --grammar_file /work/Compile/grammar.py --dictionary_file /work/Compile/dict.json --settings /work/settings.json --enable_checkers namespacerule --no_ssl --host host.docker.internal --target_port 3001 --token_refresh_command 'python3 /work/tokens.py' --token_refresh_interval 3600"
Get-ChildItem -Recurse -Filter bug_buckets.txt | ForEach-Object { Get-Content $_.FullName }
