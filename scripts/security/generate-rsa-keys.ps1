$ErrorActionPreference = "Stop"

# Verify OpenSSL is available
if (-not (Get-Command openssl -ErrorAction SilentlyContinue)) {
    throw "OpenSSL is not installed or is not available in PATH."
}

$KeyDirectory = "secrets/jwt"

New-Item -ItemType Directory -Force -Path $KeyDirectory | Out-Null

# Generate RSA private key
openssl genpkey `
    -algorithm RSA `
    -pkeyopt rsa_keygen_bits:4096 `
    -out "$KeyDirectory/private.pem"

if ($LASTEXITCODE -ne 0) {
    throw "Private key generation failed."
}

# Generate corresponding public key
openssl pkey `
    -pubout `
    -in "$KeyDirectory/private.pem" `
    -out "$KeyDirectory/public.pem"

if ($LASTEXITCODE -ne 0) {
    throw "Public key generation failed."
}

Write-Host "RS256 keys generated successfully!" -ForegroundColor Green
