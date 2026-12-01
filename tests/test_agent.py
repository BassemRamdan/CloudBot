"""Unit tests for CloudAgent native tool calling and RAG retrieval."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from agent.agent_state import AgentState
from agent.cloud_agent import CloudAgent
from aws.ec2_manager import EC2Manager
from config.settings import Settings
from rag.document_loader import DocumentLoader
from rag.retriever import AWSKnowledgeRetriever
from rag.text_splitter import DocumentSplitter
from rag.vector_store import ChromaVectorStore
from security.policy_validator import PolicyValidator
from utils.logger import ActivityLogger


def _make_tool_call(call_id: str, name: str, args: dict) -> SimpleNamespace:
    return SimpleNamespace(
        id=call_id,
        function=SimpleNamespace(name=name, arguments=json.dumps(args)),
    )


def _make_llm_response(content: str = "", tool_calls=None) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content=content, tool_calls=tool_calls or [])
            )
        ]
    )


class _DeterministicFakeEmbedder:
    """Lightweight keyword-hashed embedder for fast offline RAG unit tests."""

    _KEYWORDS = ("security", "group", "firewall", "t3.micro", "flask", "ebs", "ami", "pricing")

    def _vec(self, text: str) -> list[float]:
        lowered = text.lower()
        vec = [1.0 if kw in lowered else 0.0 for kw in self._KEYWORDS]
        if sum(vec) == 0:
            vec[0] = 0.1
        return vec

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        return self._vec(query)


def test_rag_pipeline_loads_splits_and_retrieves_aws_docs(tmp_path: Path) -> None:
    kb_dir = Path(__file__).resolve().parent.parent / "knowledge_base" / "aws_documentation"
    retriever = AWSKnowledgeRetriever(
        loader=DocumentLoader(docs_dir=kb_dir),
        splitter=DocumentSplitter(chunk_size=600, chunk_overlap=100),
        embedder=_DeterministicFakeEmbedder(),
        vector_store=ChromaVectorStore(
            persist_directory=tmp_path / "chroma_test",
            collection_name="test_aws_docs",
        ),
    )

    indexed = retriever.ensure_indexed()
    assert indexed >= 8

    results = retriever.retrieve("Explain how EC2 security groups firewall rules work", top_k=3)
    assert len(results) >= 1
    sources = {r["source"] for r in results}
    assert "security_groups.md" in sources


def test_agent_tool_calling_create_stages_confirmation_without_executing_aws(tmp_path: Path) -> None:
    mock_ec2 = MagicMock()
    mock_ec2.describe_images.return_value = {
        "Images": [{"ImageId": "ami-0123456789abcdef0", "State": "available", "Name": "al2023"}]
    }
    settings = Settings(
        groq_api_key="gsk_fake",
        aws_access_key_id="AKIA_FAKE",
        aws_secret_access_key="SECRET_FAKE",
        aws_region="us-east-1",
        ami_id="ami-0123456789abcdef0",
        log_directory=tmp_path,
        activity_log_file=tmp_path / "activity.jsonl",
    )
    ec2_manager = EC2Manager(
        settings=settings,
        activity_logger=ActivityLogger(tmp_path / "activity.jsonl"),
        policy_validator=PolicyValidator(settings),
        ec2_client=mock_ec2,
    )

    mock_llm = MagicMock()
    mock_llm.chat_completion.side_effect = [
        _make_llm_response(
            tool_calls=[
                _make_tool_call(
                    "call_1",
                    "create_ec2_instance",
                    {"instance_type": "t3.small", "instance_name": "flask-api", "count": 1},
                )
            ]
        ),
        _make_llm_response(
            content="I have staged a t3.small EC2 instance named 'flask-api'. Please click Confirm to launch it."
        ),
    ]

    agent = CloudAgent(
        llm_client=mock_llm,
        ec2_manager=ec2_manager,
        retriever=MagicMock(),
        activity_logger=ActivityLogger(tmp_path / "activity.jsonl"),
    )
    state = AgentState()

    outcome = agent.process_message("Create a small EC2 instance for my Flask app.", state)

    assert "Confirm" in outcome["reply"]
    assert outcome["tool_events"] == [
        {
            "tool": "create_ec2_instance",
            "arguments": {"instance_type": "t3.small", "instance_name": "flask-api", "count": 1},
            "status": "confirmation_required",
        }
    ]
    assert state.confirmation_manager.has_pending_action() is True
    # Crucial: Boto3 run_instances must NOT be called until user clicks Confirm!
    mock_ec2.run_instances.assert_not_called()


def test_agent_tool_calling_blocks_disallowed_instance_type(tmp_path: Path) -> None:
    mock_ec2 = MagicMock()
    settings = Settings(
        groq_api_key="gsk_fake",
        ami_id="ami-0123456789abcdef0",
        log_directory=tmp_path,
        activity_log_file=tmp_path / "activity.jsonl",
    )
    ec2_manager = EC2Manager(
        settings=settings,
        activity_logger=ActivityLogger(tmp_path / "activity.jsonl"),
        policy_validator=PolicyValidator(settings),
        ec2_client=mock_ec2,
    )

    mock_llm = MagicMock()
    mock_llm.chat_completion.side_effect = [
        _make_llm_response(
            tool_calls=[
                _make_tool_call(
                    "call_bad",
                    "create_ec2_instance",
                    {"instance_type": "m5.2xlarge", "count": 1},
                )
            ]
        ),
        _make_llm_response(content="That instance type is blocked by CloudBot security policy."),
    ]

    agent = CloudAgent(
        llm_client=mock_llm,
        ec2_manager=ec2_manager,
        retriever=MagicMock(),
        activity_logger=ActivityLogger(tmp_path / "activity.jsonl"),
    )
    state = AgentState()
    outcome = agent.process_message("Launch an m5.2xlarge server.", state)

    assert outcome["tool_events"][0]["status"] == "policy_blocked"
    assert state.confirmation_manager.has_pending_action() is False
    mock_ec2.run_instances.assert_not_called()


def test_agent_tool_calling_rag_knowledge_query(tmp_path: Path) -> None:
    kb_dir = Path(__file__).resolve().parent.parent / "knowledge_base" / "aws_documentation"
    retriever = AWSKnowledgeRetriever(
        loader=DocumentLoader(docs_dir=kb_dir),
        splitter=DocumentSplitter(chunk_size=600, chunk_overlap=100),
        embedder=_DeterministicFakeEmbedder(),
        vector_store=ChromaVectorStore(
            persist_directory=tmp_path / "chroma_agent",
            collection_name="test_agent_rag",
        ),
    )

    mock_llm = MagicMock()
    mock_llm.chat_completion.side_effect = [
        _make_llm_response(
            tool_calls=[
                _make_tool_call(
                    "call_rag",
                    "search_aws_knowledge",
                    {"query": "EC2 security groups stateful firewall"},
                )
            ]
        ),
        _make_llm_response(
            content="EC2 security groups act as stateful virtual firewalls (Source: security_groups.md)."
        ),
    ]

    agent = CloudAgent(
        llm_client=mock_llm,
        ec2_manager=MagicMock(),
        retriever=retriever,
        activity_logger=ActivityLogger(tmp_path / "activity.jsonl"),
    )
    state = AgentState()
    outcome = agent.process_message("Explain how EC2 security groups work.", state)

    assert outcome["tool_events"][0]["tool"] == "search_aws_knowledge"
    assert outcome["tool_events"][0]["status"] == "success"
    assert "security_groups.md" in outcome["reply"]


def test_clean_markdown_breaks_removes_br_in_prose_and_tables() -> None:
    from ui.chat_interface import _clean_markdown_breaks

    prose = "• First rule.<br>• Second rule.<BR/>• Third rule."
    cleaned_prose = _clean_markdown_breaks(prose)
    assert "<br" not in cleaned_prose.lower()
    assert "• First rule.  \n• Second rule.  \n• Third rule." == cleaned_prose

    table = "| Best Practices | • Least privilege.<br>• Restrict egress.<br>Verify CIDRs. |"
    cleaned_table = _clean_markdown_breaks(table)
    assert "<br" not in cleaned_table.lower()
    assert "\n" not in cleaned_table
    assert "• Least privilege. • Restrict egress.; Verify CIDRs." in cleaned_table


def test_agent_tool_calling_stages_security_group_and_blocks_public_ssh(tmp_path: Path) -> None:
    mock_ec2 = MagicMock()
    mock_ec2.describe_security_groups.return_value = {
        "SecurityGroups": [
            {
                "GroupId": "sg-0123456789abcdef0",
                "GroupName": "flask-sg",
                "Description": "Flask SG",
                "VpcId": "vpc-1111",
                "IpPermissions": [],
                "IpPermissionsEgress": [],
            }
        ]
    }
    settings = Settings(
        groq_api_key="gsk_fake",
        ami_id="ami-0123456789abcdef0",
        log_directory=tmp_path,
        activity_log_file=tmp_path / "activity.jsonl",
    )
    ec2_manager = EC2Manager(
        settings=settings,
        activity_logger=ActivityLogger(tmp_path / "activity.jsonl"),
        policy_validator=PolicyValidator(settings),
        ec2_client=mock_ec2,
    )

    mock_llm = MagicMock()
    mock_llm.chat_completion.side_effect = [
        _make_llm_response(
            tool_calls=[
                _make_tool_call(
                    "call_sg",
                    "create_security_group",
                    {
                        "group_name": "flask-web-sg",
                        "description": "Allow Flask port 5000",
                        "ingress_rules": [
                            {"protocol": "tcp", "from_port": 5000, "to_port": 5000, "cidr_ip": "0.0.0.0/0"}
                        ],
                    },
                )
            ]
        ),
        _make_llm_response(content="Staged Security Group 'flask-web-sg'. Please click Confirm & Execute."),
    ]

    agent = CloudAgent(
        llm_client=mock_llm,
        ec2_manager=ec2_manager,
        retriever=MagicMock(),
        activity_logger=ActivityLogger(tmp_path / "activity.jsonl"),
    )
    state = AgentState()
    outcome = agent.process_message("Create a security group for Flask on port 5000.", state)

    assert outcome["tool_events"][0]["tool"] == "create_security_group"
    assert outcome["tool_events"][0]["status"] == "confirmation_required"
    assert state.confirmation_manager.has_pending_action() is True
    mock_ec2.create_security_group.assert_not_called()

    # Now attempt adding public SSH 0.0.0.0/0 -> must be blocked by guardrail
    mock_llm.chat_completion.side_effect = [
        _make_llm_response(
            tool_calls=[
                _make_tool_call(
                    "call_bad_ssh",
                    "add_security_group_rule",
                    {
                        "group_id": "sg-0123456789abcdef0",
                        "protocol": "tcp",
                        "from_port": 22,
                        "cidr_ip": "0.0.0.0/0",
                    },
                )
            ]
        ),
        _make_llm_response(content="Blocked: SSH cannot be opened to 0.0.0.0/0."),
    ]
    blocked_outcome = agent.process_message("Open SSH port 22 to 0.0.0.0/0.", state)
    assert blocked_outcome["tool_events"][0]["status"] == "policy_blocked"
    mock_ec2.authorize_security_group_ingress.assert_not_called()
