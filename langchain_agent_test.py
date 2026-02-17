from traceloop.sdk import Traceloop
from custom_exporter import MongoDBExporter

# Initialize tracing before any LLM calls
Traceloop.init(exporter=MongoDBExporter(
    user_id="github|149702207",
    project_id="2c9f8e43-5ca7-41d2-8f6e-2c890dc1993c",
    api_key="coaiXqRmEyqwGVPQUnGVFIYHe2mqZDmbyShaOjuhk2m732FbY6"
))

import json
import re
import uuid
import openai
from langchain_openai import ChatOpenAI
from langchain_core.tools import tool
from langgraph.prebuilt import create_react_agent
from langgraph.checkpoint.memory import MemorySaver


class MistralChatOpenAI(ChatOpenAI):
    """ChatOpenAI subclass that parses Mistral tool calls from reasoning_content."""

    def _create_chat_result(self, response, generation_info=None):
        # Patch the raw response before LangChain processes it
        response_dict = (
            response if isinstance(response, dict) else response.model_dump()
        )
        for choice in response_dict.get("choices", []):
            msg = choice.get("message", {})
            reasoning = msg.get("reasoning_content", "") or ""
            tool_calls_exist = msg.get("tool_calls")
            if "[TOOL_CALLS]" in reasoning and not tool_calls_exist:
                parsed = self._parse_mistral_tool_calls(reasoning)
                if parsed:
                    msg["tool_calls"] = parsed
                    msg["content"] = None
                    choice["finish_reason"] = "tool_calls"
            elif reasoning and not msg.get("content"):
                # Non-tool-call reasoning content — promote it to content
                msg["content"] = reasoning

        # If response was an object, rebuild it from our modified dict
        if isinstance(response, openai.BaseModel):
            from openai.types.chat import ChatCompletion
            response = ChatCompletion.model_validate(response_dict)

        return super()._create_chat_result(response, generation_info)

    @staticmethod
    def _parse_mistral_tool_calls(reasoning_content):
        """Parse Mistral-format tool calls from reasoning_content.
        Format: [TOOL_CALLS]func_name{"arg": "value"}
        """
        tool_calls = []
        parts = reasoning_content.split("[TOOL_CALLS]")
        for part in parts:
            part = part.strip()
            if not part:
                continue
            match = re.match(r"(\w+)(\{.*\})", part, re.DOTALL)
            if match:
                name = match.group(1)
                try:
                    args = json.loads(match.group(2))
                except json.JSONDecodeError:
                    continue
                tool_calls.append({
                    "id": f"call_{uuid.uuid4().hex[:24]}",
                    "type": "function",
                    "function": {
                        "name": name,
                        "arguments": json.dumps(args),
                    },
                })
        return tool_calls


# Define a tool that the model must use
@tool
def calculate(expression: str) -> str:
    """Evaluate a mathematical expression and return the result. You must use this tool for any calculation."""
    try:
        result = eval(expression, {"__builtins__": {}}, {})
        return str(result)
    except Exception as e:
        return f"Error: {e}"


# Set up the LLM with the Mistral tool-call fix
llm = MistralChatOpenAI(
    base_url="https://demo6.ki-ansbach.de/hostedmodels/v1/",
    api_key="sk_7fK9xQ2mR8vT4zY6aB1cD3eF5gH0jL2p",
    model="Ministral-3-14B-Instruct-2512",
)

# Create agent with memory so it works like a real chat session
memory = MemorySaver()
agent = create_react_agent(llm, [calculate], checkpointer=memory)

# Shared thread config — this is the "session ID" like in a chat UI
thread_id = str(uuid.uuid4())
config = {"configurable": {"thread_id": thread_id}}
print(f"Session thread_id: {thread_id}\n")


def print_conversation(result):
    for msg in result["messages"]:
        role = msg.type
        if hasattr(msg, "tool_calls") and msg.tool_calls:
            print(f"  [{role}] tool_calls: {msg.tool_calls}")
        elif msg.type == "tool":
            print(f"  [tool:{msg.name}] {msg.content}")
        else:
            print(f"  [{role}] {msg.content}")


# Turn 1: user asks a calculation
print("=== Turn 1 ===")
result = agent.invoke(
    {"messages": [{"role": "user", "content": "What is 847 * 293 + 156? Use the calculate tool."}]},
    config=config,
)
print_conversation(result)

# Turn 2: follow-up referencing the previous result (memory keeps the history)
print("\n=== Turn 2 ===")
result = agent.invoke(
    {"messages": [{"role": "user", "content": "Now divide that result by 7. Use the calculate tool."}]},
    config=config,
)
print_conversation(result)
