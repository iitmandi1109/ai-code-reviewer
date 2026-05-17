# ============================================================
# src/agent/graph.py
#
# LangGraph ReAct agent — the brain of our system.
#
# THEORY — State Machine:
# A state machine has:
# - States: what the system currently knows/has
# - Nodes: functions that transform the state
# - Edges: rules for moving between nodes
#
# Our agent state tracks:
# - messages: full conversation history
# - pr_context: info about the PR being reviewed
# - review_complete: whether agent finished
# - iteration_count: prevents infinite loops
#
# THEORY — Why track iteration_count?
# Agents can loop forever if not constrained.
# A buggy tool might always return an error causing
# the LLM to retry infinitely. Max iterations = safety net.
# ============================================================

from typing import TypedDict, Annotated, Sequence
import operator

from langchain_openai import ChatOpenAI
# ChatOpenAI — LangChain wrapper for OpenAI's chat models
# Supports tool/function calling natively

from langchain_core.messages import (
    BaseMessage,      # base class for all messages
    HumanMessage,     # message from user
    SystemMessage,    # system instructions
    ToolMessage       # result from a tool call
)

from langgraph.graph import StateGraph, END
# StateGraph — creates a graph of nodes + edges
# END — special node that terminates the graph

from langgraph.prebuilt import ToolNode
# ToolNode — pre-built node that executes tool calls
# Handles the tool execution loop automatically

from src.agent.tools import TOOLS
from src.agent.prompts import SYSTEM_PROMPT
from src.config import settings


# ============================================================
# AGENT STATE
#
# TypedDict defines the shape of our agent's state.
# Every node receives this state and returns updates to it.
#
# Annotated[list, operator.add] means:
# When multiple nodes update "messages",
# their updates get ADDED (appended) not replaced.
# This builds up the conversation history correctly.
# ============================================================
class AgentState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], operator.add]
    pr_context: dict        # PR metadata (number, repo, title)
    review_complete: bool   # has the agent finished?
    iteration_count: int    # how many tool loops so far


# ============================================================
# INITIALIZE LLM
#
# We bind tools to the LLM so it knows what tools exist.
# The LLM sees tool names, descriptions, and parameter schemas.
# It decides when and how to call them.
#
# temperature=0 → deterministic output
# WHY? Code reviews should be consistent.
# temperature=0 means LLM always picks the most likely token.
# Higher temperature = more creative but less consistent.
# ============================================================
llm = ChatOpenAI(
    model=settings.model_name,
    temperature=0,
    api_key=settings.openai_api_key
)

# Bind tools — LLM now knows about all 4 tools
llm_with_tools = llm.bind_tools(TOOLS)


# ============================================================
# NODE 1 — llm_node
#
# This is where the LLM thinks and decides what to do next.
# It receives the current state (all messages so far)
# and either:
# a) Calls a tool (if it needs more information)
# b) Produces a final answer (if it has enough information)
# ============================================================
def llm_node(state: AgentState) -> dict:
    """
    LLM reasoning node — decides what action to take next.

    Receives full conversation history.
    Returns either a tool call or final response.
    """
    print(f"\n[Agent] Thinking... (iteration {state['iteration_count']})")

    # Get response from LLM
    # It sees all messages including previous tool results
    response = llm_with_tools.invoke(state["messages"])

    # Check if LLM wants to call a tool
    if hasattr(response, 'tool_calls') and response.tool_calls:
        tool_names = [tc['name'] for tc in response.tool_calls]
        print(f"[Agent] Calling tools: {tool_names}")
    else:
        print(f"[Agent] Producing final review")

    # Return updated state — add LLM response to messages
    return {
        "messages": [response],
        "iteration_count": state["iteration_count"] + 1
    }


# ============================================================
# NODE 2 — tool_node
#
# Pre-built LangGraph node that executes tool calls.
# Looks at the last message, finds tool calls in it,
# executes each tool, returns ToolMessage with results.
# ============================================================
tool_node = ToolNode(TOOLS)


# ============================================================
# EDGE — should_continue
#
# This function decides what happens after the LLM responds.
# It's a conditional edge — different paths based on state.
#
# Returns:
# "run_tools" → LLM wants to call tools, execute them
# "end"       → LLM is done, end the graph
#
# THEORY — Guard rails:
# MAX_ITERATIONS prevents infinite loops.
# If agent hasn't finished after N iterations,
# we force it to end — prevents runaway API costs.
# ============================================================
MAX_ITERATIONS = 10

def should_continue(state: AgentState) -> str:
    """
    Decide whether to run tools or end the agent loop.

    Returns 'run_tools' or 'end'
    """
    # Safety check — prevent infinite loops
    if state["iteration_count"] >= MAX_ITERATIONS:
        print(f"[Agent] Max iterations reached, forcing end")
        return "end"

    # Check last message for tool calls
    last_message = state["messages"][-1]

    if hasattr(last_message, 'tool_calls') and last_message.tool_calls:
        return "run_tools"

    # No tool calls = LLM produced final answer
    return "end"


# ============================================================
# BUILD THE GRAPH
#
# Connect nodes and edges into a complete state machine.
# ============================================================
def build_agent_graph():
    """
    Build and compile the LangGraph agent.

    Graph structure:
    START → llm_node → should_continue → run_tools → llm_node (loop)
                                       → end
    """

    # Create graph with our state schema
    graph = StateGraph(AgentState)

    # Add nodes
    graph.add_node("llm_node", llm_node)
    graph.add_node("run_tools", tool_node)

    # Set entry point — where graph starts
    graph.set_entry_point("llm_node")

    # Conditional edge from llm_node
    # should_continue() decides which path to take
    graph.add_conditional_edges(
        "llm_node",           # from this node
        should_continue,       # run this function to decide
        {
            "run_tools": "run_tools",  # if returns "run_tools"
            "end": END                  # if returns "end"
        }
    )

    # After tools run → always go back to LLM
    # LLM processes tool results and decides next action
    graph.add_edge("run_tools", "llm_node")

    # Compile the graph
    return graph.compile()


# ============================================================
# MAIN FUNCTION — review_code
#
# High-level interface called from process_pr() in server.py
# ============================================================
def review_code(
    code: str,
    filename: str,
    pr_context: dict
) -> str:
    """
    Run the ReAct agent to review a code chunk.

    Args:
        code: the code to review
        filename: which file it's from
        pr_context: PR metadata (number, repo, title)

    Returns:
        Complete code review as a string
    """

    # Build the agent
    agent = build_agent_graph()

    # Build initial message
    # This is the "user" message the agent responds to
    user_message = f"""
Please review this code change from a Pull Request.

PR Info:
- Repository: {pr_context.get('repo', 'unknown')}
- PR Number: #{pr_context.get('number', '?')}
- PR Title: {pr_context.get('title', 'unknown')}

File being reviewed: {filename}

Code changes:
```python
{code}
```

Please use your tools to thoroughly review this code and 
provide specific, actionable feedback.
"""

    # Initial state
    initial_state = {
        "messages": [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=user_message)
        ],
        "pr_context": pr_context,
        "review_complete": False,
        "iteration_count": 0
    }

    print(f"\n{'='*60}")
    print(f"Starting code review agent")
    print(f"File: {filename}")
    print(f"{'='*60}")

    # Run the agent
    final_state = agent.invoke(initial_state)

    # Extract final review from last message
    final_message = final_state["messages"][-1]
    review = final_message.content

    print(f"\n[Agent] Review complete after "
          f"{final_state['iteration_count']} iterations")

    return review


