# CloudBot — Intelligent AI Agent for EC2 Automation

## Project Overview

**CloudBot** is a modular, security-first AI agent built for managing **Amazon EC2** infrastructure through natural-language conversation. Rather than allowing a large language model to interact with AWS directly, CloudBot routes every request through native Groq tool calling, Python-enforced security guardrails, explicit human-in-the-loop confirmation, and validated Boto3 execution—paired with a local ChromaDB Retrieval-Augmented Generation (RAG) pipeline over AWS documentation.

## Problem Statement

Students and cloud engineers working in sandboxed environments (such as **AWS Academy Learner Lab**) often need to inspect instances, understand EC2 concepts, choose right-sized configurations, and provision or clean up testing servers without accidentally launching oversized instances, forgetting mandatory governance tags, or executing destructive terminations. CloudBot solves this by combining conversational intelligence with deterministic Python safety controls.

## Features

- **Conversational EC2 Management:** Create, list, inspect, and terminate EC2 instances using natural language.
- **Native Groq Tool Calling:** Uses `openai/gpt-oss-120b` (configurable via `GROQ_MODEL`) to select validated Python tools cleanly.
- **AWS Documentation RAG Pipeline:** Answers architectural and configuration questions (e.g., Flask sizing, security groups, EBS, pricing) using local `all-MiniLM-L6-v2` embeddings and ChromaDB with source citations.
- **Non-Bypassable Security Guardrails:**
  - Micro/small instance allowlist (`t2.micro`, `t2.small`, `t3.micro`, `t3.small`).
  - Hard limit of **1** instance per creation request.
  - Mandatory governance tags (`Project=CloudBot`, `ManagedBy=CloudBot`, `Environment=Testing`, `Owner=Student`).
  - Parameter-hashed **Human Confirmation** state machine before any `RunInstances` or `TerminateInstances` call.
  - Single-instance termination safety (blocks `"all"`, `"*"`, or malformed IDs, and inspects live instance metadata first).
- **AWS Academy Compatibility:** Supports temporary STS credentials (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`), configurable `AMI_ID` and `AWS_REGION`, and clear diagnostics for expired tokens or restricted lab permissions.
- **Polished Light-Theme Streamlit UI:** Chat Assistant with tool execution status pills, prominent Confirmation Card, live EC2 Dashboard, and Activity Audit Logs.

## System Architecture

```mermaid
flowchart LR
    User["User (Streamlit UI)"] --> Agent["CloudAgent (Groq Tool Calling)"]
    Agent -->|"Informational Query"| RAG["RAG Pipeline (MiniLM + ChromaDB)"]
    RAG -->|"Cited AWS Docs"| Agent
    Agent -->|"Tool Selection"| Tools["Validated Python Tools"]
    Tools --> Policy["Security & Policy Validator"]
    Policy -->|"Read-Only"| Boto["AWS Boto3 (EC2Manager)"]
    Policy -->|"Write Request"| Confirm["Confirmation Manager (Pending Action)"]
    Confirm -->|"Explicit UI Confirm + Hash Check"| Boto
    Boto -->|"Verified AWS Response"| Audit["ActivityLogger (logs/activity.jsonl)"]
    Audit --> User
```

### Confirmation & Write-Execution Flow

```mermaid
sequenceDiagram
    participant U as User (Streamlit UI)
    participant A as CloudAgent (Groq LLM)
    participant S as PolicyValidator & ConfirmationManager
    participant AWS as EC2Manager (Boto3)

    U->>A: "Create a small EC2 instance"
    A->>S: stage_create_instance(t3.small, count=1)
    S->>S: Enforce allowlist, count=1, mandatory tags
    S->>AWS: validate_ami(AMI_ID)
    S-->>A: PendingAction (parameter_hash, status=pending)
    A-->>U: "Staged launch. Please Confirm or Cancel."
    U->>S: Click "Confirm & Execute"
    S->>S: Verify action_id & parameter_hash
    S->>AWS: run_instances(MinCount=1, MaxCount=1, Tags)
    AWS-->>U: Created instance details + Audit log entry
```

## Technologies

- **Language:** Python 3.11
- **LLM & Tool Calling:** Groq API (`openai/gpt-oss-120b` default, configurable)
- **Cloud SDK:** Boto3 / Botocore
- **Frontend:** Streamlit
- **RAG & Embeddings:** LangChain (`langchain-text-splitters`), Sentence Transformers (`all-MiniLM-L6-v2`), ChromaDB
- **Configuration & Testing:** `python-dotenv`, `pytest`

## Folder Structure

```text
CloudBot/
├── app.py
├── requirements.txt
├── .env
├── .env.example
├── .gitignore
├── README.md
├── config/
│   ├── __init__.py
│   └── settings.py
├── agent/
│   ├── __init__.py
│   ├── cloud_agent.py
│   ├── llm_client.py
│   ├── tools.py
│   ├── prompts.py
│   └── agent_state.py
├── aws/
│   ├── __init__.py
│   ├── aws_client.py
│   ├── ec2_manager.py
│   ├── instance_manager.py
│   └── aws_exceptions.py
├── security/
│   ├── __init__.py
│   ├── guardrails.py
│   ├── confirmation.py
│   └── policy_validator.py
├── rag/
│   ├── __init__.py
│   ├── document_loader.py
│   ├── text_splitter.py
│   ├── embeddings.py
│   ├── vector_store.py
│   └── retriever.py
├── knowledge_base/
│   └── aws_documentation/
├── ui/
│   ├── __init__.py
│   ├── chat_interface.py
│   ├── dashboard.py
│   ├── confirmation_ui.py
│   └── components.py
├── utils/
│   ├── __init__.py
│   ├── logger.py
│   └── helpers.py
├── logs/
├── tests/
│   ├── test_guardrails.py
│   ├── test_ec2_manager.py
│   ├── test_confirmation.py
│   └── test_agent.py
└── data/
    └── chroma_db/
```

## Installation

1. **Clone or open the `CloudBot` directory** (`Python 3.11` required):
   ```powershell
   cd "c:\ANU\Cloud Computing\Projects\CloudBot"
   ```
2. **Create and activate a virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

## Environment Configuration

Copy `.env.example` to `.env` and populate your runtime configuration (never commit `.env`):

```ini
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b
AWS_ACCESS_KEY_ID=your_aws_access_key_id
AWS_SECRET_ACCESS_KEY=your_aws_secret_access_key
AWS_SESSION_TOKEN=your_aws_session_token
AWS_REGION=us-east-1
AMI_ID=ami-0c02fb55956c7d316
CHROMA_PERSIST_DIRECTORY=./data/chroma_db
```

## AWS Academy Setup

1. Launch your **AWS Academy Learner Lab** session and wait for the status indicator to turn green.
2. Open **AWS Details → AWS CLI → Show** and copy `aws_access_key_id`, `aws_secret_access_key`, and `aws_session_token` into `.env`.
3. Choose an `AMI_ID` that exists in your active `AWS_REGION` (commonly `us-east-1`, e.g., an Amazon Linux 2023 AMI from the EC2 Launch Wizard).
4. Start CloudBot and click **Test AWS** in the sidebar to verify STS identity and EC2 read access.
5. Note: AWS Academy temporary credentials expire after each lab timer ends; refresh `.env` whenever you start a new lab session.

## Running the Application

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## Testing

All automated unit tests use mocked Boto3/Groq clients and never create or terminate real AWS resources:

```powershell
.\.venv\Scripts\pytest.exe -v
```

## Security Guardrails

| Guardrail | Enforcement Mechanism |
| :--- | :--- |
| **Instance Type Allowlist** | Python `validate_instance_type()` permits only `t2.micro`, `t2.small`, `t3.micro`, `t3.small` (configurable). |
| **Max Instance Count** | `validate_instance_count()` hard-caps creation to `1` instance (`MinCount=1, MaxCount=1`). |
| **Mandatory Tags** | `enforce_mandatory_tags()` forces `Project=CloudBot`, `ManagedBy=CloudBot`, `Environment=Testing`, `Owner=Student`. |
| **Human Confirmation** | `ConfirmationManager` binds approval to a SHA-256 `parameter_hash`; any parameter mutation invalidates confirmation. |
| **Termination Safety** | `validate_single_instance_termination()` rejects `"all"` / `"*"` / malformed IDs and inspects live instance state before staging. |

## Example Conversations

- *"What EC2 instance type should I use for a lightweight Flask application?"* → Calls `search_aws_knowledge`, cites `ec2_instance_types.md`, and recommends `t3.micro` or `t3.small`.
- *"Explain how EC2 security groups work."* → Calls `search_aws_knowledge`, cites `security_groups.md`, and explains stateful allow rules.
- *"Show me all running instances."* → Calls `describe_ec2_instances(state_filter="running")` via Boto3.
- *"Create a small EC2 instance."* → Calls `create_ec2_instance` to validate policy + AMI and stages a **Confirm / Cancel** card in the UI.
- *"Terminate my testing instance."* → Looks up the matching instance ID, displays live metadata, and stages single-instance confirmation.

## Limitations

- AWS Academy Guided Labs may restrict regions outside `us-east-1` or block certain EC2 permissions depending on the lab policy.
- Temporary STS credentials expire when the sandbox session stops and must be updated in `.env`.
- Default instance provisioning launches with the region's default VPC/subnet/security group unless extended with custom networking parameters.
