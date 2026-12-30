import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from typing import Annotated, TypedDict

from langchain_core.messages import BaseMessage, SystemMessage
from langgraph.graph import StateGraph, START
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langgraph.checkpoint.memory import MemorySaver

# ==========================================
# 1. SETUP & PATH RESOLUTION
# ==========================================
script_dir = Path(__file__).resolve().parent
project_root = script_dir.parents[0]

if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.agent_tools import query_telemetry_db, fetch_corridor_conditions, search_compliance_sop

load_dotenv(project_root / ".env")

prompt_path = project_root / "src" / "prompts" / "system_prompt.txt"
system_prompt = SystemMessage(content=prompt_path.read_text(encoding="utf-8"))

class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]

# ==========================================
# 2. FACTORY INITIALIZATION: AGENT REASONER LLM
# ==========================================

AGENT_LLM_SETTING = os.getenv("Agent_llm", "OLLAMA").strip().upper()

if AGENT_LLM_SETTING == "OPENAI":
    print("🤖 Brain Mode: Utilizing Cloud OpenAI Reasoner (gpt-4o)...")
    from langchain_openai import ChatOpenAI
    llm = ChatOpenAI(model="gpt-4o", temperature=0)

elif AGENT_LLM_SETTING == "DEEPSEEK":
    print("🐳 Brain Mode: Utilizing Flagship DeepSeek Cloud Reasoner (deepseek-v4-pro)...")
    from langchain_openai import ChatOpenAI
    
    # Fully updated to match 2026 DeepSeek API parameters and endpoint contracts
    llm = ChatOpenAI(
        model="deepseek-v4-flash",                           # deepseek-v4-flash, deepseek-v4-pro
        temperature=0,
        openai_api_key=os.getenv("DEEPSEEK_API_KEY"),
        base_url="https://api.deepseek.com",     # Fixed connection string url endpoint
        max_tokens=2048,                                   # Gives the deep reasoner plenty of output runway
        # extra_body={
        #     "thinking": {"type": "enabled"},              # Activates DeepSeek Deep-Thinking mode
        #     "reasoning_effort": "high"                     # Drives maximal reasoning depth for logic maps
        # }
    )

else:  # LOCAL OLLAMA MODE
    ollama_model = os.getenv("OLLAMA_MODEL", "qwen3:8b")
    ollama_base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
    print(f"🤗 Brain Mode: Connecting to local Ollama ({ollama_model})...")
    from langchain_openai import ChatOpenAI
    llm = ChatOpenAI(
        model=ollama_model,
        temperature=0,
        api_key=os.getenv("OLLAMA_API_KEY", "ollama"),
        base_url=ollama_base_url,
        max_tokens=1024,
    )

# ==========================================
# 3. GRAPH ARCHITECTURE ASSEMBLY
# ==========================================
def required_tool_node(state: AgentState, tool, instruction: str):
    phase_prompt = SystemMessage(
        content=(
            f"{system_prompt.content}\n\n"
            f"Current step: {instruction} "
            "Call the available tool now; do not provide the final response yet."
        )
    )
    response = llm.bind_tools([tool], tool_choice="required").invoke(
        [phase_prompt, *state["messages"]]
    )
    if len(response.tool_calls) != 1 or response.tool_calls[0]["name"] != tool.name:
        raise RuntimeError(f"The model did not call the required {tool.name} tool.")
    return {"messages": [response]}


def final_reasoning_node(state: AgentState):
    response = llm.invoke([system_prompt, *state["messages"]])
    return {"messages": [response]}


print("⚙️ Compiling LangGraph FDE Orchestrator...")
graph_builder = StateGraph(AgentState)
graph_builder.add_node(
    "telemetry_reasoner",
    lambda state: required_tool_node(
        state,
        query_telemetry_db,
        "Query fleet telemetry using query_telemetry_db.",
    ),
)
graph_builder.add_node("telemetry_tool", ToolNode([query_telemetry_db]))
graph_builder.add_node(
    "weather_reasoner",
    lambda state: required_tool_node(
        state,
        fetch_corridor_conditions,
        "Check weather using coordinates from the telemetry or user question. "
        "If unavailable, call the tool with null coordinates.",
    ),
)
graph_builder.add_node("weather_tool", ToolNode([fetch_corridor_conditions]))
graph_builder.add_node(
    "sop_reasoner",
    lambda state: required_tool_node(
        state,
        search_compliance_sop,
        "Retrieve the relevant compliance clause using search_compliance_sop.",
    ),
)
graph_builder.add_node("sop_tool", ToolNode([search_compliance_sop]))
graph_builder.add_node("final_reasoner", final_reasoning_node)

graph_builder.add_edge(START, "telemetry_reasoner")
graph_builder.add_edge("telemetry_reasoner", "telemetry_tool")
graph_builder.add_edge("telemetry_tool", "weather_reasoner")
graph_builder.add_edge("weather_reasoner", "weather_tool")
graph_builder.add_edge("weather_tool", "sop_reasoner")
graph_builder.add_edge("sop_reasoner", "sop_tool")
graph_builder.add_edge("sop_tool", "final_reasoner")

fde_agent = graph_builder.compile(checkpointer=MemorySaver())

# ==========================================
# 4. CHAT LOOP TESTING PANEL
# ==========================================
if __name__ == "__main__":
    print("\n" + "="*55)
    print("🚀 FDE Supply Chain Orchestrator State Machine Online")
    print(f"   Configured Execution: [LLM: {AGENT_LLM_SETTING}] -> [Embeddings: {os.getenv('Embeddings_model', 'LOCAL')}]")
    print("="*55 + "\n")
    
    thread_config = {"configurable": {"thread_id": "production_test_1"}}
    
    while True:
        user_input = input("\nDispatcher > ")
        if user_input.lower() in ['exit', 'quit']:
            break
            
        events = fde_agent.stream({"messages": [("user", user_input)]}, config=thread_config, stream_mode="updates")
        for event in events:
            for node_name, node_state in event.items():
                if node_name.endswith("_tool"):
                    print(f"   [System] Executed {node_name}...")
                elif node_name == "final_reasoner":
                    latest_msg = node_state["messages"][-1]
                    if latest_msg.content:
                        print(f"\n🤖 FDE Agent:\n{latest_msg.content}")