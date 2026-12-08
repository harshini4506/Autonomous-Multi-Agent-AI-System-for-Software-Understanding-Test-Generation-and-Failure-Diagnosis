import ast
from pathlib import Path
from typing import List, Dict, Any, Tuple
import networkx as nx
from backend.app.schemas.common import GraphNode, GraphEdge

class RepositoryKnowledgeGraph:
    def __init__(self, repository_id: str):
        self.repository_id = repository_id
        self.graph = nx.DiGraph()

    def add_file_node(self, file_path: str, line_count: int, language: str):
        self.graph.add_node(
            f"file:{file_path}",
            label=Path(file_path).name,
            type="file",
            file_path=file_path,
            line_count=line_count,
            language=language
        )

    def add_function_node(self, function_name: str, file_path: str, start_line: int, end_line: int):
        node_id = f"fn:{file_path}::{function_name}"
        self.graph.add_node(
            node_id,
            label=f"{function_name}()",
            type="function",
            file_path=file_path,
            start_line=start_line,
            end_line=end_line
        )
        # Relationship: function belongs_to file
        self.graph.add_edge(node_id, f"file:{file_path}", relation="belongs_to", confidence=1.0)

    def add_class_node(self, class_name: str, file_path: str, start_line: int, end_line: int):
        node_id = f"class:{file_path}::{class_name}"
        self.graph.add_node(
            node_id,
            label=f"class {class_name}",
            type="class",
            file_path=file_path,
            start_line=start_line,
            end_line=end_line
        )
        self.graph.add_edge(node_id, f"file:{file_path}", relation="belongs_to", confidence=1.0)

    def add_import_edge(self, source_file: str, imported_module: str):
        # file imports module
        source_id = f"file:{source_file}"
        target_id = f"file:{imported_module}"
        # If target file not already in graph, create a module placeholder
        if not self.graph.has_node(target_id):
            self.graph.add_node(target_id, label=imported_module, type="module", file_path=imported_module)
        self.graph.add_edge(source_id, target_id, relation="imports", confidence=1.0)

    def add_call_edge(self, caller_fn: str, caller_file: str, called_fn: str):
        caller_id = f"fn:{caller_file}::{caller_fn}"
        target_candidates = [n for n in self.graph.nodes if n.endswith(f"::{called_fn}")]
        if target_candidates:
            target_id = target_candidates[0]
            self.graph.add_edge(caller_id, target_id, relation="calls", confidence=0.85)
        else:
            # External or unresolved call marked with lower confidence
            target_id = f"fn:external::{called_fn}"
            if not self.graph.has_node(target_id):
                self.graph.add_node(target_id, label=f"{called_fn}() [ext]", type="function")
            self.graph.add_edge(caller_id, target_id, relation="calls", confidence=0.6)

    def add_route_node(self, route_path: str, http_method: str, handler_name: str, file_path: str):
        route_id = f"route:{http_method}:{route_path}"
        self.graph.add_node(
            route_id,
            label=f"{http_method} {route_path}",
            type="api",
            method=http_method,
            path=route_path
        )
        handler_id = f"fn:{file_path}::{handler_name}"
        if self.graph.has_node(handler_id):
            self.graph.add_edge(route_id, handler_id, relation="routes_to", confidence=1.0)

    def add_test_validation_edge(self, test_name: str, target_fn_or_file: str):
        test_id = f"test:{test_name}"
        if not self.graph.has_node(test_id):
            self.graph.add_node(test_id, label=f"test: {test_name}", type="test")
        
        target_id = f"file:{target_fn_or_file}"
        if self.graph.has_node(target_id):
            self.graph.add_edge(test_id, target_id, relation="validates", confidence=0.95)
        else:
            fn_targets = [n for n in self.graph.nodes if target_fn_or_file in n]
            if fn_targets:
                self.graph.add_edge(test_id, fn_targets[0], relation="validates", confidence=0.9)

    def to_schema(self) -> Tuple[List[GraphNode], List[GraphEdge]]:
        nodes: List[GraphNode] = []
        edges: List[GraphEdge] = []

        for node_id, data in self.graph.nodes(data=True):
            nodes.append(GraphNode(
                id=str(node_id),
                label=data.get("label", str(node_id)),
                type=data.get("type", "entity"),
                details=data
            ))

        for u, v, data in self.graph.edges(data=True):
            edges.append(GraphEdge(
                source=str(u),
                target=str(v),
                relation=data.get("relation", "relates_to"),
                confidence=float(data.get("confidence", 1.0))
            ))

        return nodes, edges
