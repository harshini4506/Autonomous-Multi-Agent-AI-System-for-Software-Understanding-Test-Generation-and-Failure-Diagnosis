import ast
from typing import List, Tuple, Dict, Any

class AstMutator(ast.NodeTransformer):
    """
    Controlled AST Mutation Engine to introduce non-equivalent semantic bugs
    for evaluating test suite fault-detection capabilities.
    """
    def __init__(self, max_mutations: int = 3):
        super().__init__()
        self.mutations_applied: List[Dict[str, Any]] = []
        self.max_mutations = max_mutations

    def visit_Compare(self, node: ast.Compare) -> ast.AST:
        self.generic_visit(node)
        if len(self.mutations_applied) >= self.max_mutations:
            return node

        new_ops = []
        for op in node.ops:
            if isinstance(op, ast.Gt):
                new_ops.append(ast.Lt())
                self.mutations_applied.append({"type": "ComparisonInversion", "from": ">", "to": "<", "line": node.lineno})
            elif isinstance(op, ast.GtE):
                new_ops.append(ast.LtE())
                self.mutations_applied.append({"type": "ComparisonInversion", "from": ">=", "to": "<=", "line": node.lineno})
            elif isinstance(op, ast.Eq):
                new_ops.append(ast.NotEq())
                self.mutations_applied.append({"type": "ComparisonInversion", "from": "==", "to": "!=", "line": node.lineno})
            else:
                new_ops.append(op)
        node.ops = new_ops
        return node

    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
        self.generic_visit(node)
        if len(self.mutations_applied) >= self.max_mutations:
            return node

        if isinstance(node.op, ast.Add):
            node.op = ast.Sub()
            self.mutations_applied.append({"type": "ArithmeticOperatorSwap", "from": "+", "to": "-", "line": node.lineno})
        elif isinstance(node.op, ast.Mult):
            node.op = ast.Add()
            self.mutations_applied.append({"type": "ArithmeticOperatorSwap", "from": "*", "to": "+", "line": node.lineno})
        return node

class MutationEngine:
    @staticmethod
    def mutate_code(source_code: str, max_mutations: int = 1) -> Tuple[str, List[Dict[str, Any]]]:
        try:
            tree = ast.parse(source_code)
            mutator = AstMutator(max_mutations=max_mutations)
            mutated_tree = mutator.visit(tree)
            ast.fix_missing_locations(mutated_tree)
            mutated_code = ast.unparse(mutated_tree)
            return mutated_code, mutator.mutations_applied
        except Exception:
            # Fallback string mutation
            if " >= " in source_code:
                return source_code.replace(" >= ", " <= ", 1), [{"type": "TextBoundarySwap", "line": 1}]
            return source_code, []
