RESTler pilot (extension C)

1. Build RESTler once (10-20 minutes), in any folder outside the project:
     git clone https://github.com/microsoft/restler-fuzzer.git
     cd restler-fuzzer
     docker build -t restler .

2. Copy this restler_pilot folder into your apisec-bola folder.

3. Start the testbed in seq/deny mode on port 3001 (target-api folder, own window):
     $env:ID_MODE="seq"; $env:SAFE_MODE="deny"; $env:PORT="3001"
     node scripts/gen_meta.js
     node server.js

4. In a second window, in apisec-bola\restler_pilot:
     powershell -ExecutionPolicy Bypass -File .\run_pilot.ps1

5. Send the whole output, or zip the restler_pilot folder and upload it.
