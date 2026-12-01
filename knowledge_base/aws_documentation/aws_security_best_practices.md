# AWS EC2 Security Best Practices

Source: AWS Official Documentation – Security Best Practices in Amazon EC2

Securing EC2 workloads requires defense in depth across identity, network access, instance configuration, and resource governance.

## Identity and Credential Management
- **Never hardcode AWS credentials** in source code, scripts, or Git repositories. Load keys from environment variables, IAM roles, or temporary STS sessions.
- **Temporary Credentials (AWS Academy / STS):** Short-lived `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and `AWS_SESSION_TOKEN` values expire periodically and limit blast radius if compromised.
- **Least Privilege IAM:** Grant only the specific EC2 actions required (for example, restricting `RunInstances` to specific instance types or regions) rather than administrator wildcards.

## Network and Host Hardening
- Enforce restrictive Security Group inbound rules; avoid opening SSH (`22`) or RDP (`3389`) to `0.0.0.0/0`.
- Prefer **IMDSv2** (Instance Metadata Service Version 2), which requires session-oriented token headers to mitigate SSRF attacks.
- Keep AMIs and operating system packages patched regularly.

## Governance, Tagging, and Automation Guardrails
- Apply mandatory resource tags (`Project`, `ManagedBy`, `Environment`, `Owner`) on every EC2 instance to enable cost allocation, ownership tracking, and automated policy enforcement.
- Require explicit human-in-the-loop confirmation before provisioning or terminating cloud infrastructure.
- Log every control-plane action with timestamps, target instance IDs, and execution status for auditability.
