import os
import ast
import uuid
import hashlib
import re
from pathlib import Path
from typing import Dict, Any, List, Set
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.agents.base import BaseAgent
from backend.app.database.models import (
    Repository, RepositoryFile, RepositoryAnalysis, KnowledgeChunk, GraphRelationship
)
from backend.app.rag.embedder import embedder
from backend.app.rag.knowledge_graph import RepositoryKnowledgeGraph

IGNORE_DIRS = {".git", "__pycache__", "node_modules", "venv", ".venv", ".pytest_cache", ".idea", ".vscode", "dist", "build"}
IGNORE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".svg", ".zip", ".tar", ".gz", ".pyc", ".pyd", ".so", ".dll", ".exe", ".pdf", ".lock"}

class RepositoryUnderstandingAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Repository Understanding Agent",
            description="Analyzes code repositories, parses AST, extracts symbols & APIs, builds knowledge graphs & RAG indexes."
        )

    async def run(self, session: AsyncSession, repository: Repository) -> RepositoryAnalysis:
        repo_dir = Path(repository.disk_path).resolve()
        kg = RepositoryKnowledgeGraph(repository.id)
        
        total_files = 0
        total_loc = 0
        detected_frameworks: Set[str] = set()
        detected_apis: List[Dict[str, Any]] = []
        functionalities: List[Dict[str, Any]] = []
        uncertainty_warnings: List[str] = []

        files_to_index: List[Path] = []
        for root, dirs, files in os.walk(repo_dir):
            dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
            for file_name in files:
                ext = Path(file_name).suffix.lower()
                if ext not in IGNORE_EXTS:
                    files_to_index.append(Path(root) / file_name)

        for file_path in files_to_index:
            try:
                rel_path = file_path.relative_to(repo_dir).as_posix()
            except Exception:
                rel_path = file_path.name

            try:
                content = file_path.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue

            lines = content.splitlines()
            line_count = len(lines)
            size_bytes = len(content.encode("utf-8"))
            content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
            total_files += 1
            total_loc += line_count

            is_test = "test" in rel_path.lower()
            lang = self._detect_language(file_path.name)

            ast_summary = {"functions": [], "classes": [], "imports": [], "routes": []}

            # AST Parsing for Python
            if lang == "Python":
                kg.add_file_node(rel_path, line_count, lang)
                try:
                    tree = ast.parse(content, filename=rel_path)
                    ast_summary = self._extract_python_ast(tree, rel_path, lines, kg, detected_apis, detected_frameworks)
                except SyntaxError as e:
                    uncertainty_warnings.append(f"Syntax error in {rel_path}: {e.msg} at line {e.lineno}")
                except Exception as e:
                    uncertainty_warnings.append(f"Failed to parse AST for {rel_path}: {str(e)}")
            elif lang in {"HTML", "JavaScript", "JavaScript React", "TypeScript", "TypeScript React"}:
                functionalities.extend(self._extract_frontend_functionalities(rel_path, content, lang))

            # Store repository file record
            repo_file = RepositoryFile(
                id=str(uuid.uuid4()),
                repository_id=repository.id,
                relative_path=rel_path,
                file_type="test" if is_test else ("code" if lang in ["Python", "JavaScript", "TypeScript"] else "doc"),
                language=lang,
                size_bytes=size_bytes,
                line_count=line_count,
                content_hash=content_hash,
                is_test_file=is_test,
                ast_summary=ast_summary
            )
            session.add(repo_file)

            # Chunk file for RAG embeddings
            chunks = self._chunk_file(rel_path, content, lines, ast_summary, lang)
            for chunk_data in chunks:
                vec = embedder.embed_text(chunk_data["content"])
                kc = KnowledgeChunk(
                    id=str(uuid.uuid4()),
                    repository_id=repository.id,
                    file_path=rel_path,
                    symbol_name=chunk_data.get("symbol_name", ""),
                    start_line=chunk_data.get("start_line", 1),
                    end_line=chunk_data.get("end_line", 1),
                    chunk_type=chunk_data.get("chunk_type", "function"),
                    content=chunk_data["content"],
                    content_hash=hashlib.sha256(chunk_data["content"].encode()).hexdigest(),
                    embedding_vector=vec
                )
                session.add(kc)

        # Detect Frameworks from files
        if any("fastapi" in f.lower() for f in detected_frameworks) or any("fastapi" in c.lower() for c in detected_apis):
            detected_frameworks.add("FastAPI")
        if any("pytest" in p.as_posix() for p in files_to_index):
            detected_frameworks.add("pytest")
        if (repo_dir / "requirements.txt").exists():
            req_content = (repo_dir / "requirements.txt").read_text(errors="ignore")
            for fw in ["fastapi", "flask", "django", "pytest", "pydantic", "sqlalchemy"]:
                if fw in req_content.lower():
                    detected_frameworks.add(fw)

        # Infer key functionalities
        functionalities = self._infer_functionalities(detected_apis, files_to_index, repo_dir) + functionalities

        # Save Knowledge Graph edges to database
        nodes, edges = kg.to_schema()
        for edge in edges:
            session.add(GraphRelationship(
                id=str(uuid.uuid4()),
                repository_id=repository.id,
                source_entity=edge.source,
                source_type="node",
                relation_type=edge.relation,
                target_entity=edge.target,
                target_type="node",
                confidence=edge.confidence
            ))

        # Architecture and overview summaries
        arch_summary = (
            f"Repository contains {total_files} files ({total_loc} lines of code). "
            f"Primary Language: {repository.primary_language}. "
            f"Frameworks Detected: {', '.join(sorted(detected_frameworks)) or 'Standard Python'}. "
            f"Identified {len(detected_apis)} API route endpoints and {len(functionalities)} core testable functionalities."
        )

        analysis = RepositoryAnalysis(
            id=str(uuid.uuid4()),
            repository_id=repository.id,
            agent_name=self.name,
            overview=f"Automated architectural inspection completed for repository '{repository.name}'.",
            architecture_summary=arch_summary,
            detected_apis=detected_apis,
            detected_functionalities=functionalities,
            detected_test_command="pytest -v --tb=short",
            uncertainty_warnings=uncertainty_warnings,
            status="COMPLETED"
        )
        session.add(analysis)

        # Update repository stats
        repository.total_files = total_files
        repository.total_lines_of_code = total_loc
        repository.detected_frameworks = list(detected_frameworks)
        repository.status = "ANALYZED"

        await self.log_audit(
            session,
            action="REPOSITORY_ANALYSIS_COMPLETED",
            repository_id=repository.id,
            details={"files": total_files, "loc": total_loc, "frameworks": list(detected_frameworks)}
        )

        return analysis

    def _detect_language(self, filename: str) -> str:
        ext = Path(filename).suffix.lower()
        mapping = {
            ".py": "Python",
            ".ts": "TypeScript",
            ".tsx": "TypeScript React",
            ".js": "JavaScript",
            ".jsx": "JavaScript React",
            ".html": "HTML",
            ".css": "CSS",
            ".json": "JSON",
            ".md": "Markdown",
            ".yaml": "YAML",
            ".yml": "YAML",
            ".toml": "TOML",
            ".txt": "Text"
        }
        return mapping.get(ext, "Other")

    def _extract_python_ast(
        self,
        tree: ast.AST,
        rel_path: str,
        lines: List[str],
        kg: RepositoryKnowledgeGraph,
        detected_apis: List[Dict[str, Any]],
        detected_frameworks: Set[str]
    ) -> Dict[str, Any]:
        functions = []
        classes = []
        imports = []
        routes = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
                    kg.add_import_edge(rel_path, alias.name)
                    if alias.name in ["fastapi", "flask", "django", "pytest"]:
                        detected_frameworks.add(alias.name)

            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                imports.append(mod)
                kg.add_import_edge(rel_path, mod)
                if mod in ["fastapi", "flask", "django", "pytest"]:
                    detected_frameworks.add(mod)

            elif isinstance(node, ast.ClassDef):
                end_line = getattr(node, "end_lineno", node.lineno)
                classes.append({
                    "name": node.name,
                    "start_line": node.lineno,
                    "end_line": end_line,
                    "methods": [n.name for n in node.body if isinstance(n, ast.FunctionDef)]
                })
                kg.add_class_node(node.name, rel_path, node.lineno, end_line)

            elif isinstance(node, ast.FunctionDef):
                end_line = getattr(node, "end_lineno", node.lineno)
                docstring = ast.get_docstring(node) or ""
                fn_info = {
                    "name": node.name,
                    "start_line": node.lineno,
                    "end_line": end_line,
                    "args": [a.arg for a in node.args.args],
                    "docstring": docstring
                }
                functions.append(fn_info)
                kg.add_function_node(node.name, rel_path, node.lineno, end_line)

                # Check for FastAPI / Flask route decorators
                for dec in node.decorator_list:
                    if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                        method = dec.func.attr.upper()
                        if method in ["GET", "POST", "PUT", "DELETE", "PATCH"]:
                            route_path = "/"
                            if dec.args and isinstance(dec.args[0], ast.Constant):
                                route_path = str(dec.args[0].value)
                            route_entry = {
                                "path": route_path,
                                "method": method,
                                "handler": node.name,
                                "file": rel_path,
                                "line": node.lineno
                            }
                            routes.append(route_entry)
                            detected_apis.append(route_entry)
                            kg.add_route_node(route_path, method, node.name, rel_path)
                            detected_frameworks.add("FastAPI")

        return {
            "functions": functions,
            "classes": classes,
            "imports": imports,
            "routes": routes
        }

    def _chunk_file(
        self,
        rel_path: str,
        content: str,
        lines: List[str],
        ast_summary: Dict[str, Any],
        lang: str
    ) -> List[Dict[str, Any]]:
        chunks = []
        if lang == "Python" and (ast_summary["functions"] or ast_summary["classes"]):
            # Semantic chunking by function
            for fn in ast_summary["functions"]:
                s = max(1, fn["start_line"])
                e = min(len(lines), fn["end_line"])
                snippet = "\n".join(lines[s-1:e])
                chunks.append({
                    "symbol_name": fn["name"],
                    "start_line": s,
                    "end_line": e,
                    "chunk_type": "function",
                    "content": f"# File: {rel_path}\n# Function: {fn['name']}\n{snippet}"
                })
            # Semantic chunking by class
            for cls in ast_summary["classes"]:
                s = max(1, cls["start_line"])
                e = min(len(lines), cls["end_line"])
                snippet = "\n".join(lines[s-1:e])
                chunks.append({
                    "symbol_name": cls["name"],
                    "start_line": s,
                    "end_line": e,
                    "chunk_type": "class",
                    "content": f"# File: {rel_path}\n# Class: {cls['name']}\n{snippet}"
                })
        else:
            # Sliding window or full file chunking
            chunk_size = 50
            for i in range(0, len(lines), chunk_size):
                s = i + 1
                e = min(len(lines), i + chunk_size)
                snippet = "\n".join(lines[s-1:e])
                chunks.append({
                    "symbol_name": Path(rel_path).stem,
                    "start_line": s,
                    "end_line": e,
                    "chunk_type": "module",
                    "content": f"# File: {rel_path} (Lines {s}-{e})\n{snippet}"
                })

        return chunks

    def _infer_functionalities(
        self,
        apis: List[Dict[str, Any]],
        files: List[Path],
        repo_dir: Path
    ) -> List[Dict[str, Any]]:
        funcs = []
        # Add API routes as primary functionalities
        for api in apis:
            funcs.append({
                "name": f"API {api['method']} {api['path']}",
                "description": f"HTTP endpoint handled by {api['handler']} in {api['file']}",
                "target_file": api["file"],
                "category": "api"
            })

        # Search for core domain services or utilities
        for f in files:
            p_str = f.as_posix().lower()
            if any(term in p_str for term in ["service", "util", "calc", "order", "cart", "auth", "math"]):
                rel = f.relative_to(repo_dir).as_posix()
                funcs.append({
                    "name": f"Module {Path(rel).stem.replace('_', ' ').title()}",
                    "description": f"Domain business logic in {rel}",
                    "target_file": rel,
                    "category": "functional"
                })

        if not funcs:
            funcs.append({
                "name": "Core Module Logic",
                "description": "Primary functions and validation routines in repository",
                "target_file": files[0].name if files else "main.py",
                "category": "functional"
            })

        return funcs

    def _extract_frontend_functionalities(
        self,
        rel_path: str,
        content: str,
        lang: str,
    ) -> List[Dict[str, Any]]:
        """Create page and field inventory entries for common HTML/React forms."""
        has_page_surface = bool(re.search(
            r"<(?:form|input|textarea|select|button|a)\b|"
            r"\b(?:<|return\s*\()[^;\n]*(?:input|textarea|select|button|form)\b",
            content,
            re.IGNORECASE,
        ))
        if not has_page_surface:
            return []

        page_name = Path(rel_path).stem.replace("_", " ").replace("-", " ").title()
        fields: List[Dict[str, Any]] = []
        field_pattern = re.compile(
            r"<(?:input|textarea|select)\b([^>]*)>",
            re.IGNORECASE,
        )
        for index, match in enumerate(field_pattern.finditer(content), start=1):
            attrs = match.group(1)
            def attr(name: str) -> str:
                found = re.search(
                    rf"\b{name}\s*=\s*[\"']([^\"']+)[\"']",
                    attrs,
                    re.IGNORECASE,
                )
                return found.group(1) if found else ""

            field_type = attr("type") or ("textarea" if content[match.start():].lower().startswith("<textarea") else "text")
            constraints: Dict[str, Any] = {
                "required": bool(re.search(r"\brequired\b", attrs, re.IGNORECASE)),
                "min_length": attr("minlength"),
                "max_length": attr("maxlength"),
                "min": attr("min"),
                "max": attr("max"),
                "pattern": attr("pattern"),
            }
            fields.append({
                "name": attr("name") or attr("id") or attr("aria-label") or f"field_{index}",
                "type": field_type,
                "constraints": {key: value for key, value in constraints.items() if value not in ("", False)},
            })

        return [{
            "name": f"Page {page_name}",
            "description": f"Interactive frontend page discovered in {rel_path}.",
            "target_file": rel_path,
            "category": "frontend_page",
            "page": page_name,
            "fields": fields,
        }]
