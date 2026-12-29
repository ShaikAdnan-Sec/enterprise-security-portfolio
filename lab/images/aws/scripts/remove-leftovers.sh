#!/usr/bin/env bash
set -euo pipefail

role_arn=$1
read -r AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN < <(aws sts assume-role --role-arn "$role_arn" --role-session-name packer-leftovers \
  --query 'Credentials.[AccessKeyId,SecretAccessKey,SessionToken]' --output text)
export AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN
tag=Name=tag:lab-managed,Values=packer

mapfile -t instances < <(aws ec2 describe-instances --filters "$tag" Name=instance-state-name,Values=pending,running,stopping,stopped \
  --query 'Reservations[].Instances[].InstanceId' --output text | tr '\t' '\n' | sed '/^$/d')
if [ "${#instances[@]}" -gt 0 ]; then
  echo "Removing ${#instances[@]} build instance(s)"
  aws ec2 terminate-instances --instance-ids "${instances[@]}" >/dev/null
  aws ec2 wait instance-terminated --instance-ids "${instances[@]}"
fi

for key in $(aws ec2 describe-key-pairs --filters "$tag" --query 'KeyPairs[].KeyPairId' --output text); do
  aws ec2 delete-key-pair --key-pair-id "$key"
done

for group in $(aws ec2 describe-security-groups --filters "$tag" --query 'SecurityGroups[].GroupId' --output text); do
  for attempt in 1 2 3 4 5 6 7 8 9 10; do
    aws ec2 delete-security-group --group-id "$group" && break
    [ "$attempt" -eq 10 ] && exit 1
    sleep 15
  done
done

for image in $(aws ec2 describe-images --owners self --filters "$tag" Name=state,Values=pending,failed,error,invalid --query 'Images[].ImageId' --output text); do
  snapshots=$(aws ec2 describe-images --image-ids "$image" --query 'Images[].BlockDeviceMappings[].Ebs.SnapshotId' --output text)
  aws ec2 deregister-image --image-id "$image"
  for snapshot in $snapshots; do
    [ "$snapshot" = "None" ] && continue
    aws ec2 delete-snapshot --snapshot-id "$snapshot"
  done
done

left=$(aws ec2 describe-instances --filters "$tag" Name=instance-state-name,Values=pending,running,stopping,stopped --query 'length(Reservations)')
echo "Build instances left running: $left"
[ "$left" -eq 0 ]
