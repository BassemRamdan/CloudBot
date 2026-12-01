# Amazon Machine Images (AMIs)

Source: AWS Official Documentation – Amazon Machine Images (AMI)

An Amazon Machine Image (AMI) is a supported and maintained image provided by AWS, the community, or AWS Marketplace that supplies the information required to launch an EC2 instance.

## What an AMI Contains
- One or more Amazon EBS snapshots (or an instance store template) for the root volume, including the operating system (such as Amazon Linux 2023, Ubuntu Server, Red Hat Enterprise Linux, or Windows Server).
- Launch permissions controlling which AWS accounts can use the AMI to launch instances.
- A block device mapping specifying the storage volumes to attach to the instance when launched.

## Region Specificity
- AMIs are **Region-specific** resources. An AMI ID such as `ami-0c02fb55956c7d316` in `us-east-1` will not exist with the same ID in `eu-west-1` or `ap-southeast-2`.
- Always verify that the configured `AMI_ID` exists and has state `available` in the target `AWS_REGION` before calling `RunInstances`.

## Best Practices
- Use official AWS-published AMIs (e.g., Amazon Linux 2023 or canonical Ubuntu LTS) for regular security patches.
- Match the AMI architecture (`x86_64` vs `arm64`) with your selected instance type (`t2`/`t3` families require `x86_64`, while `t4g` requires `arm64`).
