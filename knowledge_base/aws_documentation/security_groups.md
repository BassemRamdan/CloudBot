# Amazon EC2 Security Groups

Source: AWS Official Documentation – Amazon EC2 Security Groups

A security group acts as a virtual stateful firewall for EC2 instances to control incoming (inbound) and outgoing (outbound) network traffic at the instance network interface level.

## How Security Groups Work
- **Allow-only rules:** Security groups only support `Allow` rules; you cannot create explicit `Deny` rules. Traffic not explicitly allowed by a rule is implicitly denied.
- **Stateful inspection:** Security groups are **stateful**. If you send an outbound request from your EC2 instance, the response traffic is automatically allowed back in regardless of inbound rules. Likewise, if inbound traffic on port 443 is allowed, the outbound response is automatically permitted.
- **Default behavior:** A new custom security group denies all inbound traffic and allows all outbound traffic (`0.0.0.0/0`) by default.

## Common Rule Examples
- **Web Application (HTTP/HTTPS):** Allow inbound TCP port `80` (HTTP) and TCP port `443` (HTTPS) from `0.0.0.0/0` (or from an Application Load Balancer security group).
- **Flask Development Port:** If testing directly on port `5000`, restrict inbound TCP `5000` to your specific client IP CIDR (`/32`) rather than `0.0.0.0/0`.
- **SSH Administration:** Restrict inbound TCP port `22` strictly to trusted admin IP ranges (`/32`), or use AWS Systems Manager Session Manager so port 22 does not need to be opened publicly.
