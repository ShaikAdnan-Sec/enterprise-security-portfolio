output "account_id" {
  description = "Account Zone B is built in, stored as the repository variable AWS_ZONE_B_ACCOUNT_ID."
  value       = local.accounts["orvessa-zone-b-sendera"]
}

output "link_role_arn" {
  description = "Role in Zone A's account through which Zone B's build joins the two networks and makes corp's side of the trust."
  value       = aws_iam_role.link.arn
}
