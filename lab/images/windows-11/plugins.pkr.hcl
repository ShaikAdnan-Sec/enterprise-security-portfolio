packer {
  required_version = ">= 1.11.0"

  required_plugins {
    vmware = {
      version = "~> 2.1"
      source  = "github.com/vmware/vmware"
    }

    windows-update = {
      version = "~> 0.18"
      source  = "github.com/rgl/windows-update"
    }
  }
}
