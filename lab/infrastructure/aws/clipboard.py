WINDOWS_COPY = ("$text = [Console]::In.ReadToEnd(); Add-Type -AssemblyName System.Windows.Forms; "
                "if (-not $text) { [System.Windows.Forms.Clipboard]::Clear(); exit 0 }; "
                "$data = New-Object System.Windows.Forms.DataObject; $data.SetData([System.Windows.Forms.DataFormats]::UnicodeText, $text); "
                "foreach ($format in 'ExcludeClipboardContentFromMonitorProcessing', 'CanIncludeInClipboardHistory', 'CanUploadToCloudClipboard') "
                "{ $data.SetData($format, (New-Object System.IO.MemoryStream (,[byte[]](0, 0, 0, 0)))) }; "
                "[System.Windows.Forms.Clipboard]::SetDataObject($data, $true)")
CLIPBOARDS = [(["powershell", "-NoProfile", "-STA", "-Command", WINDOWS_COPY], ["powershell", "-NoProfile", "-STA", "-Command", "Get-Clipboard -Raw"]),
              (["pbcopy"], ["pbpaste"]), (["wl-copy"], ["wl-paste"]), (["xclip", "-selection", "clipboard"], ["xclip", "-selection", "clipboard", "-o"])]
