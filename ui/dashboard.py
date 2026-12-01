"""EC2 Inventory Dashboard and Activity Logs UI components."""

from __future__ import annotations

from typing import Any, Dict, List

import streamlit as st

from aws.aws_exceptions import CloudBotAWSError
from aws.ec2_manager import EC2Manager
from utils.logger import ActivityLogger


def render_ec2_dashboard(ec2_manager: EC2Manager) -> None:
    """Render live EC2 metrics and instance inventory table."""
    header_col, btn_col = st.columns([4.5, 1])
    with header_col:
        st.markdown("#### EC2 Instance Inventory")
    with btn_col:
        refresh = st.button("Refresh", key="refresh_ec2_dashboard", use_container_width=True)

    if "ec2_dashboard_data" not in st.session_state or refresh:
        try:
            st.session_state["ec2_dashboard_data"] = ec2_manager.get_dashboard_summary()
            st.session_state["ec2_dashboard_error"] = None
        except CloudBotAWSError as exc:
            st.session_state["ec2_dashboard_error"] = exc.message
        except Exception as exc:
            st.session_state["ec2_dashboard_error"] = str(exc)

    error_msg = st.session_state.get("ec2_dashboard_error")
    if error_msg:
        st.warning(error_msg)

    summary: Dict[str, Any] = st.session_state.get(
        "ec2_dashboard_data",
        {"total": 0, "running": 0, "stopped": 0, "instances": []},
    )

    m1, m2, m3 = st.columns(3)
    m1.metric("Total Instances", summary.get("total", 0))
    m2.metric("Running Instances", summary.get("running", 0))
    m3.metric("Stopped Instances", summary.get("stopped", 0))

    st.markdown("")
    instances: List[Dict[str, Any]] = summary.get("instances", [])
    if not instances:
        st.info("No EC2 instances found (or AWS credentials are not connected yet).")
    else:
        rows = [
            {
                "Instance ID": inst["instance_id"],
                "Name": inst["name"],
                "Instance Type": inst["instance_type"],
                "State": inst["state"],
                "Public IP": inst["public_ip"],
                "Private IP": inst["private_ip"],
                "Availability Zone": inst["availability_zone"],
            }
            for inst in instances
        ]
        st.dataframe(rows, use_container_width=True, hide_index=True)

    with st.expander("Security Groups & EBS Volumes", expanded=False):
        if error_msg:
            st.info("Connect valid AWS credentials and click Refresh to inspect Security Groups and EBS Volumes.")
            return

        if "ec2_network_storage_data" not in st.session_state or refresh:
            try:
                st.session_state["ec2_network_storage_data"] = {
                    "sgs": ec2_manager.list_security_groups(),
                    "vols": ec2_manager.list_ebs_volumes(),
                    "error": None,
                }
            except CloudBotAWSError as exc:
                st.session_state["ec2_network_storage_data"] = {
                    "sgs": [],
                    "vols": [],
                    "error": exc.message,
                }

        ns_data = st.session_state.get("ec2_network_storage_data", {})
        if ns_data.get("error"):
            st.warning(ns_data["error"])
        else:
            sgs = ns_data.get("sgs") or []
            vols = ns_data.get("vols") or []
            if sgs:
                st.markdown("**Security Groups**")
                sg_rows = [
                    {
                        "Group ID": sg["group_id"],
                        "Name": sg["group_name"],
                        "VPC ID": sg["vpc_id"],
                        "Inbound Rules": len(sg["inbound_rules"]),
                        "Description": sg["description"],
                    }
                    for sg in sgs
                ]
                st.dataframe(sg_rows, use_container_width=True, hide_index=True)
            else:
                st.info("No security groups retrieved.")

            if vols:
                st.markdown("**EBS Volumes**")
                vol_rows = [
                    {
                        "Volume ID": v["volume_id"],
                        "Type": v["volume_type"],
                        "Size (GiB)": v["size_gb"],
                        "State": v["state"],
                        "AZ": v["availability_zone"],
                        "Attached Instance": v["attachments"][0]["instance_id"] if v["attachments"] else "-",
                    }
                    for v in vols
                ]
                st.dataframe(vol_rows, use_container_width=True, hide_index=True)
            else:
                st.info("No EBS volumes retrieved.")


def render_activity_logs(activity_logger: ActivityLogger) -> None:
    """Render audit trail of CloudBot EC2 and security events."""
    st.markdown("#### Operation Audit Trail")
    records = activity_logger.read_recent(limit=50)
    if not records:
        st.info("No activity records logged yet.")
        return

    rows = [
        {
            "Timestamp (UTC)": rec.get("timestamp", ""),
            "Operation": rec.get("operation_type", ""),
            "Instance ID": rec.get("instance_id", "-"),
            "Status": rec.get("status", ""),
            "Details": rec.get("details", ""),
            "Error": rec.get("error", "") or "-",
        }
        for rec in records
    ]
    st.dataframe(rows, use_container_width=True, hide_index=True)
