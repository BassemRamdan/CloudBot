# Amazon EC2 Instance Lifecycle

Source: AWS Official Documentation – Amazon EC2 Instance Lifecycle

An Amazon EC2 instance transitions through well-defined lifecycle states from launch until permanent termination.

## Instance States and Billing Behavior
1. **Pending:** The instance is launching and provisioning hardware, network interfaces, and the root EBS volume from the AMI.
2. **Running:** The instance is booted and operational. You are billed per second (minimum 60 seconds for Linux) while in the `running` state.
3. **Stopping / Stopped:** Applies to EBS-backed instances. Stopping shuts down the OS gracefully. Compute charges stop while the instance is `stopped`, although attached EBS storage and Elastic IP charges still apply. Ephemeral instance store data is lost, and a dynamic public IPv4 address is released unless an Elastic IP is attached.
4. **Rebooting:** Restarts the operating system without changing the host machine, instance ID, public/private IP addresses, or EBS volumes.
5. **Shutting-down / Terminated:** Terminating an instance permanently deletes it and stops compute billing. Once `terminated`, an instance cannot be restarted, and it remains visible briefly in `DescribeInstances` before disappearing.

## Safety Considerations
- Always verify the exact `instance_id` and inspect instance metadata (Name, tags, state, IP) before terminating.
- Never issue bulk termination calls without explicit per-instance verification.
- Enable termination protection (`DisableApiTermination`) in production environments to prevent accidental deletion.
