# Amazon Elastic Compute Cloud (Amazon EC2) Overview

Source: AWS Official Documentation – Amazon EC2 User Guide

Amazon Elastic Compute Cloud (Amazon EC2) provides scalable, on-demand virtual computing capacity in the AWS Cloud. Instead of purchasing and maintaining physical hardware, you launch virtual servers known as **instances** in minutes and scale capacity up or down as workload requirements change.

## Key Components of Amazon EC2
- **Instances:** Virtual computing environments running an operating system and applications on shared or dedicated AWS host hardware.
- **Amazon Machine Images (AMIs):** Preconfigured templates containing the operating system, application server, and software needed to launch an instance.
- **Instance Types:** Hardware profiles specifying vCPUs, memory, storage, and networking performance.
- **Amazon EBS Volumes:** Persistent block storage volumes attached to EC2 instances for operating systems, databases, and application files.
- **Security Groups:** Stateful virtual firewalls controlling inbound and outbound network traffic for instances.
- **Key Pairs:** Public/private cryptographic keys used to authenticate SSH (Linux) or decrypt Administrator passwords (Windows).
- **Regions and Availability Zones:** Isolated geographic Regions containing multiple fault-isolated Availability Zones (AZs).

## Common EC2 Use Cases
- Hosting web applications, APIs (such as Flask, FastAPI, Django, or Node.js), and microservices.
- Running development, testing, and staging servers.
- Executing batch processing, analytics, and containerized workloads.
