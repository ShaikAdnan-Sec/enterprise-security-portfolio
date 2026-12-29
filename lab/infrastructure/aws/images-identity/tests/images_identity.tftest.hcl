mock_provider "aws" {
  mock_data "aws_organizations_organization" {
    defaults = {
      accounts = [
        { id = "111111111111", name = "orvessa-management", arn = "arn:aws:organizations::111111111111:account/o-mock/111111111111", email = "lab@example.com", status = "ACTIVE", state = "ACTIVE", joined_method = "CREATED", joined_timestamp = "2026-12-01T00:00:00Z" },
        { id = "222222222222", name = "orvessa-shared-services", arn = "arn:aws:organizations::111111111111:account/o-mock/222222222222", email = "lab+shared@example.com", status = "ACTIVE", state = "ACTIVE", joined_method = "CREATED", joined_timestamp = "2026-12-29T00:00:00Z" },
      ]
    }
  }

  mock_data "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::111111111111:role/lab-github-images" }
  }

  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}

mock_provider "aws" {
  alias = "shared"

  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }

  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::222222222222:role/orvessa-image-build" }
  }

  mock_resource "aws_ec2_image_block_public_access" {
    defaults = {}
  }

  mock_resource "aws_iam_instance_profile" {
    defaults = { arn = "arn:aws:iam::222222222222:instance-profile/orvessa-image-build" }
  }
}

run "only_the_images_workflow_can_build" {
  command = apply

  assert {
    condition     = local.account_id == "222222222222" && startswith(local.ec2, "arn:aws:ec2:ap-southeast-5:222222222222")
    error_message = "The build acts in the shared-services account only."
  }

  assert {
    condition     = one(one(data.aws_iam_policy_document.build_trust.statement).principals).identifiers == toset(["arn:aws:iam::111111111111:role/lab-github-images"])
    error_message = "Only the role of the images environment may take the build role."
  }
}

run "the_build_starts_small_instances_and_removes_only_its_own" {
  command = apply

  assert {
    condition     = toset(flatten([for s in data.aws_iam_policy_document.build.statement : [for c in s.condition : c.values if c.variable == "ec2:InstanceType"] if s.sid == "StartOnlyTheApprovedSizesTaggedAsBuilds"])) == toset(["t3.small", "t3.medium"])
    error_message = "A build instance may be a t3.small or t3.medium only."
  }

  assert {
    condition     = alltrue([for s in data.aws_iam_policy_document.build.statement : length(one(s.condition).values) == 1 && contains(one(s.condition).values, "packer") && one(s.condition).variable == "aws:ResourceTag/lab-managed" if s.sid == "StopAndRemoveOnlyBuildInstances"])
    error_message = "Only instances tagged as Packer's may be stopped or removed."
  }

  assert {
    condition     = alltrue([for s in data.aws_iam_policy_document.build.statement : length(s.condition) > 0 if !contains(["SeeWhatTheBuildUses", "ReadTheImagesItBuilds", "UseTheDefaultNetworkAndNewDisks", "PlaceTheFirewallInTheVpc", "ForwardAPortOnly", "GiveTheBuildInstanceItsProfile"], s.sid)])
    error_message = "Every right that changes something is limited by a condition, apart from using a subnet, a new network interface or disk, the VPC and the port forwarding document."
  }

  assert {
    condition     = length([for s in data.aws_iam_policy_document.build.statement : s if contains(s.actions, "ec2:CreateTags") && contains(s.resources, "arn:aws:ec2:ap-southeast-5:222222222222:network-interface/*")]) == 1
    error_message = "Packer tags the network interface it starts with, so the build may tag one at launch."
  }

  assert {
    condition     = !anytrue([for s in data.aws_iam_policy_document.build.statement : contains(s.actions, "ec2:AuthorizeSecurityGroupIngress")])
    error_message = "The build reaches its instance through Session Manager and opens no firewall."
  }

  assert {
    condition     = aws_ec2_image_block_public_access.shared.state == "block-new-sharing"
    error_message = "No image of the shared-services account can be made public."
  }
}

run "the_build_cannot_write_iam" {
  command = apply

  assert {
    condition     = alltrue([for s in data.aws_iam_policy_document.build.statement : alltrue([for action in s.actions : !startswith(action, "iam:") || contains(["iam:GetInstanceProfile", "iam:PassRole"], action)])])
    error_message = "The build role may read its instance profile and pass its one role, and change nothing in IAM."
  }

  assert {
    condition     = one([for s in data.aws_iam_policy_document.build.statement : s.resources if s.sid == "PassOnlyTheBuildInstanceRole"]) == toset(["arn:aws:iam::222222222222:role/orvessa-image-build"])
    error_message = "The only role the build can pass is the build instance's."
  }

  assert {
    condition     = alltrue([for s in data.aws_iam_policy_document.instance.statement : alltrue([for action in s.actions : startswith(action, "ssm:") || startswith(action, "ssmmessages:") || startswith(action, "ec2messages:")])])
    error_message = "A build instance can talk to Session Manager and do nothing else."
  }
}
