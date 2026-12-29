# Machine Images

!!! abstract "What this demonstrates"
    - **Skills:** golden image pipelines, unattended Windows installation, image generalisation, keyless build access, image provenance
    - **Standards:** IMDSv2-only instances, Session Manager access without inbound ports, Sysprep and cloud-init generalisation, per-image build manifests for asset inventory
    - **Evidence:** [AWS image sources](aws/sources.pkr.hcl), [AWS build](aws/build.pkr.hcl), [Windows 11 build](windows-11/windows-11.pkr.hcl), [Windows 11 answer file](windows-11/answer/autounattend.pkrtpl.xml)

Every server and desktop in Orvessa starts from one of four base images built with Packer. A base image carries the operating system, its management plumbing and a record of where it came from; it carries no Orvessa security tooling. Endpoint agents, hardening and logging are added by the programs, so the as-found state stays a true starting point.

## Images

| Image | Built on | Source | Access during build | Used for |
|---|---|---|---|---|
| Windows Server 2025 Datacenter | AWS, t3.medium | Latest Amazon Windows Server 2025 base AMI | SSH through Session Manager | DC01, DC02, CA01, SYNC01, FS01, LEG01, JMP01, SDC01, LMS01, RAS01 |
| Red Hat Enterprise Linux 10 | AWS, t3.small | Latest RHEL 10 AMI published by Red Hat | SSH through Session Manager | Linux servers in Zones A and B |
| Ubuntu 26.04 LTS | AWS, t3.small | Latest Ubuntu 26.04 AMI published by Canonical | SSH through Session Manager | Zone C services and security tooling hosts |
| Windows 11 Enterprise | Laptop, VMware Workstation Pro | Windows 11 Enterprise evaluation ISO | WinRM over the laptop's VMware NAT network | WS01, WS02, SWS01 as linked clones |

Each image writes a manifest to `C:\ProgramData\Orvessa\image.json` or `/etc/orvessa/image.json` with the image version, source image, operating system build and build time, so asset inventory and vulnerability management can trace every machine back to its image.

## Build access without open ports

Packer normally opens a temporary security group to `0.0.0.0/0` so it can reach the build instance. Here no build instance accepts traffic from outside its VPC:

| Measure | Effect |
|---|---|
| `ssh_interface = "session_manager"` | Packer tunnels SSH through Systems Manager; the instance needs outbound access only |
| `temporary_security_group_source_cidrs` from `build_cidr`, which refuses `0.0.0.0/0` and `::/0` | The temporary group allows the VPC range at most |
| One instance profile, `orvessa-image-build`, limited to the Session Manager actions, made by the [images identity stack](../infrastructure/aws/images-identity/main.tf) | The build instance can register with Systems Manager and nothing else, and the build needs no right to create roles: Packer's temporary profile would need it, and a role that can create roles and pass them to an instance can give that instance any right in the account |
| The workflow builds as `lab-images-build` in shared-services, which only the `images` environment's role can take | Every right that changes something is tied to what a build creates: it starts t3.small or t3.medium instances tagged `lab-managed=packer` from Amazon's, Red Hat's or Canonical's images, with its own tagged key and firewall group; it tags, captures, shares, stops and removes only resources carrying that tag; it reaches only those instances, and only through Session Manager port forwarding; it passes the one build instance role and changes nothing in IAM. The account blocks making any image public. It could still share a built image with a named account outside the organization; only a service control policy would close that, which the lab does not have yet. The Terraform test holds the sizes, the tags, the role it can pass, that each change carries a condition and that it changes nothing in IAM |
| IMDSv2 required at build, and `imds_support = "v2.0"` on every image | Instances launched from the images default to token-protected metadata |
| Windows: OpenSSH Server, built into Windows Server 2025, is enabled by user data with the build key from instance metadata | Session Manager port forwarding supports SSH only, so Windows uses SSH instead of WinRM |

Before an image is captured, the build key, SSH host keys and machine identity are removed: EC2Launch v2 runs Sysprep on Windows, and Linux images are generalised with `cloud-init clean`, an empty machine ID and no authorised keys. OpenSSH Server is returned to disabled on Windows Server.

Kept images are EBS snapshots at US$0.045 per GB a month in Malaysia, charged on the data they hold: one version of each of the three AWS images costs at most US$4 a month for their 90 GB of disks, and about US$1.50 with the data a fresh install holds. Builds cost about US$0.15 for all three. Encrypted images (`kms_key_id`) need rights the build role does not have yet: copying images and using the key.

## Windows 11

The Windows 11 build is fully unattended: the [answer file](windows-11/answer/autounattend.pkrtpl.xml) partitions the disk for UEFI, installs the Enterprise edition, creates the local administrator and enables WinRM for the build. The administrator password is supplied at build time and never written to the repository.

| Choice | Reason |
|---|---|
| Built with up to 6 GB and 4 CPUs, finished at 4 GB and 2 CPUs; the update step tolerates about 50 minutes without a connection | On 26100 media the 26H2 update pushed a 4 GB build to 95% memory and left Windows unresponsive for longer than the update plugin's default of five retries (about two minutes). Building from 26300 media leaves only the monthly update, the build takes whatever memory the host can spare above 4 GB while keeping 1.5 GB for the host, and the longer retry covers a busy installer. Clones keep the planned size |
| A failed build keeps its evidence: Packer runs with `-on-error=abort`, and `build.ps1` saves the VM's logs, any crash dump, a host memory and VM-process timeline and the host's warning and error events before removing the machine | Packer's default clean-up deletes the VM folder, and with it `vmware.log`; when a build VM switched itself off during the December cumulative update, the record of why went with it |
| The build checks the installed Windows build straight after setup and stops if it is older than `minimum_build` | An outdated ISO is caught in minutes rather than after an hour of failing updates |
| Built headless | Starting the VM with its window open left `vmrun` waiting indefinitely on a Windows host with Workstation 17.6, so Packer never reached the boot and WinRM steps; headless builds avoid the window entirely |
| UEFI with Secure Boot | Matches a real Windows 11 estate |
| Space pressed every second for the first 12 seconds | The "Press any key to boot from CD or DVD" prompt lasts about five seconds and appears later on a laptop that also runs the Windows hypervisor; repeated presses catch it on any machine, and extra presses are ignored once Setup has started |
| Setup's TPM check skipped, software vTPM added to the finished machine | Adding a vTPM during the build can restart the machine mid-install; adding it afterwards gives every clone a TPM for BitLocker, Credential Guard and Windows Hello work |
| Windows updates installed; previews, driver updates and updates that may wait for user input excluded; VMware Tools supplies the drivers | Current by default; `apply_updates=false` with an older ISO produces a machine that is behind on updates, as SWS01 must be |
| During the build only, Windows' own automatic updates, automatic restarts and Store downloads are switched off by policy; the policies are removed before Sysprep | Packer installs the updates and controls every restart; an automatic restart outside active hours cut the connection in an earlier build. Clones get normal Windows Update behaviour |
| Apps installed for a user but not provisioned for all users are removed before Sysprep; frameworks and resource packages are left alone | Such apps are the most common cause of Sysprep failure on Windows 11. Frameworks such as the Windows App Runtime are shared by provisioned apps and cannot be removed while those apps depend on them |
| Sysprep is Packer's shutdown command: a script from the build floppy runs it with `/quit`, checks the generalized image state, and only then powers the machine off; on failure it leaves the machine running and writes Sysprep's error log into `vmware.log` through VMware Tools, which `build.ps1` saves and prints | Windows refuses new WinRM commands once Sysprep has generalized it, and the VMware plugin's only alternative to a shutdown command is pulling the power, so Sysprep has to start from the shutdown command; a failed Sysprep never reaches the snapshot and its cause is shown rather than lost |
| Component store clean-up runs only when updates were installed | With no updates there are no superseded components to remove, and the clean-up adds several minutes |
| Sysprep with a second answer file | Clones get a new name and SID; WinRM Basic authentication and unencrypted traffic, used only for the build, are turned off by policy on every clone |
| A snapshot named `base` | WS01, WS02 and SWS01 are linked clones of it, so each uses only the space of its own changes |

## Building

AWS images build in the shared-services account. From the laptop, in PowerShell, signed in as the lab administrator with the AWS CLI and the Session Manager plugin installed, after the [cloud foundation](../infrastructure/README.md) and the images identity stack (`python lab/infrastructure/deploy.py aws-images-identity`) are deployed:

```
cd lab\images\aws
packer init .
$role = (terraform -chdir=..\..\infrastructure\aws\organization output -json access_role_arns | ConvertFrom-Json).'shared-services'
packer build -parallel-builds=1 -var "assume_role_arn=$role" .
```

Add `-only="orvessa-aws.amazon-ebs.windows_server_2025"`, `rhel_10` or `ubuntu_2604` to build one image. The [images workflow](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/images.yml) runs the same build from GitHub Actions when started by hand, after approval in the `images` environment, one job per image and one at a time, because the shared-services account may run 5 vCPUs (its quota on 2026-12-29), each job with a two-hour session and a 110-minute limit. If a build fails, times out or is cancelled, a step removes the instances, keys, firewall groups and unfinished images it left, all tagged `lab-managed=packer`, so a laptop build must not run at the same time. No scheduled check sweeps the shared-services account yet, as the zones' nightly switch-offs do; a build instance that outlived both Packer's own clean-up and that step would stay until removed by hand; it reads the images role, the build role in shared-services and the organization ARN from the repository variables `AWS_IMAGES_ROLE_ARN`, `IMAGE_ACCOUNT_ROLE_ARN` and `AWS_ORGANIZATION_ARN`.

Windows 11 builds on the laptop. One command runs the preflight checks and then the build:

```
cd lab\images\windows-11
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

| Preflight check | Why |
|---|---|
| Packer installed; VMware Workstation 17.5 or later | The template's virtual hardware version and TPM setting need it |
| The Windows image inside the ISO is build 26300 (26H2) or later, read from the image metadata | `setup.exe` and the desktop watermark keep the 26100 base build on releases delivered as enablement packages, so only the image metadata gives the real build |
| At least 60 GB of disk free and 5.5 GB of memory available | The build disk grows to about 40 GB; the build VM gets the available memory less 1.5 GB for the host, rounded down to 512 MB, between 4 GB and 6 GB |
| Windows Update on the host is paused | A host restart for its own updates ends the build |
| No previous build left in the output folder | Packer refuses to overwrite it |

The script then asks for the local administrator password twice, without echoing it, passes it to Packer only through an environment variable for the life of the build, and writes the build log to a timestamped folder in the user's home folder, alongside a host monitor that records available memory and whether the VM process is running every 30 seconds. If the build fails, the script copies the VM's own logs and any crash dump into that folder, stops the machine, removes it, and saves the host's warning and error events since the build started. `-SkipUpdates` builds without Windows updates, for an image that must be behind on patches.

The evaluation edition runs for 90 days, which suits a lab where machines are rebuilt from code.

## Build record

| Image | Built | Windows build | Updates | Build time | Notes |
|---|---|---|---|---|---|
| Windows 11 Enterprise `win11-base`, snapshot `base` | 2026-12-13 | 26H2, 26300.9457 | Not applied (`-SkipUpdates`); the December cumulative update KB5143579 (26300.10251) is outstanding | 45 minutes | Earlier attempts failed on 26100 media, on a build VM that powered off during the cumulative update with its logs deleted by Packer's clean-up, on Sysprep app clean-up and on the WinRM shutdown after Sysprep; each cause is recorded in the decisions above |
| Windows Server 2025 Datacenter, `orvessa-windows-server-2025-*` | 2026-12-29, [run 24](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52523877903) | Amazon's newest Windows Server 2025 base image | Applied during the build | 19 minutes on t3.medium | 50 GB disk |
| RHEL 10, `orvessa-rhel-10-*` | 2026-12-29, [run 24](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52523877903) | — | `dnf upgrade` during the build | 25 minutes on t3.small | 20 GB disk |
| Ubuntu 26.04 LTS, `orvessa-ubuntu-26.04-*` | 2026-12-29, [run 24](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52523877903) | — | `apt full-upgrade` during the build | 5 minutes on t3.small | 20 GB disk |

After run 24, AWS reported each of the three AWS images available, with token-only instance metadata, not public and shared with the organization; no build instance, key pair or build firewall group was left in shared-services, and the account blocks new public sharing of images. The three builds cost about US$0.05 at list price.

## Checks

| Check | Tool |
|---|---|
| Formatting | `packer fmt -check` |
| Template validity, both builds | `packer validate` after `packer init` |
| Shell scripts | ShellCheck |
| PowerShell scripts | PSScriptAnalyzer, errors and warnings |
| Answer files | XML well-formedness |
