# Amazon EC2 Pricing Concepts

Source: AWS Official Documentation – Amazon EC2 Pricing

Amazon EC2 offers flexible pricing models designed to optimize compute costs across development, steady-state, and fault-tolerant workloads.

## Core EC2 Pricing Models
1. **On-Demand Instances:** Pay for compute capacity by the second or hour with no upfront commitment. Ideal for testing, learning labs (AWS Academy), short-lived prototypes, and unpredictable workloads.
2. **Savings Plans:** Flexible pricing model offering up to 72% savings compared to On-Demand in exchange for a 1-year or 3-year commitment to a consistent dollar-per-hour compute spend.
3. **Reserved Instances (RIs):** Provide significant discounts (up to 72%) for committing to a specific instance family and region for 1 or 3 years.
4. **Spot Instances:** Purchase spare AWS EC2 capacity at up to 90% off On-Demand prices. AWS can reclaim Spot instances with a 2-minute interruption notice, making them best for stateless batch jobs, CI/CD runners, and fault-tolerant workloads.
5. **Dedicated Hosts / Dedicated Instances:** Single-tenant physical servers for strict regulatory compliance or bring-your-own-license (BYOL) software requirements.

## Cost Optimization Tips for Testing & Development
- Right-size workloads to `t3.micro`, `t2.micro`, `t3.small`, or `t2.small` before scaling up.
- Stop development instances when idle and terminate unused testing instances so compute and EBS charges do not accumulate.
- Use AWS Free Tier eligible types (`t2.micro` or `t3.micro` depending on region) for educational sandbox experiments.
