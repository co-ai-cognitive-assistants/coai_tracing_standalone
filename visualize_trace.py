import json
import glob
from datetime import datetime
from collections import defaultdict


def load_spans():
    spans = []
    for f in glob.glob("span_data_*.json"):
        with open(f) as fh:
            spans.append(json.load(fh))
    return spans


def parse_time(ts):
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def build_tree(spans):
    by_id = {}
    children = defaultdict(list)
    for s in spans:
        sid = s["context"]["span_id"]
        by_id[sid] = s
        pid = s.get("parent_id")
        children[pid].append(sid)
    roots = children[None]
    return by_id, children, roots


def duration_ms(s):
    start = parse_time(s["start_time"])
    end = parse_time(s["end_time"])
    return (end - start).total_seconds() * 1000


def short_info(s):
    """Extract a one-line summary of what happened in this span."""
    attrs = s.get("attributes", {})
    entity_output = attrs.get("traceloop.entity.output", "")
    entity_input = attrs.get("traceloop.entity.input", "")

    # LLM call — show prompts and completion info
    if "chat" in s["name"].lower():
        prompts = []
        i = 0
        while f"gen_ai.prompt.{i}.role" in attrs:
            role = attrs[f"gen_ai.prompt.{i}.role"]
            content = attrs.get(f"gen_ai.prompt.{i}.content", "")
            prompts.append(f"{role}: {content[:60]}{'...' if len(content) > 60 else ''}")
            i += 1
        tokens = attrs.get("llm.usage.total_tokens", "")
        model = attrs.get("gen_ai.request.model", "")
        finish = attrs.get("gen_ai.completion.0.finish_reason", "")
        tool_def = attrs.get("llm.request.functions.0.name", "")
        parts = []
        if model:
            parts.append(f"model={model}")
        if tokens:
            parts.append(f"tokens={tokens}")
        if finish:
            parts.append(f"finish={finish}")
        if tool_def:
            parts.append(f"tools=[{tool_def}]")
        info = "  ".join(parts)
        if prompts:
            info += "\n" + "\n".join(f"         {p}" for p in prompts)
        return info

    # Tool call — show input/output
    if s["name"].endswith(".tool"):
        try:
            inp = json.loads(entity_input)
            out = json.loads(entity_output)
            args = inp.get("inputs", {})
            result = out.get("output", {})
            if isinstance(result, dict):
                result = result.get("kwargs", {}).get("content", str(result))
            return f"args={json.dumps(args)}  result={result}"
        except (json.JSONDecodeError, TypeError):
            pass

    # Workflow root — show user messages
    if s["name"] == "LangGraph.workflow":
        try:
            inp = json.loads(entity_input)
            msgs = inp.get("inputs", {}).get("messages", [])
            for m in msgs:
                if isinstance(m, dict):
                    # raw dict format
                    role = m.get("role", "")
                    content = m.get("content", "")
                    if role == "user":
                        return f'user: "{content}"'
                    # langchain serialized format
                    kwargs = m.get("kwargs", {})
                    if kwargs.get("type") == "human":
                        return f'user: "{kwargs.get("content", "")}"'
        except (json.JSONDecodeError, TypeError):
            pass

    # should_continue — show routing decision
    if "should_continue" in s["name"]:
        try:
            out = json.loads(entity_output)
            dest = out.get("outputs", "")
            if dest == "__end__":
                return "-> __end__"
            elif isinstance(dest, list) or "tool_call" in str(dest):
                return "-> tools"
            return f"-> {str(dest)[:80]}"
        except (json.JSONDecodeError, TypeError):
            pass

    return ""


COLORS = {
    "workflow": "\033[1;35m",  # bold magenta
    "chat":     "\033[1;36m",  # bold cyan
    "tool":     "\033[1;32m",  # bold green
    "task":     "\033[0;33m",  # yellow
}
RESET = "\033[0m"
DIM = "\033[2m"
BOLD = "\033[1m"


def color_for(name):
    lower = name.lower()
    if "workflow" in lower:
        return COLORS["workflow"]
    if "chat" in lower:
        return COLORS["chat"]
    if lower.endswith(".tool"):
        return COLORS["tool"]
    return COLORS["task"]


def print_tree(by_id, children, node_id, indent=0):
    s = by_id[node_id]
    dur = duration_ms(s)
    name = s["name"]
    step = s.get("attributes", {}).get("traceloop.association.properties.langgraph_step", "")
    c = color_for(name)

    prefix = "│   " * indent
    connector = "├── " if indent > 0 else ""

    step_str = f" [step {step}]" if step else ""
    print(f"{prefix}{connector}{c}{name}{RESET}{DIM}{step_str}  {dur:.1f}ms{RESET}")

    info = short_info(s)
    if info:
        for line in info.split("\n"):
            print(f"{prefix}│   {DIM}{line}{RESET}")

    child_ids = children.get(node_id, [])
    # Sort children by start time
    child_ids.sort(key=lambda cid: by_id[cid]["start_time"])
    for cid in child_ids:
        print_tree(by_id, children, cid, indent + 1)


def main():
    spans = load_spans()
    by_id, children, roots = build_tree(spans)

    # Group roots by trace_id
    traces = defaultdict(list)
    for rid in roots:
        tid = by_id[rid]["context"]["trace_id"]
        traces[tid].append(rid)

    # Sort traces by start time
    sorted_traces = sorted(
        traces.items(),
        key=lambda t: min(by_id[r]["start_time"] for r in t[1])
    )

    for i, (trace_id, root_ids) in enumerate(sorted_traces):
        root_ids.sort(key=lambda r: by_id[r]["start_time"])
        total_start = min(parse_time(by_id[r]["start_time"]) for r in root_ids)
        total_end = max(parse_time(by_id[r]["end_time"]) for r in root_ids)
        total_ms = (total_end - total_start).total_seconds() * 1000

        print(f"\n{BOLD}{'='*80}")
        print(f"  TRACE {i+1}  {trace_id}  ({total_ms:.0f}ms total)")
        print(f"{'='*80}{RESET}\n")

        for rid in root_ids:
            print_tree(by_id, children, rid)
            print()


if __name__ == "__main__":
    main()
