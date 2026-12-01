# Amazon EC2 Instance Types and Workload Selection

Source: AWS Official Documentation – Amazon EC2 Instance Types

EC2 instance types define the combination of CPU, memory, storage, and networking capacity available to an instance. AWS groups instance types into families optimized for different workloads.

## Major Instance Families
1. **General Purpose (T and M families):** Balanced compute, memory, and networking resources.
   - **T2 and T3 Burstable Instances:** Provide a baseline level of CPU performance with the ability to burst above baseline using earned CPU credits. Ideal for websites, small web APIs, Flask/Django apps, development environments, and microservices with variable traffic.
   - **T3 vs T2:** T3 instances run on the AWS Nitro System, offer newer Intel Xeon processors, better network performance, and lower hourly pricing than equivalent T2 instances. T3 enables Unlimited bursting mode by default.
2. **Compute Optimized (C family):** High-performance processors for batch processing, media transcoding, gaming servers, and compute-heavy APIs.
3. **Memory Optimized (R and X families):** High RAM-to-vCPU ratios for in-memory caches, relational databases, and real-time analytics.
4. **Storage Optimized (I and D families):** High sequential I/O and local NVMe SSD storage for NoSQL databases and data warehousing.
5. **Accelerated Computing (P, G, Inf families):** Hardware GPUs or ML accelerators for deep learning training, inference, and graphics rendering.

## Micro and Small Configurations (CloudBot Allowlist)
For lightweight applications, student sandboxes, and testing environments:
- **t2.micro:** 1 vCPU, 1 GiB memory. Eligible for AWS Free Tier in supported regions; suitable for minimal static sites or simple test scripts.
- **t3.micro:** 2 vCPUs, 1 GiB memory. Recommended default for lightweight web apps (e.g., Flask or FastAPI prototypes), low-traffic APIs, and learning labs due to better CPU burstable capacity and lower cost than t2.micro.
- **t2.small:** 1 vCPU, 2 GiB memory. Useful when an application needs extra RAM over micro instances.
- **t3.small:** 2 vCPUs, 2 GiB memory. Recommended for heavier Python/Flask apps with moderate dependencies, Gunicorn workers, or small local caches.
