function Get-GppKey {
    [byte[]] @(0x4e, 0x99, 0x06, 0xe8, 0xfc, 0xb6, 0x6c, 0xc9, 0xfa, 0xf4, 0x93, 0x10, 0x62, 0x0f, 0xfe, 0xe8, 0xf4, 0x96, 0xe8, 0x06, 0xcc, 0x05, 0x79, 0x90, 0x20, 0x9b, 0x09, 0xa4, 0x33, 0xb6, 0x6c, 0x1b)
}

function New-GppCipher {
    $aes = [System.Security.Cryptography.Aes]::Create()
    $aes.Key = Get-GppKey
    $aes.IV = [byte[]]::new(16)
    $aes.Mode = [System.Security.Cryptography.CipherMode]::CBC
    $aes.Padding = [System.Security.Cryptography.PaddingMode]::PKCS7
    $aes
}

function ConvertTo-GppPassword([string] $Password) {
    $aes = New-GppCipher
    try {
        $plain = [System.Text.Encoding]::Unicode.GetBytes($Password)
        $cipher = $aes.CreateEncryptor().TransformFinalBlock($plain, 0, $plain.Length)
        [System.Convert]::ToBase64String($cipher).TrimEnd('=')
    }
    finally { $aes.Dispose() }
}

function ConvertFrom-GppPassword([string] $Cpassword) {
    $padded = $Cpassword + ('=' * ((4 - $Cpassword.Length % 4) % 4))
    $cipher = [System.Convert]::FromBase64String($padded)
    $aes = New-GppCipher
    try {
        $plain = $aes.CreateDecryptor().TransformFinalBlock($cipher, 0, $cipher.Length)
        [System.Text.Encoding]::Unicode.GetString($plain)
    }
    finally { $aes.Dispose() }
}
