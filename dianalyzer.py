#!/usr/bin/env python3
import ast
import os
import json
import argparse
from typing import List, Dict, Set, Tuple, Optional
from collections import defaultdict


class ClassInfo:
    def __init__(self, name: str, module: str):
        self.name = name
        self.module = module
        self.full_name = f"{module}.{name}"
        self.constructor_deps: List[str] = []
        self.attribute_deps: List[str] = []
        self.decorator_deps: List[str] = []
        self.interfaces: List[str] = []
        self.lifecycle: Optional[str] = None
        self.is_abstract = False
        self.is_protocol = False

    @property
    def all_deps(self) -> List[str]:
        return list(set(self.constructor_deps + self.attribute_deps + self.decorator_deps))


class DIAnalyzer(ast.NodeVisitor):
    def __init__(self, module_name: str):
        self.module_name = module_name
        self.classes: Dict[str, ClassInfo] = {}
        self.current_class: Optional[ClassInfo] = None

    def visit_ClassDef(self, node: ast.ClassDef):
        class_info = ClassInfo(node.name, self.module_name)
        
        for base in node.bases:
            base_name = self._get_name(base)
            if base_name:
                class_info.interfaces.append(base_name)
                if base_name in ('ABC', 'ABCBase') or 'Protocol' in base_name:
                    class_info.is_abstract = True
                if 'Protocol' in base_name:
                    class_info.is_protocol = True

        for decorator in node.decorator_list:
            dec_name = self._get_name(decorator)
            if dec_name in ('inject', 'autowired', 'Inject', 'Autowired'):
                pass
            if dec_name in ('singleton', 'Singleton'):
                class_info.lifecycle = 'singleton'
            elif dec_name in ('prototype', 'Prototype', 'transient', 'Transient'):
                class_info.lifecycle = 'prototype'

        self.classes[class_info.full_name] = class_info
        self.current_class = class_info
        self.generic_visit(node)
        self.current_class = None

    def visit_FunctionDef(self, node: ast.FunctionDef):
        if not self.current_class:
            self.generic_visit(node)
            return

        if node.name == '__init__':
            for arg in node.args.args[1:]:
                if arg.annotation:
                    dep_type = self._get_annotation_name(arg.annotation)
                    if dep_type:
                        self.current_class.constructor_deps.append(dep_type)

        for decorator in node.decorator_list:
            dec_name = self._get_name(decorator)
            if dec_name in ('inject', 'autowired', 'Inject', 'Autowired'):
                for arg in node.args.args[1:]:
                    if arg.annotation:
                        dep_type = self._get_annotation_name(arg.annotation)
                        if dep_type:
                            self.current_class.decorator_deps.append(dep_type)

        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign):
        if self.current_class and isinstance(node.target, ast.Name):
            dep_type = self._get_annotation_name(node.annotation)
            if dep_type:
                self.current_class.attribute_deps.append(dep_type)
        self.generic_visit(node)

    def _get_name(self, node: ast.AST) -> Optional[str]:
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            return self._get_name(node.value) + '.' + node.attr
        elif isinstance(node, ast.Constant):
            return str(node.value)
        return None

    def _get_annotation_name(self, node: ast.AST) -> Optional[str]:
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            return node.attr
        elif isinstance(node, ast.Subscript):
            return self._get_annotation_name(node.value)
        elif isinstance(node, ast.Constant):
            return str(node.value)
        return None


class DependencyGraph:
    def __init__(self):
        self.nodes: Dict[str, ClassInfo] = {}
        self.name_to_full: Dict[str, str] = {}
        self.edges: Dict[str, Set[str]] = defaultdict(set)
        self.reverse_edges: Dict[str, Set[str]] = defaultdict(set)

    def _resolve_name(self, name: str) -> Optional[str]:
        if name in self.nodes:
            return name
        if name in self.name_to_full:
            return self.name_to_full[name]
        for full_name in self.nodes:
            if full_name.endswith('.' + name):
                self.name_to_full[name] = full_name
                return full_name
        return None

    def add_class(self, class_info: ClassInfo):
        self.nodes[class_info.full_name] = class_info
        self.name_to_full[class_info.name] = class_info.full_name

    def build_edges(self):
        for class_info in self.nodes.values():
            source = class_info.full_name
            for dep in class_info.all_deps:
                target = self._resolve_name(dep)
                if target:
                    self.edges[source].add(target)
                    self.reverse_edges[target].add(source)

    def detect_cycles(self) -> List[List[str]]:
        visited = set()
        rec_stack = set()
        cycles = []

        def dfs(node: str, path: List[str]):
            if node in rec_stack:
                idx = path.index(node)
                cycle = path[idx:]
                cycle.append(node)
                cycles.append(cycle)
                return
            if node in visited:
                return
            visited.add(node)
            rec_stack.add(node)
            path.append(node)
            for neighbor in self.edges.get(node, set()):
                dfs(neighbor, path)
            path.pop()
            rec_stack.remove(node)

        for node in self.nodes:
            if node not in visited:
                dfs(node, [])
        return cycles

    def get_unused_dependencies(self, entry_points: Set[str]) -> List[str]:
        resolved_entries = set()
        for ep in entry_points:
            resolved = self._resolve_name(ep)
            if resolved:
                resolved_entries.add(resolved)

        used = set()
        for node in self.nodes:
            for dep in self.edges.get(node, set()):
                used.add(dep)

        unused = []
        for node in self.nodes:
            if node not in used and node not in resolved_entries:
                unused.append(node)
        return unused

    def get_lifecycle_stats(self) -> Dict[str, int]:
        stats = defaultdict(int)
        for class_info in self.nodes.values():
            lc = class_info.lifecycle or 'unknown'
            stats[lc] += 1
        return dict(stats)

    def get_interface_implementations(self) -> Dict[str, List[str]]:
        implementations = defaultdict(list)
        for class_info in self.nodes.values():
            for interface in class_info.interfaces:
                resolved = self._resolve_name(interface)
                if resolved:
                    implementations[resolved].append(class_info.full_name)
        return dict(implementations)

    def to_dot(self) -> str:
        lines = ['digraph Dependencies {']
        lines.append('    rankdir=LR;')
        lines.append('    node [shape=box, style=filled];')
        
        colors = {
            'singleton': '#90EE90',
            'prototype': '#87CEFA',
            None: '#F0F0F0'
        }
        
        for name, class_info in self.nodes.items():
            color = colors.get(class_info.lifecycle, colors[None])
            label = name.replace('.', '\\n')
            if class_info.lifecycle:
                label += f'\\n<<{class_info.lifecycle}>>'
            lines.append(f'    "{name}" [label="{label}", fillcolor="{color}"];')

        for source, targets in self.edges.items():
            for target in targets:
                lines.append(f'    "{source}" -> "{target}";')

        lines.append('}')
        return '\n'.join(lines)

    def to_dict(self, entry_points: Set[str]) -> Dict:
        cycles = self.detect_cycles()
        return {
            'classes': {
                name: {
                    'module': ci.module,
                    'constructor_deps': ci.constructor_deps,
                    'attribute_deps': ci.attribute_deps,
                    'decorator_deps': ci.decorator_deps,
                    'interfaces': ci.interfaces,
                    'lifecycle': ci.lifecycle,
                    'is_abstract': ci.is_abstract,
                    'is_protocol': ci.is_protocol
                }
                for name, ci in self.nodes.items()
            },
            'dependencies': {
                source: list(targets)
                for source, targets in self.edges.items()
            },
            'cycles': cycles,
            'lifecycle_stats': self.get_lifecycle_stats(),
            'interface_implementations': self.get_interface_implementations(),
            'unused_dependencies': self.get_unused_dependencies(entry_points)
        }


def analyze_directory(src_dir: str) -> DependencyGraph:
    graph = DependencyGraph()
    
    for root, _, files in os.walk(src_dir):
        for file in files:
            if file.endswith('.py'):
                file_path = os.path.join(root, file)
                rel_path = os.path.relpath(file_path, src_dir)
                module_name = rel_path[:-3].replace(os.sep, '.')
                
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        source = f.read()
                    tree = ast.parse(source, filename=file_path)
                    analyzer = DIAnalyzer(module_name)
                    analyzer.visit(tree)
                    for class_info in analyzer.classes.values():
                        graph.add_class(class_info)
                except Exception as e:
                    print(f"Error analyzing {file_path}: {e}")
    
    graph.build_edges()
    return graph


def main():
    parser = argparse.ArgumentParser(description='Python Dependency Injection Analyzer')
    parser.add_argument('--src', required=True, help='Source directory to analyze')
    parser.add_argument('--dot', default='dependencies.dot', help='Output DOT file path')
    parser.add_argument('--json', default='dependencies.json', help='Output JSON file path')
    parser.add_argument('--entry-points', nargs='*', default=[], help='Entry point classes')
    
    args = parser.parse_args()
    
    print(f"Analyzing directory: {args.src}")
    graph = analyze_directory(args.src)
    
    print(f"\nFound {len(graph.nodes)} classes")
    
    cycles = graph.detect_cycles()
    if cycles:
        print(f"\nFound {len(cycles)} circular dependencies:")
        for cycle in cycles:
            print(f"  {' -> '.join(cycle)}")
    else:
        print("\nNo circular dependencies detected")
    
    entry_set = set(args.entry_points)
    unused = graph.get_unused_dependencies(entry_set)
    if unused:
        print(f"\nUnused dependencies: {len(unused)}")
        for dep in unused:
            print(f"  {dep}")
    else:
        print("\nNo unused dependencies detected")
    
    lifecycle_stats = graph.get_lifecycle_stats()
    print(f"\nLifecycle statistics:")
    for lc, count in lifecycle_stats.items():
        print(f"  {lc}: {count}")
    
    implementations = graph.get_interface_implementations()
    if implementations:
        print(f"\nInterface implementations:")
        for interface, impls in implementations.items():
            print(f"  {interface}: {', '.join(impls)}")
    
    dot_content = graph.to_dot()
    with open(args.dot, 'w', encoding='utf-8') as f:
        f.write(dot_content)
    print(f"\nDependency graph written to {args.dot}")
    
    json_content = json.dumps(graph.to_dict(entry_set), indent=2, ensure_ascii=False)
    with open(args.json, 'w', encoding='utf-8') as f:
        f.write(json_content)
    print(f"Analysis result written to {args.json}")


if __name__ == '__main__':
    main()
