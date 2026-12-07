# Scope and Limitations

A lab can demonstrate most of what a security function does, but not all of it. This page says plainly where the portfolio stops and how each gap is handled.

| Area | Limitation | How it is handled |
|---|---|---|
| iOS app security | Testing iOS apps needs macOS and physical devices | Android is tested in depth; iOS is covered by threat model, MASVS requirements and design review |
| macOS endpoints | macOS cannot be virtualised on the author's hardware | macOS management and hardening covered as Intune policy design only |
| Hypervisors | Running VMware ESXi needs dedicated hardware | ESXi and Hyper-V covered by a security standard and a ransomware threat model in program 07 |
| Physical hardware | No real HSMs, POS terminals, badge readers or Wi-Fi radios | Cloud KMS and SoftHSM for key management; simulated terminals and BACnet/Modbus devices; 802.1X demonstrated with EAP-TLS where no radio is needed |
| Physical security | No real building to test | Physical security standard, visitor process and data centre access design |
| Scale | 3,400 users are generated, not real people | Realistic generated identities, groups and activity; volumes stated in every report |
| Customer fraud | No real customers or transactions | Labelled synthetic transaction data in the style of PaySim |
| Threat intelligence | No commercial or classified sources | Public and community sources only |
| Legal advice and law enforcement | These are licensed or official functions | Demonstrated as regulatory analysis, notification decisions and evidence handling, marked Partial in NICE coverage |
| Live instruction | No classroom delivery | Curriculum, materials and recorded sessions |
| Mainframe and ERP (for example SAP) | Licensing and platform access | Out of scope |
| Commercial tools | Most commercial security products cannot be licensed by an individual | Open source and Microsoft tools used for real; commercial equivalents listed in the [tooling strategy](tooling-strategy.md) |
