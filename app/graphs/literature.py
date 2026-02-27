from __future__ import annotations

from langgraph.graph import StateGraph, END


def build_literature_graph(search_tool, crawl_tool, synth_tool):
    sg = StateGraph(dict)
    sg.add_node("search", search_tool)
    sg.add_node("crawl", crawl_tool)
    sg.add_node("synth", synth_tool)
    sg.set_entry_point("search")
    sg.add_edge("search", "crawl")
    sg.add_edge("crawl", "synth")
    sg.add_edge("synth", END)
    return sg.compile()
