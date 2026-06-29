import os
import time
import json
import base64
from typing import Dict, Any, Optional
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from cerebras.cloud.sdk import Cerebras

load_dotenv()

MODEL_NAME = "gemma-4-31b"

class SecurityAuditResult(BaseModel):
    is_safe: bool = Field(description="Boolean flag indicating whether the proposed mitigation script is safe to execute.")
    risk_score: int = Field(description="Integer risk score from 1 (lowest risk) to 10 (highest risk).")
    justification: str = Field(description="Detailed explanation justifying why the fix is safe or unsafe.")

def get_client() -> Cerebras:
    api_key = os.environ.get("CEREBRAS_API_KEY")
    if not api_key:
        raise ValueError("CEREBRAS_API_KEY environment variable is not set.")
    return Cerebras(api_key=api_key)

def run_agent_1_vision_log_extractor(client: Cerebras, image_base64: Optional[str] = None, text_context: Optional[str] = None) -> Dict[str, Any]:
    """
    Agent 1: Multimodal Vision Log Extractor
    Extracts system errors, stack traces, and environment context.
    """
    start_time = time.time()
    
    prompt_text = (
        "You are an expert Multimodal Log & Diagnostics Extractor. "
        "Analyze the provided input (image screenshot and/or system context) thoroughly. "
        "Extract and summarize all system errors, stack traces, anomalous events, affected services, and environment context. "
        "Format your analysis with clear markdown headers, bullet points, and code blocks for raw log excerpts."
    )
    
    if text_context and text_context.strip():
        prompt_text += f"\n\nAdditional User Context provided:\n{text_context.strip()}"
        
    content_payload = [{"type": "text", "text": prompt_text}]
    if image_base64:
        content_payload.append({
            "type": "image_url",
            "image_url": {"url": f"data:image/jpeg;base64,{image_base64}"}
        })
        
    messages = [{"role": "user", "content": content_payload}]
    
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=messages,
        temperature=0.2,
    )
    
    latency = time.time() - start_time
    content = response.choices[0].message.content or ""
    
    usage = response.usage
    completion_tokens = getattr(usage, 'completion_tokens', 0) or 0
    prompt_tokens = getattr(usage, 'prompt_tokens', 0) or 0
    total_tokens = getattr(usage, 'total_tokens', completion_tokens + prompt_tokens) or 0
    tokens_per_sec = completion_tokens / latency if latency > 0 else 0
    
    return {
        "agent_name": "Agent 1: Multimodal Vision Log Extractor",
        "content": content,
        "latency": latency,
        "completion_tokens": completion_tokens,
        "prompt_tokens": prompt_tokens,
        "total_tokens": total_tokens,
        "tokens_per_sec": tokens_per_sec
    }

def run_agent_2_deep_reasoning_sre(client: Cerebras, agent_1_output: str, user_context: Optional[str] = None) -> Dict[str, Any]:
    """
    Agent 2: Deep Reasoning SRE
    Processes text output from Agent 1. Explicitly passes parameter reasoning_effort="high".
    Acts as a Principal Site Reliability Engineer to diagnose root cause and formulate clean code-based mitigation script.
    """
    start_time = time.time()
    
    prompt = (
        "You are a Principal Site Reliability Engineer (SRE) handling a critical infrastructure incident. "
        "Review the extracted log findings below and perform deep root cause analysis. "
        "Provide:\n"
        "1. Root Cause Identification (Why did this fail? What is the core mechanism?)\n"
        "2. Impact Assessment & Blast Radius\n"
        "3. Automated Mitigation Script (Provide clean, robust, executable bash/python remediation script with inline safety comments).\n\n"
        f"--- Extracted Log Findings ---\n{agent_1_output}"
    )
    if user_context and user_context.strip():
        prompt += f"\n\n--- Incident Context ---\n{user_context.strip()}"
        
    messages = [{"role": "user", "content": prompt}]
    
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=messages,
        reasoning_effort="high",
        temperature=0.3,
    )
    
    latency = time.time() - start_time
    content = response.choices[0].message.content or ""
    
    usage = response.usage
    completion_tokens = getattr(usage, 'completion_tokens', 0) or 0
    prompt_tokens = getattr(usage, 'prompt_tokens', 0) or 0
    total_tokens = getattr(usage, 'total_tokens', completion_tokens + prompt_tokens) or 0
    tokens_per_sec = completion_tokens / latency if latency > 0 else 0
    
    return {
        "agent_name": "Agent 2: Deep Reasoning SRE",
        "content": content,
        "latency": latency,
        "completion_tokens": completion_tokens,
        "prompt_tokens": prompt_tokens,
        "total_tokens": total_tokens,
        "tokens_per_sec": tokens_per_sec
    }

def run_agent_3_security_auditor(client: Cerebras, proposed_fix: str) -> Dict[str, Any]:
    """
    Agent 3: Security Auditor
    Takes proposed fix from Agent 2. Enforces strict JSON structure using Pydantic schema passed into response_format.
    Fields: is_safe (boolean), risk_score (integer 1-10), justification (string).
    """
    start_time = time.time()
    
    system_instruction = (
        "You are a Senior DevSecOps Security Auditor. Examine proposed SRE fixes for security risks, privilege escalation, or data loss. "
        "You MUST respond ONLY with a valid JSON object matching this schema:\n"
        "{\n"
        '  "is_safe": true/false,\n'
        '  "risk_score": <integer 1 to 10>,\n'
        '  "justification": "<string explaining why it is safe or unsafe>"\n'
        "}"
    )
    
    user_prompt = f"Examine this SRE proposed mitigation script:\n\n{proposed_fix}"
    
    messages = [
        {"role": "system", "content": system_instruction},
        {"role": "user", "content": user_prompt}
    ]
    
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=messages,
        response_format={"type": "json_object"},
        temperature=0.1,
    )
    
    latency = time.time() - start_time
    content_raw = response.choices[0].message.content or "{}"
    
    try:
        data = json.loads(content_raw)
        if "properties" in data:
            data = data["properties"]
        audit_result = SecurityAuditResult(
            is_safe=bool(data.get("is_safe", False)),
            risk_score=int(data.get("risk_score", 5)),
            justification=str(data.get("justification", "No justification provided."))
        )
    except Exception as e:
        audit_result = SecurityAuditResult(
            is_safe=False,
            risk_score=5,
            justification=f"Audit formatting fallback: {content_raw}"
        )
        
    usage = response.usage
    completion_tokens = getattr(usage, 'completion_tokens', 0) or 0
    prompt_tokens = getattr(usage, 'prompt_tokens', 0) or 0
    total_tokens = getattr(usage, 'total_tokens', completion_tokens + prompt_tokens) or 0
    tokens_per_sec = completion_tokens / latency if latency > 0 else 0
    
    return {
        "agent_name": "Agent 3: Security Auditor",
        "content_raw": content_raw,
        "audit_result": audit_result.model_dump(),
        "latency": latency,
        "completion_tokens": completion_tokens,
        "prompt_tokens": prompt_tokens,
        "total_tokens": total_tokens,
        "tokens_per_sec": tokens_per_sec
    }
