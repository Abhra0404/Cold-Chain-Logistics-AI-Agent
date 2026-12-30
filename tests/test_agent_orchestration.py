import os
import unittest

os.environ.update(
    {
        "DB_AGENT_PASSWORD": "test-password",
        "Agent_llm": "OLLAMA",
        "OLLAMA_API_KEY": "test-key",
        "OLLAMA_BASE_URL": "http://localhost:11434/v1",
        "OLLAMA_MODEL": "test-model",
        "OPENAI_API_KEY": "test-key",
    }
)

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from src import agent_tools, orchestrator


class FakeBoundModel:
    def __init__(self, tool):
        self.tool = tool

    def invoke(self, messages):
        if not isinstance(messages[0], SystemMessage):
            raise AssertionError("Each tool call must receive the system prompt.")
        arguments = {
            "query_telemetry_db": {
                "sql_query": "SELECT * FROM fde_views.vw_active_fleet LIMIT 1"
            },
            "fetch_corridor_conditions": {
                "latitude": 33.7,
                "longitude": -118.2,
            },
            "search_compliance_sop": {"query": "temperature range cargo"},
        }
        return AIMessage(
            content="",
            tool_calls=[
                {
                    "name": self.tool.name,
                    "args": arguments[self.tool.name],
                    "id": f"call-{self.tool.name}",
                    "type": "tool_call",
                }
            ],
        )


class FakeModel:
    def __init__(self, calls):
        self.calls = calls

    def bind_tools(self, tools, tool_choice):
        if tool_choice != "required" or len(tools) != 1:
            raise AssertionError("Each phase must require exactly one tool.")
        return FakeBoundModel(tools[0])

    def invoke(self, messages):
        self.calls.append("final")
        if not isinstance(messages[0], SystemMessage):
            raise AssertionError("The final model call must receive the system prompt.")
        return AIMessage(content="Validated incident summary")


class NoToolModel:
    def bind_tools(self, tools, tool_choice):
        if tool_choice != "required" or len(tools) != 1:
            raise AssertionError("Each phase must require exactly one tool.")
        return self

    def invoke(self, messages):
        if not isinstance(messages[0], SystemMessage):
            raise AssertionError("Each tool call must receive the system prompt.")
        return AIMessage(content="No tool call")


class AgentOrchestrationTests(unittest.TestCase):
    def setUp(self):
        self.original_model = orchestrator.llm
        self.original_tool_functions = [
            (tool, tool.func)
            for tool in (
                agent_tools.query_telemetry_db,
                agent_tools.fetch_corridor_conditions,
                agent_tools.search_compliance_sop,
            )
        ]

    def tearDown(self):
        orchestrator.llm = self.original_model
        for tool, function in self.original_tool_functions:
            object.__setattr__(tool, "func", function)

    def test_graph_runs_required_tools_in_order_then_synthesizes(self):
        calls = []

        def telemetry(sql_query):
            if not sql_query.startswith("SELECT"):
                raise AssertionError("Telemetry access must be read-only.")
            calls.append("telemetry")
            return "latitude=33.7 longitude=-118.2 temperature=5C"

        def weather(latitude, longitude):
            calls.append("weather")
            return f"weather at {latitude},{longitude}"

        def sop(query):
            if not query:
                raise AssertionError("SOP retrieval requires a query.")
            calls.append("sop")
            return "SOP guidance"

        object.__setattr__(agent_tools.query_telemetry_db, "func", telemetry)
        object.__setattr__(agent_tools.fetch_corridor_conditions, "func", weather)
        object.__setattr__(agent_tools.search_compliance_sop, "func", sop)
        orchestrator.llm = FakeModel(calls)

        result = orchestrator.fde_agent.invoke(
            {"messages": [HumanMessage(content="Investigate a shipment issue")]},
            config={"configurable": {"thread_id": "test-required-tool-order"}},
        )

        self.assertEqual(calls, ["telemetry", "weather", "sop", "final"])
        self.assertEqual(result["messages"][-1].content, "Validated incident summary")

    def test_required_tool_phase_fails_if_model_omits_tool_call(self):
        orchestrator.llm = NoToolModel()

        with self.assertRaisesRegex(RuntimeError, "did not call the required"):
            orchestrator.required_tool_node(
                {"messages": [HumanMessage(content="Investigate shipment")]},
                agent_tools.query_telemetry_db,
                "Query telemetry.",
            )

    def test_missing_pinecone_key_is_reported_when_sop_search_is_used(self):
        agent_tools.get_sop_retriever.cache_clear()
        original_key = agent_tools.PINECONE_API_KEY
        try:
            agent_tools.PINECONE_API_KEY = None
            result = agent_tools.search_compliance_sop.invoke(
                {"query": "temperature excursion"}
            )
        finally:
            agent_tools.PINECONE_API_KEY = original_key
            agent_tools.get_sop_retriever.cache_clear()

        self.assertIn("Set PINECONE_API_KEY", result)

    def test_weather_tool_does_not_invent_coordinates(self):
        result = agent_tools.fetch_corridor_conditions.invoke({})

        self.assertIn("coordinates are unavailable", result)


if __name__ == "__main__":
    unittest.main()
