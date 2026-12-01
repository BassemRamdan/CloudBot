# Amazon Elastic Block Store (Amazon EBS)

Source: AWS Official Documentation – Amazon EBS Volumes

Amazon Elastic Block Store (Amazon EBS) provides persistent, high-availability block-level storage volumes for Amazon EC2 instances. Unlike ephemeral instance store volumes, EBS volumes persist independently of the instance lifecycle unless configured for deletion on termination.

## Common EBS Volume Types
- **gp3 (General Purpose SSD):** Latest-generation SSD volume offering baseline 3,000 IOPS and 125 MiB/s throughput regardless of volume size, with lower cost per GiB than gp2. Recommended default for boot volumes and general workloads.
- **gp2 (General Purpose SSD):** Previous-generation SSD volume where baseline IOPS scales with volume size (3 IOPS per GiB, minimum 100 IOPS).
- **io1 / io2 (Provisioned IOPS SSD):** Sub-millisecond latency and high durability for critical relational databases (PostgreSQL, MySQL, Oracle) requiring sustained IOPS.
- **st1 / sc1 (HDD-backed):** Low-cost magnetic storage for sequential throughput workloads such as data warehouses, log processing, and cold archival data.

## Persistence, Termination, and Snapshots
- By default, the root EBS volume attached during EC2 launch has `DeleteOnTermination = true`, meaning it is deleted automatically when the instance is terminated.
- Additional attached EBS volumes default to `DeleteOnTermination = false` and remain available after termination.
- **EBS Snapshots:** Incremental, point-in-time backups stored in Amazon S3. Snapshots can restore volumes, migrate data across Availability Zones, or create custom AMIs.
