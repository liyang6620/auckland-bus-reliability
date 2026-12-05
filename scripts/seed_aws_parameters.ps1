param(
    [Parameter(Mandatory = $true)] [string] $DatabricksClientId,
    [Parameter(Mandatory = $true)] [securestring] $AtApiKey,
    [Parameter(Mandatory = $true)] [securestring] $DatabricksClientSecret
)

$ErrorActionPreference = 'Stop'
$region = 'us-east-2'
$prefix = '/akl-bus-reliability'

function Set-SecureParameter {
    param([string] $Name, [securestring] $SecureValue)
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecureValue)
    try {
        $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
        aws ssm put-parameter --region $region --name $Name --type SecureString --overwrite --value $plain | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "Failed to seed parameter $Name" }
    }
    finally {
        if ($null -ne $plain) { $plain = $null }
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
    }
}

Set-SecureParameter -Name "$prefix/at-api-key" -SecureValue $AtApiKey
aws ssm put-parameter --region $region --name "$prefix/databricks-client-id" --type SecureString --overwrite --value $DatabricksClientId | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Failed to seed Databricks client ID' }
Set-SecureParameter -Name "$prefix/databricks-client-secret" -SecureValue $DatabricksClientSecret
Write-Output 'Seeded three Project B parameters without printing their values.'
